"""Validate local Pine Seeds and Quandl archives before snapshot publication."""

from packages.contracts.calendar import MAX_TIME, UTC_DAY_MS
from packages.contracts.legacy_data import (
    QUANDL_PROVIDER, SEED_PROVIDER, SEED_SCHEMA, columns_valid, quandl_symbol, seed_symbol,
)
from packages.contracts.wire import digest
from packages.marketdata import MAX_BARS, from_payload


def day(time, minimum=0):
    if type(time) is not int or not minimum <= time < MAX_TIME or time % UTC_DAY_MS:
        raise ValueError('Legacy data timestamps require UTC midnight in the supported date range.')
    return time


def decode(payload):
    rows = payload.get('rows')
    if type(rows) is not list or not 1 <= len(rows) <= MAX_BARS:
        raise ValueError('Legacy data input needs a nonempty bounded list of rows.')
    if payload['schema_version'] == SEED_SCHEMA:
        if payload.keys() != {'schema_version','source','symbol','revision','rows'}:
            raise ValueError('Invalid Pine Seeds data input fields.')
        symbol = seed_symbol(payload['source'],payload['symbol'])
        for row in rows:
            if type(row) is not dict or row.keys() != {'time','open','high','low','close','volume'}:
                raise ValueError('Pine Seeds requires daily OHLCV rows.')
            day(row['time'])
        metadata = {key:payload[key] for key in ('source','symbol','revision')}
        provider,schema = SEED_PROVIDER,'openpine.historical-bars.2'
    else:
        if (payload.keys() != {'schema_version','ticker','columns','index','rows'}
                or not columns_valid(payload['columns'])):
            raise ValueError('Invalid Quandl table input fields or column names.')
        index = payload['index']
        symbol = quandl_symbol(payload['ticker'],index)
        if index >= len(payload['columns']):
            raise ValueError('Requested Quandl column does not occur in the pinned table.')
        bars = []
        for row in rows:
            if (type(row) is not dict or row.keys() != {'available_at_ms','values'}
                    or type(row['values']) is not list or len(row['values']) != len(payload['columns'])
                    or any(value is not None and type(value) not in (float,int) for value in row['values'])):
                raise ValueError('Quandl values must follow the pinned numeric column order.')
            opening = day(row['available_at_ms'],UTC_DAY_MS) - UTC_DAY_MS
            bars.append({'time':opening,'close':row['values'][index]})
        metadata = {key:payload[key] for key in ('ticker','columns','index')}
        provider,schema = QUANDL_PROVIDER,'openpine.historical-bars.1'
        rows = bars
    metadata['source_sha256'] = digest({key:value for key,value in payload.items() if key != 'index'})
    data = from_payload({'schema_version':schema,'context_id':symbol,'symbol':symbol,'timeframe':'D','bars':rows})
    return data, {'provider':provider,'gap_policy':'preserve','legacy_data':metadata}
