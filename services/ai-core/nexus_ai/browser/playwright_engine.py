import os
import asyncio
import logging
from typing import Optional, Dict, Any, List, Callable
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page, Error as PlaywrightError

logger = logging.getLogger("nexus.browser.engine")

class PlaywrightEngine:
    """
    Manages the lifecycle of the Playwright Chromium runtime, browser contexts,
    persistent profiles, viewport configuration, and network/console listeners.
    """
    def __init__(
        self,
        user_data_dir: Optional[str] = None,
        downloads_dir: Optional[str] = None,
        headless: bool = True,
        viewport_width: int = 1280,
        viewport_height: int = 800
    ):
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.headless = headless
        self.viewport = {"width": viewport_width, "height": viewport_height}

        # Directories
        base_nexus_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".nexus"))
        self.user_data_dir = user_data_dir or os.path.join(base_nexus_dir, "browser_profile")
        self.downloads_dir = downloads_dir or os.path.join(base_nexus_dir, "browser_downloads")
        os.makedirs(self.user_data_dir, exist_ok=True)
        os.makedirs(self.downloads_dir, exist_ok=True)

        # Listeners & diagnostics
        self.console_errors: List[Dict[str, Any]] = []
        self.network_failures: List[Dict[str, Any]] = []
        self._on_page_created_callbacks: List[Callable[[Page], Any]] = []
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock: Optional[asyncio.Lock] = None
        self._lock_loop: Optional[asyncio.AbstractEventLoop] = None

    def _get_lock(self) -> asyncio.Lock:
        current_loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not current_loop:
            self._lock = asyncio.Lock()
            self._lock_loop = current_loop
        return self._lock

    async def initialize(self) -> BrowserContext:
        """Launches or attaches to the managed Chromium browser context."""
        async with self._get_lock():
            current_loop = asyncio.get_running_loop()
            if self.context and (self._loop is not current_loop or (self._loop and self._loop.is_closed())):
                logger.info("Event loop changed or closed, resetting Playwright context...")
                self.context = None
                self.playwright = None

            if self.context and not self.context.pages:
                try:
                    # Test if context is healthy
                    await self.context.new_page()
                except Exception:
                    await self._unsafe_close()

            if self.context:
                return self.context

            try:
                logger.info("Starting managed Playwright Chromium engine...")
                self._loop = current_loop
                self.playwright = await async_playwright().start()

                # Launch with anti-detection flags and smooth rendering
                args = [
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu-program-cache",
                    "--hide-scrollbars",
                ]

                # Clean stale browser locks if any to prevent hanging on launch
                for root_dir, _, files in os.walk(self.user_data_dir):
                    for fname in files:
                        if fname in ("LOCK", "SingletonLock", "SingletonCookie", "SingletonSocket"):
                            try:
                                os.remove(os.path.join(root_dir, fname))
                            except Exception:
                                pass

                # Use persistent context to preserve authenticated user sessions if desired
                self.context = await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=self.user_data_dir,
                    headless=self.headless,
                    viewport=self.viewport,
                    downloads_path=self.downloads_dir,
                    accept_downloads=True,
                    args=args,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 NexusAI/6.1"
                )

                # Register page listener to bind network and console diagnostics
                self.context.on("page", self._setup_page_listeners)
                for page in self.context.pages:
                    self._setup_page_listeners(page)

                logger.info("Playwright Chromium engine initialized successfully.")
                return self.context
            except Exception as e:
                logger.error(f"Failed to start Playwright engine: {e}")
                await self._unsafe_close()
                raise e

    def _setup_page_listeners(self, page: Page):
        """Attaches console error, network failure, and dialog auto-handlers."""
        def on_console(msg):
            if msg.type in ("error", "warning"):
                self.console_errors.append({
                    "type": msg.type,
                    "text": msg.text,
                    "location": msg.location,
                    "timestamp": asyncio.get_event_loop().time()
                })
                # Cap list size
                if len(self.console_errors) > 200:
                    self.console_errors.pop(0)

        def on_request_failed(request):
            self.network_failures.append({
                "url": request.url,
                "method": request.method,
                "failure": request.failure,
                "timestamp": asyncio.get_event_loop().time()
            })
            if len(self.network_failures) > 200:
                self.network_failures.pop(0)

        # Dialog auto-dismiss/accept
        async def on_dialog(dialog):
            logger.info(f"Auto-accepting browser dialog: {dialog.type} ({dialog.message})")
            try:
                await dialog.accept()
            except Exception:
                pass

        page.on("console", on_console)
        page.on("requestfailed", on_request_failed)
        page.on("dialog", lambda d: asyncio.create_task(on_dialog(d)))

        for cb in self._on_page_created_callbacks:
            try:
                cb(page)
            except Exception as e:
                logger.error(f"Error in page created callback: {e}")

    def on_page_created(self, callback: Callable[[Page], Any]):
        self._on_page_created_callbacks.append(callback)

    async def get_active_page(self) -> Page:
        """Returns the current page or creates a new one if none open."""
        ctx = await self.initialize()
        if not ctx.pages:
            page = await ctx.new_page()
            return page
        return ctx.pages[-1]

    async def recover_if_crashed(self) -> Page:
        """Detects if browser was closed or crashed and recovers."""
        try:
            if self.context and self.context.pages:
                page = self.context.pages[-1]
                # Test connectivity
                await page.evaluate("() => document.readyState")
                return page
        except Exception as e:
            logger.warning(f"Browser recovery triggered: {e}")

        await self.close()
        return await self.get_active_page()

    def get_console_errors(self) -> List[Dict[str, Any]]:
        return list(self.console_errors)

    def get_network_failures(self) -> List[Dict[str, Any]]:
        return list(self.network_failures)

    def clear_diagnostics(self):
        self.console_errors.clear()
        self.network_failures.clear()

    async def close(self):
        """Closes browser context and terminates Playwright gracefully."""
        async with self._get_lock():
            await self._unsafe_close()

    async def _unsafe_close(self):
        if self.context:
            try:
                await self.context.close()
            except Exception:
                pass
            self.context = None

        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
            self.playwright = None
        self._loop = None
        logger.info("Playwright engine closed.")
