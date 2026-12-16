"""Finite, checkpointable execution of script-level operations."""
import hashlib
import json
import logging
import math

from packages.contracts.date_input import parse_date
from packages.contracts.script_operations import LOG_CHARS, LOGS_PER_BAR, RANDOM, RUNTIME_ERROR
from packages.contracts.tickers import STANDARD, invoke
from packages.runtime.series import KernelError
from packages.runtime.string_format import kernel as format_message


def launch_streams(program, seed):
    """One reproducible stream per written site, even for a delayed first call."""
    from packages.contracts.context_ir import ir_nodes
    key=bytes.fromhex(seed)
    return {n.call_site_id:int.from_bytes(hashlib.blake2b(n.call_site_id.encode(),key=key,
                digest_size=8,person=b'openpine-site').digest(),'big',signed=True)
            for n in ir_nodes(program.statements) if getattr(n,'operation',None)==RANDOM
            and n.arguments[2].origin=='default'}


class RandomState:
    def __init__(self):
        self.count = 0

    def update(self, lower, upper, seed):
        if None in (lower,upper,seed):
            return None
        if lower > upper:
            raise KernelError('RANDOM_RANGE','Random minimum must be at most maximum.','rule.numeric')
        data = seed.to_bytes(8,'big',signed=True) + self.count.to_bytes(8,'big')
        fraction = (int.from_bytes(hashlib.blake2b(data,digest_size=8,person=b'openpine-random').digest(),'big') >> 11) / 2**53
        self.count += 1
        if lower==upper:
            return float(lower)
        value = float(lower)*(1-fraction)+float(upper)*fraction
        # Floating-point interpolation can round to either excluded endpoint.
        first = math.nextafter(float(lower), math.inf)
        last = math.nextafter(float(upper), -math.inf)
        if first > last:
            raise KernelError('RANDOM_RANGE','No float lies strictly inside this range.','rule.numeric')
        return max(first, min(value, last))


def random_value(arguments,context):
    return context.state(RANDOM,RandomState).update(*arguments)


def date_value(arguments,context):
    if arguments[0] is None:
        return None
    try:
        return parse_date(arguments[0])
    except ValueError as error:
        raise KernelError('TIMESTAMP_DATE',str(error),'rule.environment') from error


def symbol_part(operation):
    def read(arguments,context):
        if arguments[0] is None:
            return None
        try:
            symbol = invoke(STANDARD,arguments)
        except ValueError as error:
            raise KernelError('TICKER_VALUE',str(error),'rule.environment') from error
        prefix, separator, ticker = symbol.partition(':')
        if operation=='ticker.prefix':
            return prefix if separator else ''
        return ticker if separator else symbol
    return read


def diagnostic(evaluation,node,arguments):
    from packages.contracts import Diagnostic,OpenPineError
    if len(arguments)>1:
        from types import SimpleNamespace
        try:
            message = format_message(arguments,SimpleNamespace(scalar_budget=evaluation.scalar_budget,
                                     language_version=evaluation.program.identity.language_version))
        except KernelError as error:
            raise OpenPineError(Diagnostic(error.category,error.code,str(error),node.span,error.rule_id,
                evaluation.program.identity.language_version)) from error
    else:
        message = arguments[0] if arguments[0] is not None else 'na'
    if len(message)>LOG_CHARS:
        raise OpenPineError(Diagnostic('RUNTIME_ERROR','LOG_LIMIT','Pine messages are limited to 4096 characters.',node.span,
            language_version=evaluation.program.identity.language_version))
    if node.operation == RUNTIME_ERROR:
        raise OpenPineError(Diagnostic('RUNTIME_ERROR','PINE_RUNTIME_ERROR',message,node.span,
            language_version=evaluation.program.identity.language_version))
    if evaluation.pine_log_count >= LOGS_PER_BAR:
        raise OpenPineError(Diagnostic('RUNTIME_ERROR','LOG_LIMIT','Too many Pine messages in one evaluation.',node.span,
            language_version=evaluation.program.identity.language_version))
    evaluation.pine_log_count += 1
    level = node.operation.rsplit('_',1)[1]
    frame=evaluation.frame
    if evaluation.observer:
        evaluation.observer.record(evaluation,'pine_log',node,level=level,message=message)
    logging.getLogger('openpine.pine').log(getattr(logging,level.upper()),
        'bar=%s time=%s %s',frame.bar_index,frame.time,json.dumps(message,ensure_ascii=False),
        extra={'pine_line':node.span.line,'pine_column':node.span.column})


class PineLogHandler(logging.StreamHandler):
    def __init__(self):
        super().__init__()
        self.remaining = 1024**2
        self.truncated = False

    def emit(self, record):
        if self.truncated:
            return
        size = len(self.format(record).encode('utf-8')) + 1
        if size > self.remaining:
            self.truncated=True
            self.stream.write('Pine log reached its 1 MiB limit.\n')
            self.flush()
            return
        self.remaining -= size
        super().emit(record)


def enable_logging(*, locations=False):
    logger = logging.getLogger('openpine.pine')
    if not logger.handlers and not logging.getLogger().handlers:
        handler = PineLogHandler()
        prefix = '%(levelname)s '
        if locations:
            prefix += 'line=%(pine_line)d column=%(pine_column)d '
        handler.setFormatter(logging.Formatter(prefix+'%(message)s'))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
