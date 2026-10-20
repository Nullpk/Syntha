"""One bounded native worker: loading, generation and streaming share a boundary."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading


class InferenceQueueFull(RuntimeError):
    pass


class InferenceQueue:
    def __init__(self, capacity=9):
        self._slots = threading.BoundedSemaphore(capacity)
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='nullpk')

    def submit(self, function, *args):
        if not self._slots.acquire(blocking=False):
            raise InferenceQueueFull('Local inference queue is full; retry after an active request finishes.')
        try:
            future = self._worker.submit(function, *args)
        except BaseException:
            self._slots.release()
            raise
        # Release only when native work actually stops, even if its caller cancels.
        future.add_done_callback(lambda unused: self._slots.release())
        return future

    async def run(self, function, *args):
        return await asyncio.wrap_future(self.submit(function, *args))

    def shutdown(self):
        self._worker.shutdown(wait=True, cancel_futures=True)


local_inference_queue = InferenceQueue()
