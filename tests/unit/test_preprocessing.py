import json
import uuid

from consumer.dedupe import Deduplicator
from consumer.processing import RawMessage, classify_batch


def msg(value, offset=0):
    return RawMessage(value=value, topic="t", partition=0, offset=offset)


def test_valid_message_passes(event_dict):
    r = classify_batch([msg(json.dumps(event_dict).encode())], Deduplicator())
    assert len(r.events) == 1 and not r.dlq and r.duplicates == 0


def test_malformed_json_goes_to_dlq():
    r = classify_batch([msg(b"hello-atmosync", offset=7)], Deduplicator())
    assert len(r.dlq) == 1 and r.dlq[0]["source_offset"] == 7 and not r.events


def test_out_of_range_goes_to_dlq(event_dict):
    event_dict["temperature_c"] = 999
    r = classify_batch([msg(json.dumps(event_dict).encode())], Deduplicator())
    assert len(r.dlq) == 1 and "temperature_c" in r.dlq[0]["reason"]


def test_none_value_goes_to_dlq():
    r = classify_batch([msg(None)], Deduplicator())
    assert len(r.dlq) == 1


def test_duplicate_within_batch(event_dict):
    raw = json.dumps(event_dict).encode()
    r = classify_batch([msg(raw), msg(raw, 1)], Deduplicator())
    assert len(r.events) == 1 and r.duplicates == 1


def test_duplicate_across_batches(event_dict):
    d = Deduplicator()
    raw = json.dumps(event_dict).encode()
    r1 = classify_batch([msg(raw)], d)
    d.add_many(e.event_id for e in r1.events)
    r2 = classify_batch([msg(raw, 1)], d)
    assert not r2.events and r2.duplicates == 1


def test_not_deduped_until_marked_processed(event_dict):
    d = Deduplicator()
    raw = json.dumps(event_dict).encode()
    assert len(classify_batch([msg(raw)], d).events) == 1
    assert len(classify_batch([msg(raw)], d).events) == 1  # failed write must be retryable


def test_capacity_evicts_oldest():
    d = Deduplicator(capacity=2)
    ids = [str(uuid.uuid4()) for _ in range(3)]
    d.add_many(ids)
    assert not d.contains(ids[0]) and d.contains(ids[2]) and len(d) == 2