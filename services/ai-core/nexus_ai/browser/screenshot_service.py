import base64
import time
import logging
from typing import Optional, Dict, Any, Tuple
from playwright.async_api import Page

logger = logging.getLogger("nexus.browser.screenshot")

class ScreenshotService:
    """
    Manages real-time screenshot capture, downsampling, caching,
    and visual grounding coordinate transformations.
    """
    def __init__(self):
        self._last_screenshot_b64: Optional[str] = None
        self._last_capture_time: float = 0.0
        self._cache_ttl_sec: float = 0.25 # 250ms cache to prevent screenshot thrashing during rapid requests

    async def capture_viewport(
        self,
        page: Page,
        quality: int = 75,
        force_fresh: bool = False,
        full_page: bool = False
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Captures the current page viewport and returns (base64_data, metadata).
        Uses JPEG format for high-speed streaming to desktop canvas/UI.
        """
        now = time.time()
        if not force_fresh and self._last_screenshot_b64 and (now - self._last_capture_time) < self._cache_ttl_sec:
            vp = page.viewport_size or {"width": 1280, "height": 800}
            meta = {
                "width": vp["width"],
                "height": vp["height"],
                "timestamp": self._last_capture_time,
                "cached": True
            }
            return self._last_screenshot_b64, meta

        try:
            # Capture as JPEG buffer
            screenshot_bytes = await page.screenshot(
                type="jpeg",
                quality=quality,
                full_page=full_page,
                timeout=5000
            )
            b64_str = base64.b64encode(screenshot_bytes).decode("utf-8")
            self._last_screenshot_b64 = b64_str
            self._last_capture_time = now

            vp = page.viewport_size or {"width": 1280, "height": 800}
            meta = {
                "width": vp["width"],
                "height": vp["height"],
                "timestamp": now,
                "format": "jpeg",
                "quality": quality,
                "bytes_len": len(screenshot_bytes),
                "cached": False
            }
            return b64_str, meta
        except Exception as e:
            logger.error(f"Failed to capture viewport screenshot: {e}")
            # Fallback to last cached if available
            if self._last_screenshot_b64:
                return self._last_screenshot_b64, {"error": str(e), "cached": True}
            raise e

    def get_latest_cached(self) -> Optional[str]:
        return self._last_screenshot_b64

# Global default screenshot service
screenshot_service = ScreenshotService()
