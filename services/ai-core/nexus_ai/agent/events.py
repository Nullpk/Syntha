import asyncio
import logging
from typing import Dict, List, Callable, Any, Optional
from nexus_ai.agent.models import AgentEvent

logger = logging.getLogger("nexus.agent.events")

class EventBus:
    def __init__(self):
        self._listeners: List[Callable[[AgentEvent], Any]] = []
        self._queues: Dict[str, List[asyncio.Queue]] = {} # task_id -> queues

    def subscribe(self, callback: Callable[[AgentEvent], Any]):
        self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[AgentEvent], Any]):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def subscribe_task_queue(self, task_id: str) -> asyncio.Queue:
        if task_id not in self._queues:
            self._queues[task_id] = []
        q = asyncio.Queue()
        self._queues[task_id].append(q)
        return q

    def unsubscribe_task_queue(self, task_id: str, q: asyncio.Queue):
        if task_id in self._queues and q in self._queues[task_id]:
            self._queues[task_id].remove(q)
            if not self._queues[task_id]:
                del self._queues[task_id]

    async def publish(self, event: AgentEvent):
        # Notify global listeners
        for listener in self._listeners:
            try:
                res = listener(event)
                if asyncio.iscoroutine(res):
                    await res
            except Exception as e:
                logger.error(f"Error in event listener: {e}", exc_info=True)

        # Notify task queues
        if event.task_id in self._queues:
            for q in list(self._queues[event.task_id]):
                await q.put(event)

# Global singleton event bus
event_bus = EventBus()
