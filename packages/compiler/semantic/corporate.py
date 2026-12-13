"""Admit the fixed-symbol subset of pinned corporate-action signatures."""
from dataclasses import replace
import re

from packages.compiler.frontend import parser
from packages.contracts import CallContract, ValueType
from packages.contracts import economic, financial
from packages.contracts.corporate import FIELDS, PARAMETERS, field_names
from .specification import value_sha
from .requests import fixed_option


def install(catalog):
    version = catalog.language_version
    if version < 4:
        return
    families = (*FIELDS, 'financial', 'economic', 'currency_rate') if version >= 5 else (*FIELDS, 'financial')
    for family in families:
        name = family if version == 4 else 'request.' + family
        row, = [r for r in catalog.snapshot.references[version]['entries'] if r['name'] == name and r['category'] == 'functions']
        names = [p['name'] for p in row['parameters']]
        expected = (*PARAMETERS, 'currency') if version >= 5 and family != 'splits' else PARAMETERS
        if family == 'economic':
            expected = economic.PARAMETERS
        if family == 'financial':
            expected = (*financial.PARAMETERS, 'currency') if version >= 5 else financial.PARAMETERS
        if family == 'currency_rate':
            expected = ('from','to','ignore_invalid_currency')
        if tuple(names) != expected:
            raise ValueError('Pinned corporate-action signature changed.')
        operation = 'corporate.' + family
        oid = f'overload.openpine.v{version}.{operation}'
        defaults = {'gaps':'off','lookahead':'off','ignore_invalid_symbol':False,'currency':''}
        if family == 'currency_rate':
            defaults = {'ignore_invalid_currency':False}
        elif family == 'dividends':
            defaults['field'] = 'dividends.gross'
        elif family == 'earnings':
            defaults['field'] = 'earnings.actual'
        params = [{'name':n,'parameter_id':oid+'.'+n,
                   'requiredness':{'state':'optional' if n in defaults else 'required'},
                   'default':{'kind':'literal','value':defaults[n]} if n in defaults else {'kind':'none'}} for n in names]
        contract = CallContract('symbol.'+oid,oid,'assertion.'+oid,value_sha(row),operation,
                                tuple(p['parameter_id'] for p in params),
                                tuple(('bool',) if n in ('ignore_invalid_symbol','ignore_invalid_currency') else ('string',) for n in names),
                                ('simple', *('const' for n in names[1:])),None,(),ValueType('float','series'))
        catalog.contracts[oid] = contract
        if version >= 4:
            limits=tuple('simple' if n in ('gaps','lookahead') else 'input' if n=='ignore_invalid_symbol'
                         else 'series' for n in names)
            catalog.contracts[oid+'.evaluated']=replace(contract,overload_id=oid+'.evaluated',
                assertion_id=contract.assertion_id+'.evaluated',qualifier_limits=limits,
                signature_sha256=value_sha({'source':contract.signature_sha256,'limits':limits}))
        catalog.signatures[name] = [({'parameters':params,'binding':{'named':True},'effects':[]},contract)]


def branch_option(expr, key, family, version):
    if isinstance(expr, parser.Conditional):
        return replace(expr, when_true=branch_option(expr.when_true, key, family, version),
                       when_false=branch_option(expr.when_false, key, family, version))
    if isinstance(expr, parser.Reference):
        if key == 'field' and family in FIELDS and expr.name in {
                family+'.'+name for name in field_names(family, version)}:
            return parser.Literal(expr.name, expr.span)
        if key in ('from','to','currency') and re.fullmatch(r'currency\.[A-Z]{3,4}',expr.name):
            return parser.Literal(expr.name.split('.')[1],expr.span)
        if key in ('lookahead','gaps') and expr.name in ('barmerge.'+key+'_on','barmerge.'+key+'_off'):
            return parser.Literal(expr.name.rsplit('_',1)[1],expr.span)
    return expr


def bind(binder, call, signature, contract, top_level):
    family = contract.operation.split('.')[1]
    names = [p['name'] for p in signature['parameters']]
    args = []
    options = {}
    modern = binder.catalog.language_version>=4
    dynamic = False
    for i, arg in enumerate(call.arguments):
        key = arg.name or (names[i] if i < len(names) else None)
        expr = arg.expression
        if key in ('period', 'financial_id', 'country_code', 'from', 'to', 'currency',
                   'ignore_invalid_symbol', 'ignore_invalid_currency') or family == 'economic' and key == 'field':
            expr = fixed_option(binder, expr)
        if modern and key in ('financial_id','period','country_code','from','to','currency',
                              'ignore_invalid_symbol','ignore_invalid_currency','field','gaps','lookahead'):
            if not isinstance(expr,parser.Literal) and not (
                    isinstance(expr,parser.Reference) and expr.name.startswith(('currency.','dividends.',
                        'splits.','earnings.','barmerge.')) or key=='currency' and getattr(expr,'name','')=='syminfo.currency'):
                expr = branch_option(expr,key,family,binder.catalog.language_version)
                dynamic = True
                args.append(replace(arg,expression=expr))
                continue
        if family == 'financial' and key in ('period', 'financial_id'):
            if not isinstance(expr, parser.Literal) or type(expr.value) is not str:
                binder.fail('PROFILE_UNCOVERED','ACTION_ARGUMENT','Use a literal financial metric and period.',arg.span)
            options[key] = expr.value
        if family == 'economic' and key in ('field','country_code'):
            if not isinstance(expr,parser.Literal) or type(expr.value) is not str:
                binder.fail('PROFILE_UNCOVERED','ECONOMIC_ARGUMENT','Use literal country and field codes.',arg.span)
        elif key in ('field','gaps','lookahead'):
            allowed = ([family+'.'+f for f in field_names(family, binder.catalog.language_version)] if key=='field'
                       else ['barmerge.'+key+'_'+suffix for suffix in ('on','off')])
            if not isinstance(expr, parser.Reference) or expr.name not in allowed:
                binder.fail('PROFILE_UNCOVERED','ACTION_ARGUMENT',f'Expected one of {allowed}.',arg.span)
            expr = parser.Literal(expr.name if key=='field' else expr.name.rsplit('_',1)[1],expr.span)
        elif key == 'currency' and isinstance(expr,parser.Reference) and expr.name == 'syminfo.currency':
            expr = parser.Literal('',expr.span)
        elif key in ('from','to','currency') and isinstance(expr,parser.Reference) and re.fullmatch(r'currency\.[A-Z]{3,4}',expr.name):
            expr = parser.Literal(expr.name.split('.')[1],expr.span)
        if key in ('from','to','ignore_invalid_currency','ignore_invalid_symbol','currency') and not isinstance(expr,parser.Literal):
            binder.fail('PROFILE_UNCOVERED','ACTION_ARGUMENT','Use a literal corporate-action option.',arg.span)
        args.append(replace(arg,expression=expr))
    if ('financial_id' in options and 'period' in options and
            not financial.supported(options['financial_id'], options['period'], binder.catalog.language_version)):
        binder.fail('PROFILE_UNCOVERED','ACTION_ARGUMENT','Unsupported financial metric and reporting period.',call.span)
    call = replace(call,arguments=tuple(args))
    bound = tuple(binder.expression(a.expression) for a in args)
    if modern and (dynamic or any(arg.value_type.qualifier=='series' for arg in bound)):
        contract=binder.catalog.contracts[contract.overload_id+'.evaluated']
    return binder.call(call,bound,signature,contract,top_level)
