"""Tests for distributed pub/sub fan-out, reconnect replay, and slow-consumer eviction."""

from app.services.ws_pubsub_broker import ClusterPubSubBus, EventBroker


def test_cross_broker_fanout_and_last_seq_replay():
    bus = ClusterPubSubBus(ring_size=10)
    broker_a = EventBroker(bus=bus)
    broker_b = EventBroker(bus=bus)

    sub_b = broker_b.subscribe("MH-PUNE", "officer-b")
    e1 = broker_a.publish("MH-PUNE", {"incident_id": "INC-1", "severity": "high"})
    e2 = broker_a.publish("MH-PUNE", {"incident_id": "INC-2", "severity": "critical"})

    delivered = sub_b.drain()
    assert [d["seq"] for d in delivered] == [e1["seq"], e2["seq"]]

    # Simulate reconnect from last_seq=1 -> only event 2 is replayed
    reconnected = broker_b.subscribe("MH-PUNE", "officer-c", last_seq=1)
    replayed = reconnected.drain()
    assert len(replayed) == 1
    assert replayed[0]["seq"] == 2
    assert replayed[0]["payload"]["incident_id"] == "INC-2"


def test_slow_consumer_evicted_without_blocking_healthy_subscribers():
    bus = ClusterPubSubBus()
    broker = EventBroker(bus=bus, max_client_queue=2)

    slow_sub = broker.subscribe("DL-NEW", "slow-client")
    fast_sub = broker.subscribe("DL-NEW", "fast-client")

    broker.publish("DL-NEW", {"n": 1})
    fast_sub.drain()
    broker.publish("DL-NEW", {"n": 2})
    fast_sub.drain()
    # 3rd unread event overflows slow_sub (max_size=2) and evicts it
    broker.publish("DL-NEW", {"n": 3})

    assert slow_sub.evicted is True
    assert "slow-client" not in broker.active_subscriber_ids("DL-NEW")
    assert "fast-client" in broker.active_subscriber_ids("DL-NEW")
    assert len(fast_sub.drain()) == 1
