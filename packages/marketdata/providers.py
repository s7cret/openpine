"""Historical provider boundary and immutable, replayable data snapshots."""

import hashlib
from dataclasses import asdict, replace
from pathlib import Path
from typing import Protocol

from packages.contracts import Diagnostic, OpenPineError
from packages.contracts.marketdata import DataQuery, MarketSnapshot
from packages.contracts.wire import canonical, digest, loads, read_json, immutable_json
from packages.marketdata import MAX_BYTES, data_identity, from_payload, invalid


class HistoricalProvider(Protocol):
    def fetch(self, query: DataQuery) -> MarketSnapshot: ...


def validate_query(query):
    if type(query) is not DataQuery or any(type(v) is not str or not v.strip() or len(v) > 256 for v in (query.symbol, query.timeframe)):
        invalid("Invalid data query identity.")
    if type(query.start_ms) is not int or type(query.end_ms) is not int or not 0 <= query.start_ms < query.end_ms < 2**63:
        invalid("Data range requires 0 <= start < end < 2^63, in UTC milliseconds.")


def data_payload(data):
    data_identity(data)
    payload = asdict(data)
    if data.schema_version.endswith(".1"):
        payload["bars"] = [{"time": b.time, "close": b.close} for b in data.bars]
    else:
        payload["bars"] = [asdict(b) for b in data.bars]
    return payload


def make_snapshot(data, provenance):
    if type(provenance) is not dict or not provenance.get("provider"):
        invalid("Snapshot provenance requires a provider.")
    from packages.contracts.legacy_data import validate_binding
    try:
        validate_binding(data.symbol,data.timeframe,provenance)
        if 'trade_prints' in provenance or 'intrabar_ohlcv' in provenance:
            from packages.contracts.market_prints import validate
            validate(data,provenance)
    except ValueError as error:
        invalid(str(error))
    if 'market_schedule' in provenance:
        from packages.contracts.market_schedule import MarketSchedule
        schedule=MarketSchedule.from_payload(provenance['market_schedule'],data.timeframe)
        for bar in data.bars:
            schedule.require_open(bar.time)
    if 'environment' in provenance:
        from packages.contracts.environment import validate_instrument_envelope
        validate_instrument_envelope(provenance['environment'])
    if 'trading_rules' in provenance:
        from packages.contracts.economics import validate_rules
        validate_rules(provenance['trading_rules'])
    if 'symbol_catalog' in provenance:
        from packages.contracts.optional_symbols import resolutions
        if provenance['symbol_catalog'] is None:invalid('Expected a pinned symbol catalog.')
        resolutions([], [(data.symbol,data.timeframe)], provenance['symbol_catalog'])
    raw = canonical(provenance)
    if len(raw) > 65536:
        if len(canonical({k:v for k,v in provenance.items() if k != 'trade_prints'})) > 65536:
            invalid("Snapshot provenance exceeds 64 KiB.")
        if len(raw) > 8 * 1024**2:
            invalid("Snapshot with ordered trade windows exceeds 8 MiB of provenance.")
    body = {"schema_version": "openpine.market-snapshot.1", "data": data_payload(data),
            "data_sha256": data_identity(data).sha256, "provenance": loads(raw)}
    return MarketSnapshot(data, raw, digest(body))


def snapshot_payload(snapshot):
    checked = make_snapshot(snapshot.data, loads(snapshot.provenance))
    if checked.sha256 != snapshot.sha256:
        invalid("Snapshot identity mismatch.")
    return {"schema_version": "openpine.market-snapshot.1", "sha256": checked.sha256,
            "data": data_payload(checked.data), "data_sha256": data_identity(checked.data).sha256,
            "provenance": loads(checked.provenance)}


def snapshot_from_payload(payload):
    if type(payload) is not dict or payload.keys() != {"schema_version", "sha256", "data", "data_sha256", "provenance"} or payload["schema_version"] != "openpine.market-snapshot.1":
        invalid("Unknown snapshot schema/fields.")
    data = from_payload(payload["data"])
    result = make_snapshot(data, payload["provenance"])
    if result.sha256 != payload["sha256"] or data_identity(data).sha256 != payload["data_sha256"]:
        invalid("Snapshot content hash mismatch.")
    return result


