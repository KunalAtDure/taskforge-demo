"""Event bus: every workflow event is persisted, then fanned out to live SSE subscribers."""

from __future__ import annotations

import asyncio
from typing import Any

from app.models.db import Event, session


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def publish(
        self,
        type: str,
        message: str,
        *,
        run_id: int | None = None,
        agent_id: str | None = None,
        data: dict[str, Any] | None = None,
        simulated: bool = False,
    ) -> dict[str, Any]:
        with session() as db:
            event = Event(run_id=run_id, agent_id=agent_id, type=type, message=message, data=data or {}, simulated=simulated)
            db.add(event)
            db.commit()
            payload = serialize_event(event)
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass
        return payload


def serialize_event(event: Event) -> dict[str, Any]:
    return {
        "id": event.id,
        "run_id": event.run_id,
        "ts": event.ts.isoformat(),
        "agent_id": event.agent_id,
        "type": event.type,
        "message": event.message,
        "data": event.data,
        "simulated": event.simulated,
    }


bus = EventBus()
