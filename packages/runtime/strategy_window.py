"""Preserve output alignment before a strategy's first calculated bar."""
from dataclasses import replace

from packages.contracts import CallIR, LoadIR, NAIR, StoreIR
from packages.contracts.bands import OUTPUTS
from packages.contracts.context_ir import ir_nodes


def padding_statements(program):
    # Keep only plot metadata and its static dependencies. Never initialize a
    # script variable, run a rolling kernel or submit a command in the prefix.
    needed, selected = set(), []
    for statement in reversed(program.statements[1:]):
        store = isinstance(statement, StoreIR)
        node = statement.expression if store else statement
        if isinstance(node, CallIR) and node.operation in OUTPUTS:
            args = []
            for arg in node.arguments:
                expr = arg.expression
                name = arg.parameter_id.rsplit('.', 1)[-1]
                if (name in ('series', 'open', 'high', 'low', 'close', 'price')
                        or expr.value_type.qualifier == 'series'
                        or name == 'color' and node.operation in ('markers.bgcolor', 'markers.barcolor',
                                                                'bands.fill_plot', 'bands.fill_hline')):
                    expr = NAIR(expr.value_type, expr.span)
                args.append(replace(arg, expression=expr))
            node = replace(node, arguments=tuple(args))
        elif not store or statement.binding.binding_id not in needed:
            continue
        needed.update(n.binding_id for n in ir_nodes((node,)) if isinstance(n, LoadIR))
        selected.append((statement.binding.binding_id if store else None, node))
    return tuple(reversed(selected))


def padding(evaluation):
    for binding, node in evaluation.padding_statements:
        value = evaluation.evaluate(node)
        if binding is not None:
            evaluation.values[binding] = value