def input_snapshot(payload):
    from packages.contracts.legacy_data import QUANDL_SCHEMA, SEED_SCHEMA
    from .seed_archive import ARCHIVE, decode_csv
    if type(payload) is dict and payload.get('schema_version') == ARCHIVE:
        try:
            payload = decode_csv(payload)
        except ValueError as error:
            invalid(str(error))
    if type(payload) is dict and payload.get('schema_version') == 'openpine.market-input.5':
        metadata = {'trade_prints','intrabar_ohlcv','market_schedule','symbol_catalog','environment','trading_rules'}
        if (not {'schema_version','data'} <= payload.keys() <= {'schema_version','data',*metadata}
                or not {'trade_prints','intrabar_ohlcv'}.intersection(payload)):
            invalid('Market input 5 requires trade windows or intrabar OHLCV.')
        return make_snapshot(from_payload(payload['data']), {'provider':'uploaded-file.1','gap_policy':'preserve',
            **{k:payload[k] for k in metadata if k in payload}})
    if type(payload) is dict and payload.get('schema_version') in (QUANDL_SCHEMA,SEED_SCHEMA):
        from .legacy_data import decode
        try:
            return make_snapshot(*decode(payload))
        except ValueError as error:
            invalid(str(error))
    if type(payload) is dict and payload.get('schema_version') == 'openpine.market-input.4':
        metadata=('market_schedule','symbol_catalog','environment','trading_rules')
        if not {'schema_version','data','market_schedule'} <= payload.keys() <= {'schema_version','data',*metadata}:
            invalid('Scheduled market input requires data and a pinned market schedule.')
        return make_snapshot(from_payload(payload['data']),{'provider':'uploaded-file.1','gap_policy':'preserve',
            **{k:payload[k] for k in metadata if k in payload}})
    if type(payload) is dict and payload.get('schema_version') == 'openpine.market-input.3':
        if not {'schema_version','data','symbol_catalog'} <= payload.keys() <= {'schema_version','data','symbol_catalog','environment','trading_rules'}:
            invalid('Invalid market input fields for symbol catalog.')
        return make_snapshot(from_payload(payload['data']),{'provider':'uploaded-file.1','gap_policy':'preserve',
            **{k:payload[k] for k in ('symbol_catalog','environment','trading_rules') if k in payload}})
    if type(payload) is dict and payload.get('schema_version')=='openpine.market-input.2':
        if payload.keys()!={'schema_version','data','environment','trading_rules'}:invalid('Economic market input requires exact data/environment/rules fields.')
        return make_snapshot(from_payload(payload['data']),{'provider':'uploaded-file.1','gap_policy':'preserve','environment':payload['environment'],'trading_rules':payload['trading_rules']})
    if type(payload) is dict and payload.get('schema_version')=='openpine.market-input.1':
        if payload.keys()!={'schema_version','data','environment'}:invalid('Market input requires exact data/environment fields.')
        from packages.contracts.environment import validate_instrument_envelope
        validate_instrument_envelope(payload['environment'])
        return make_snapshot(from_payload(payload['data']),{'provider':'uploaded-file.1','gap_policy':'preserve','environment':payload['environment']})
    if type(payload) is dict and payload.get("schema_version") == "openpine.market-snapshot.1":
        return snapshot_from_payload(payload)
    return make_snapshot(from_payload(payload), {"provider": "uploaded-file.1", "gap_policy": "preserve"})


class SnapshotStore:
    def __init__(self, directory):
        self.directory = Path(directory)

    def save(self, snapshot):
        payload = snapshot_payload(snapshot)
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / (snapshot.sha256 + ".json")
        try:
            immutable_json(path, payload)
        except ValueError as error:
            invalid(str(error))
        return path

    def load(self, sha256):
        if type(sha256) is not str or len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            invalid("Invalid snapshot identifier.")
        payload = read_json(self.directory / (sha256 + ".json"), max_bytes=16 * 1024 * 1024)
        result = snapshot_from_payload(payload)
        if result.sha256 != sha256:
            invalid("Snapshot does not belong to this identifier.")
        return result


class FileProvider:
    def __init__(self, path):
        self.path = Path(path)

    def fetch(self, query):
        validate_query(query)
        with self.path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        try:
            payload = loads(raw, max_bytes=MAX_BYTES)
        except ValueError as error:
            invalid(str(error))
        data = from_payload(payload)
        if (data.symbol, data.timeframe) != (query.symbol, query.timeframe):
            invalid("Requested symbol/timeframe differs from the file.")
        bars = tuple(b for b in data.bars if query.start_ms <= b.time < query.end_ms)
        if not bars:
            raise OpenPineError(Diagnostic("INPUT_UNAVAILABLE", "DATA_EMPTY", "No bars in the requested range."))
        selected = replace(data, bars=bars)
        return make_snapshot(selected, {"provider": "file.1", "source_sha256": hashlib.sha256(raw).hexdigest(),
                                        "query": asdict(query), "gap_policy": "preserve", "range": "[start,end)"})
