import logging
import time

from confluent_kafka import KafkaException

logger = logging.getLogger("atmosync.kafka")


def wait_for_kafka(client, topic: str, attempts: int = 5, delay_s: float = 3.0) -> None:
    """Verify the broker is reachable and the topic exists. Works for Producer and Consumer."""
    last_error = "unknown"
    for attempt in range(1, attempts + 1):
        try:
            md = client.list_topics(topic=topic, timeout=10)
            t = md.topics.get(topic)
            if t is None or t.error is not None:
                raise RuntimeError(f"topic '{topic}' not found (run: docker compose up -d kafka-init)")
            return
        except (KafkaException, RuntimeError) as exc:
            last_error = str(exc)
            logger.warning("Kafka check %d/%d failed: %s", attempt, attempts, last_error)
            time.sleep(delay_s * attempt)
    raise ConnectionError(f"Kafka not ready after {attempts} attempts: {last_error}")