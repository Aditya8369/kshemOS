"""Distributed pub/sub fan-out broker with monotonic sequence numbers and reconnect replay."""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class SubscriberQueue:
    """Bounded per-client queue that flags slow consumers for eviction."""

    subscriber_id: str
    channel: str
    max_size: int = 32
    queue: deque[dict[str, Any]] = field(default_factory=deque)
    evicted: bool = False
    _notify_loop: asyncio.AbstractEventLoop | None = field(default=None, repr=False, compare=False)
    _notify_event: asyncio.Event | None = field(default=None, repr=False, compare=False)

    def set_notifier(self, loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
        """Register an asyncio loop/event pair to wake up async consumers on push."""
        self._notify_loop = loop
        self._notify_event = event
        if self.queue or self.evicted:
            self._notify()

    def _notify(self) -> None:
        if self._notify_loop is not None and self._notify_event is not None:
            try:
                self._notify_loop.call_soon_threadsafe(self._notify_event.set)
            except RuntimeError:
                pass

    def push(self, event: dict[str, Any]) -> bool:
        if self.evicted:
            return False
        if len(self.queue) >= self.max_size:
            self.evicted = True
            self.queue.clear()
            self._notify()
            return False
        self.queue.append(event)
        self._notify()
        return True

    def drain(self) -> list[dict[str, Any]]:
        items = list(self.queue)
        self.queue.clear()
        return items


class ClusterPubSubBus:
    """Shared pub/sub bus connecting multiple worker EventBroker instances."""

    def __init__(self, ring_size: int = 256) -> None:
        self._lock = threading.RLock()
        self._ring_size = max(1, ring_size)
        self._seq: dict[str, int] = {}
        self._history: dict[str, deque[dict[str, Any]]] = {}
        self._brokers: list[EventBroker] = []

    def register_broker(self, broker: EventBroker) -> None:
        with self._lock:
            if broker not in self._brokers:
                self._brokers.append(broker)

    def publish(self, channel: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            next_seq = self._seq.get(channel, 0) + 1
            self._seq[channel] = next_seq
            event = {
                "channel": channel,
                "seq": next_seq,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": payload,
            }
            ring = self._history.setdefault(channel, deque(maxlen=self._ring_size))
            ring.append(event)
            brokers = list(self._brokers)

        for broker in brokers:
            broker._deliver_local(channel, event)
        return event

    def replay_since(self, channel: str, last_seq: int) -> list[dict[str, Any]]:
        with self._lock:
            ring = self._history.get(channel)
            if not ring:
                return []
            return [ev for ev in ring if ev["seq"] > last_seq]

    def needs_resync(self, channel: str, last_seq: int) -> bool:
        """Return True if events after last_seq were evicted from the bounded replay ring."""
        with self._lock:
            ring = self._history.get(channel)
            if not ring:
                return False
            earliest_seq = int(ring[0]["seq"])
            return last_seq + 1 < earliest_seq

    def reset(self) -> None:
        with self._lock:
            self._seq.clear()
            self._history.clear()


class EventBroker:
    """Worker-local broker connected to a ClusterPubSubBus."""

    def __init__(self, bus: ClusterPubSubBus | None = None, max_client_queue: int = 32) -> None:
        self.bus = bus or ClusterPubSubBus()
        self.max_client_queue = max(1, max_client_queue)
        self._lock = threading.RLock()
        self._subscribers: dict[str, dict[str, SubscriberQueue]] = {}
        self.bus.register_broker(self)

    def subscribe(self, channel: str, subscriber_id: str, last_seq: int | None = None) -> SubscriberQueue:
        sub = SubscriberQueue(
            subscriber_id=subscriber_id,
            channel=channel,
            max_size=self.max_client_queue,
        )
        if last_seq is not None:
            for ev in self.bus.replay_since(channel, last_seq):
                sub.push(ev)
        with self._lock:
            self._subscribers.setdefault(channel, {})[subscriber_id] = sub
        return sub

    def unsubscribe(self, channel: str, subscriber_id: str) -> None:
        with self._lock:
            subs = self._subscribers.get(channel)
            if subs:
                subs.pop(subscriber_id, None)

    def publish(self, channel: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.bus.publish(channel, payload)

    def _deliver_local(self, channel: str, event: dict[str, Any]) -> None:
        with self._lock:
            subs = self._subscribers.get(channel, {})
            evicted_ids = [sid for sid, sub in subs.items() if not sub.push(event)]
            for sid in evicted_ids:
                subs.pop(sid, None)

    def active_subscriber_ids(self, channel: str) -> list[str]:
        with self._lock:
            return list(self._subscribers.get(channel, {}).keys())


shared_cluster_bus = ClusterPubSubBus()
default_event_broker = EventBroker(bus=shared_cluster_bus)


def broadcast_new_incident(region: str, incident: dict[str, Any]) -> dict[str, Any]:
    """Broadcast a NEW_INCIDENT event to region-subscribed WebSocket clients."""
    channel = f"officer-feed:{(region or 'national').strip().lower()}"
    return shared_cluster_bus.publish(
        channel,
        {"event_type": "NEW_INCIDENT", "region": region, "incident": incident},
    )


def broadcast_freeze_ack(region: str, ack_payload: dict[str, Any]) -> dict[str, Any]:
    """Broadcast a FREEZE_ACK event to region-subscribed WebSocket clients."""
    channel = f"officer-feed:{(region or 'national').strip().lower()}"
    return shared_cluster_bus.publish(
        channel,
        {"event_type": "FREEZE_ACK", "region": region, "ack": ack_payload},
    )
