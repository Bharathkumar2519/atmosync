import json
import time
import uuid

import pytest
from confluent_kafka import Consumer, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from common.settings import kafka_settings
from consumer.dedupe import Deduplicator
from consumer.processing import RawMessage, classify_batch

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def admin():
    a = AdminClient({"bootstrap.servers": kafka_settings().bootstrap_servers})
    try:
        a.list_topics(timeout=5)
    except KafkaException:
        pytest.skip("Kafka not reachable (run: docker compose up -d)")
    return a


@pytest.fixture
def topic(admin):
    name = f"atmosync.test.{uuid.uuid4().hex[:8]}"
    admin.create_topics([NewTopic(name, num_partitions=1, replication_factor=1)])[name].result(timeout=15)
    yield name
    admin.delete_topics([name])


def test_roundtrip_with_classification(topic, event_dict):
    bs = kafka_settings().bootstrap_servers
    p = Producer({"bootstrap.servers": bs})
    p.produce(topic, value=json.dumps(event_dict).encode())
    p.produce(topic, value=b"garbage")
    assert p.flush(10) == 0

    c = Consumer({"bootstrap.servers": bs, "group.id": f"test-{uuid.uuid4().hex}",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.subscribe([topic])
    msgs, deadline = [], time.time() + 25
    while len(msgs) < 2 and time.time() < deadline:
        for m in c.consume(10, 1.0):
            if not m.error():
                msgs.append(RawMessage(m.value(), m.topic(), m.partition(), m.offset()))
    c.close()

    result = classify_batch(msgs, Deduplicator())
    assert len(result.events) == 1 and len(result.dlq) == 1