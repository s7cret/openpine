"""Wire representation of a persisted public observation."""
from .market import InstrumentKey, timestamp


def event(key,channel,row):
    if (type(key) is not InstrumentKey or type(channel) is not str or not channel
            or type(row) is not dict or not timestamp(row.get('time_ms')) or not timestamp(row.get('received_at'))):
        raise ValueError('Invalid event envelope.')
    return dict(schema_version='openpine.venue-event.1',instrument_id=key.key,provider_id=key.exchange,
        event_type=channel,exchange_time=row['time_ms'] if row.get('time_source')!='observed' and row.get('kind')!='gap' else None,
        received_time=row['received_at'],available_time=max(row['time_ms'],row['received_at']),
        sequence_id=row.get('sequence',row.get('update_id',row.get('trade_id'))),payload=row)
