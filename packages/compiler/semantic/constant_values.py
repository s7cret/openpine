"""Bounded evaluation shared by fixed array selectors and alert templates."""

from .binder import BoundLiteral, BoundLoad, BoundUnary, BoundBinary, BoundConditional


def constant(binder, node, *, script=False):
    """Fold bounded constants with the same operators as execution."""
    from math import isfinite
    from packages.contracts.script_strings import length_limit
    from packages.contracts.scalar_functions import ScalarBudget, concat
    from packages.contracts.scalar_ops import binary
    from packages.contracts.scalar_registry import OPERATIONS, invoke
    from .binder import BoundConversion, BoundCall

    cache = {}
    bindings = binder.shared.get('constant_bindings', {})
    budget = ScalarBudget()
    policy = binder.catalog.policy
    version = binder.catalog.language_version

    def visit(expr, depth=0):
        budget.charge(1)
        if depth > 64 or expr.value_type.qualifier != 'const':
            raise ValueError('Expected a bounded const expression.')
        child = lambda value: visit(value, depth + 1)
        if isinstance(expr, BoundLiteral):
            value = expr.value
        elif isinstance(expr, BoundLoad):
            key = expr.binding.binding_id
            if key not in bindings:
                raise ValueError('Unresolved constant binding.')
            if key not in cache:
                cache[key] = child(bindings[key])
            value = cache[key]
        elif isinstance(expr, BoundUnary):
            operand = child(expr.operand)
            value = not operand if expr.operator == 'not' else -operand if expr.operator == '-' else operand
        elif isinstance(expr, BoundConversion) and expr.value_type.base == 'float':
            value = float(child(expr.operand))
        elif isinstance(expr, BoundBinary):
            left = child(expr.left)
            if policy.logical_evaluation == 'lazy' and (
                    expr.operator == 'and' and left is False or expr.operator == 'or' and left is True):
                return left
            right = child(expr.right)
            if expr.operator == '+' and expr.value_type.base == 'string':
                value = concat(left, right, budget, limit=length_limit(version if script else 4))
            else:
                value = binary(expr.operator, left, right, expr.value_type.base, policy)
        elif isinstance(expr, BoundConditional):
            value = child(expr.when_true if child(expr.condition) else expr.when_false)
        elif isinstance(expr, BoundCall) and expr.contract.operation in OPERATIONS:
            args = [None] * len(expr.arguments)
            for i in expr.evaluation_order:
                args[i] = child(expr.arguments[i].expression)
            value = invoke(expr.contract.operation, tuple(args), budget, version, script=script)
        else:
            raise ValueError('Unsupported const constant expression.')
        if value is None or type(value) is int and not -(2**63) <= value < 2**63 or type(value) is float and not isfinite(value):
            raise ValueError('Undefined or out-of-range constant value.')
        return value

    return visit(node)
