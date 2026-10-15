import asyncio
import logging
from typing import Dict, List, Callable, Any, Optional
from nexus_ai.agent.models import AgentEvent

logger = logging.getLogger("nexus.agent.events")

class EventBus:
    def __init__(self):
        self._listeners: List[Callable[[AgentEvent], Any]] = []
        self._queues: Dict[str, List[asyncio.Queue]] = {} # task_id -> queues
        self._event_history: Dict[str, List[AgentEvent]] = {} # task_id -> history
        self._sequence_counters: Dict[str, int] = {} # task_id -> last seq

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

    def get_events(self, task_id: str, since_seq: int = 0) -> List[AgentEvent]:
        history = self._event_history.get(task_id, [])
        if since_seq <= 0:
            return list(history)
        return [evt for evt in history if evt.sequence_number > since_seq]

    async def publish(self, event: AgentEvent):
        # Assign monotonic sequence number
        tid = event.task_id
        if tid:
            current_seq = self._sequence_counters.get(tid, 0) + 1
            self._sequence_counters[tid] = current_seq
            if not event.sequence_number:
                event.sequence_number = current_seq

            if tid not in self._event_history:
                self._event_history[tid] = []
            self._event_history[tid].append(event)
            # Bound history per task in memory to 200 events
            if len(self._event_history[tid]) > 200:
                self._event_history[tid] = self._event_history[tid][-200:]

        # Persist event to checkpoints DB asynchronously if available
        try:
            from nexus_ai.agent.checkpoints import checkpoint_manager
            checkpoint_manager.record_event(event)
        except Exception:
            pass

        # Notify global listeners
        for listener in list(self._listeners):
            try:
                res = listener(event)
                if asyncio.iscoroutine(res):
                    await res
            except Exception as e:
                logger.error(f"Error in event listener: {e}", exc_info=True)

        # Notify task queues
        if tid and tid in self._queues:
            for q in list(self._queues[tid]):
                try:
                    await q.put(event)
                except Exception:
                    pass

# Global singleton event bus
event_bus = EventBus()

