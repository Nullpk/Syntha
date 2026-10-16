import os
import uuid
import time
import asyncio
import logging
import urllib.parse
from typing import Dict, Any, List, Optional, Tuple
from playwright.async_api import Page, BrowserContext, Download

from nexus_ai.browser.playwright_engine import PlaywrightEngine
from nexus_ai.browser.browser_security import browser_security, BrowserSecurityError
from nexus_ai.browser.screenshot_service import screenshot_service
from nexus_ai.browser.observation_service import observation_service

logger = logging.getLogger("nexus.browser.session")

class TabInfo:
    def __init__(self, tab_id: str, page: Page):
        self.tab_id = tab_id
        self.page = page
        self.title = ""
        self.url = ""
        self.is_loading = False
        self.created_at = time.time()

    async def update_info(self):
        try:
            self.title = await self.page.title()
            self.url = self.page.url
        except Exception:
            pass

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tab_id": self.tab_id,
            "title": self.title or "New Tab",
            "url": self.url or "about:blank",
            "is_loading": self.is_loading
        }

class BrowserSession:
    """
    Manages an active browser session containing multiple tabs,
    executing navigation, interactions, and downloads.
    """
    def __init__(self, session_id: str, engine: PlaywrightEngine):
        self.session_id = session_id
        self.engine = engine
        self.tabs: Dict[str, TabInfo] = {}
        self.active_tab_id: Optional[str] = None
        self.downloads: List[Dict[str, Any]] = []
        self._action_history: List[Dict[str, Any]] = []

    async def initialize(self) -> str:
        """Initializes session and opens the first tab."""
        ctx = await self.engine.initialize()
        # Bind download event
        ctx.on("download", self._handle_download)

        if not ctx.pages:
            page = await ctx.new_page()
        else:
            page = ctx.pages[0]

        tab_id = f"tab_{uuid.uuid4().hex[:8]}"
        tab_info = TabInfo(tab_id, page)
        await tab_info.update_info()
        self.tabs[tab_id] = tab_info
        self.active_tab_id = tab_id
        return tab_id

    async def _handle_download(self, download: Download):
        """Processes and saves completed browser downloads."""
        try:
            filename = download.suggested_filename
            save_path = os.path.join(self.engine.downloads_dir, filename)
            await download.save_as(save_path)
            size = os.path.getsize(save_path) if os.path.exists(save_path) else 0

            download_info = {
                "filename": filename,
                "path": save_path,
                "url": download.url,
                "size_bytes": size,
                "timestamp": time.time()
            }
            self.downloads.append(download_info)
            logger.info(f"Completed download: {filename} ({size} bytes) -> {save_path}")
        except Exception as e:
            logger.error(f"Download handling error: {e}")

    async def ensure_active_page(self) -> Page:
        """Guarantees an open, active page exists in the session."""
        if self.active_tab_id and self.active_tab_id in self.tabs:
            tab = self.tabs[self.active_tab_id]
            if not tab.page.is_closed():
                return tab.page
            else:
                del self.tabs[self.active_tab_id]
                self.active_tab_id = None

        for tid, tab in list(self.tabs.items()):
            if not tab.page.is_closed():
                self.active_tab_id = tid
                return tab.page
            else:
                del self.tabs[tid]

        # No active tabs open, open a fresh tab
        await self.new_tab()
        if self.active_tab_id and self.active_tab_id in self.tabs:
            return self.tabs[self.active_tab_id].page

        # Fallback to engine page
        page = await self.engine.get_active_page()
        tab_id = f"tab_{uuid.uuid4().hex[:8]}"
        tab_info = TabInfo(tab_id, page)
        await tab_info.update_info()
        self.tabs[tab_id] = tab_info
        self.active_tab_id = tab_id
        return page

    def get_active_page(self) -> Page:
        if self.active_tab_id and self.active_tab_id in self.tabs:
            page = self.tabs[self.active_tab_id].page
            if not page.is_closed():
                return page
        for tid, tab in self.tabs.items():
            if not tab.page.is_closed():
                self.active_tab_id = tid
                return tab.page
        if self.engine and self.engine.context and self.engine.context.pages:
            for p in self.engine.context.pages:
                if not p.is_closed():
                    return p
        raise RuntimeError("No active tab open in browser session.")

    async def get_active_tab_info(self) -> Dict[str, Any]:
        if not self.active_tab_id or self.active_tab_id not in self.tabs:
            return {"tab_id": None, "title": "No Tabs", "url": "about:blank"}
        tab = self.tabs[self.active_tab_id]
        await tab.update_info()
        return tab.to_dict()

    async def get_all_tabs(self) -> List[Dict[str, Any]]:
        result = []
        for tab_id, tab in list(self.tabs.items()):
            try:
                await tab.update_info()
                res = tab.to_dict()
                res["is_active"] = (tab_id == self.active_tab_id)
                result.append(res)
            except Exception:
                pass
        return result

    async def new_tab(self, url: Optional[str] = None) -> Dict[str, Any]:
        ctx = await self.engine.initialize()
        page = await ctx.new_page()
        tab_id = f"tab_{uuid.uuid4().hex[:8]}"
        tab_info = TabInfo(tab_id, page)
        self.tabs[tab_id] = tab_info
        self.active_tab_id = tab_id

        if url:
            await self.navigate(url)
        else:
            await tab_info.update_info()

        return tab_info.to_dict()

    async def switch_tab(self, tab_id: str) -> Dict[str, Any]:
        if tab_id not in self.tabs:
            raise ValueError(f"Tab '{tab_id}' does not exist.")
        self.active_tab_id = tab_id
        page = self.tabs[tab_id].page
        await page.bring_to_front()
        await self.tabs[tab_id].update_info()
        return self.tabs[tab_id].to_dict()

    async def close_tab(self, tab_id: str) -> Dict[str, Any]:
        if tab_id not in self.tabs:
            return {"status": "not_found", "message": f"Tab '{tab_id}' does not exist."}

        page = self.tabs[tab_id].page
        try:
            await page.close()
        except Exception:
            pass
        del self.tabs[tab_id]

        if self.active_tab_id == tab_id:
            if self.tabs:
                self.active_tab_id = list(self.tabs.keys())[-1]
                await self.tabs[self.active_tab_id].page.bring_to_front()
            else:
                self.active_tab_id = None

        return {"status": "closed", "closed_tab_id": tab_id, "active_tab_id": self.active_tab_id}

    # ================= Navigation =================

    async def navigate(self, url: str) -> Dict[str, Any]:
        val_ok, err_msg = browser_security.validate_url(url)
        if not val_ok:
            raise BrowserSecurityError(err_msg)

        if not url.startswith("http://") and not url.startswith("https://") and not url.startswith("file://") and not url.startswith("about:"):
            url = f"https://{url}"

        page = await self.ensure_active_page()
        tab = self.tabs[self.active_tab_id]
        tab.is_loading = True
        try:
            # Navigate with DOMContentLoaded as baseline to handle heavy single-page apps
            response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            status_code = response.status if response else 200
            await tab.update_info()

            self._record_action("navigate", {"url": url, "status": status_code})
            return {
                "status": "success",
                "url": tab.url,
                "title": tab.title,
                "http_status": status_code
            }
        finally:
            tab.is_loading = False

    async def go_back(self) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        await page.go_back(wait_until="domcontentloaded", timeout=15000)
        tab = self.tabs[self.active_tab_id]
        await tab.update_info()
        self._record_action("go_back", {"url": tab.url})
        return {"status": "success", "url": tab.url, "title": tab.title}

    async def go_forward(self) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        await page.go_forward(wait_until="domcontentloaded", timeout=15000)
        tab = self.tabs[self.active_tab_id]
        await tab.update_info()
        self._record_action("go_forward", {"url": tab.url})
        return {"status": "success", "url": tab.url, "title": tab.title}

    async def reload(self) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        await page.reload(wait_until="domcontentloaded", timeout=20000)
        tab = self.tabs[self.active_tab_id]
        await tab.update_info()
        self._record_action("reload", {"url": tab.url})
        return {"status": "success", "url": tab.url, "title": tab.title}

    # ================= Interactions =================

    async def click(self, selector: Optional[str] = None, x: Optional[int] = None, y: Optional[int] = None) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        if x is not None and y is not None:
            await page.mouse.click(x, y)
            self._record_action("click_coords", {"x": x, "y": y})
            return {"status": "success", "action": "click", "coordinates": {"x": x, "y": y}}

        if not selector:
            raise ValueError("Must provide either 'selector' or coordinate pair ('x', 'y').")

        # Resolve ref_id if provided (e.g. @e1)
        resolved_selector = await self._resolve_element_ref(selector)
        await page.click(resolved_selector, timeout=10000)
        self._record_action("click", {"selector": resolved_selector})
        return {"status": "success", "action": "click", "selector": resolved_selector}

    async def double_click(self, selector: str) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        resolved_selector = await self._resolve_element_ref(selector)
        await page.dblclick(resolved_selector, timeout=10000)
        self._record_action("double_click", {"selector": resolved_selector})
        return {"status": "success", "action": "double_click", "selector": resolved_selector}

    async def hover(self, selector: str) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        resolved_selector = await self._resolve_element_ref(selector)
        await page.hover(resolved_selector, timeout=10000)
        self._record_action("hover", {"selector": resolved_selector})
        return {"status": "success", "action": "hover", "selector": resolved_selector}

    async def fill(self, selector: str, value: str) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        resolved_selector = await self._resolve_element_ref(selector)
        await page.fill(resolved_selector, value, timeout=10000)
        self._record_action("fill", {"selector": resolved_selector, "length": len(value)})
        return {"status": "success", "action": "fill", "selector": resolved_selector}

    async def type_text(self, selector: Optional[str], text: str, press_enter: bool = False) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        if selector:
            resolved_selector = await self._resolve_element_ref(selector)
            await page.type(resolved_selector, text, timeout=10000)
        else:
            await page.keyboard.type(text)

        if press_enter:
            await page.keyboard.press("Enter")

        self._record_action("type", {"selector": selector, "press_enter": press_enter})
        return {"status": "success", "action": "type", "press_enter": press_enter}

    async def press_key(self, key: str) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        await page.keyboard.press(key)
        self._record_action("press_key", {"key": key})
        return {"status": "success", "action": "press_key", "key": key}

    async def select_option(self, selector: str, value: str) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        resolved_selector = await self._resolve_element_ref(selector)
        selected = await page.select_option(resolved_selector, value=value, timeout=10000)
        self._record_action("select_option", {"selector": resolved_selector, "value": value})
        return {"status": "success", "action": "select_option", "selected": selected}

    async def scroll(self, direction: str = "down", amount: int = 400) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        delta_y = amount if direction == "down" else (-amount if direction == "up" else 0)
        delta_x = amount if direction == "right" else (-amount if direction == "left" else 0)
        await page.mouse.wheel(delta_x, delta_y)
        self._record_action("scroll", {"direction": direction, "amount": amount})
        return {"status": "success", "action": "scroll", "direction": direction, "amount": amount}

    async def wait_for(self, selector: Optional[str] = None, timeout_ms: int = 5000, state: str = "visible") -> Dict[str, Any]:
        page = await self.ensure_active_page()
        if selector:
            resolved = await self._resolve_element_ref(selector)
            await page.wait_for_selector(resolved, state=state, timeout=timeout_ms)
            return {"status": "success", "waited_for": resolved, "state": state}
        else:
            await asyncio.sleep(timeout_ms / 1000.0)
            return {"status": "success", "slept_ms": timeout_ms}

    async def search(self, query: str, prefer_current_page: bool = True) -> Dict[str, Any]:
        """
        Autonomously executes a search in the browser.
        If prefer_current_page is True and the active page contains a visible search field,
        it types the query and submits it. Otherwise, navigates directly to Google Search.
        Extracts structured search results (titles, links, snippets).
        """
        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty.")

        page = await self.ensure_active_page()
        tab = self.tabs[self.active_tab_id]

        search_executed = False

        # 1. Attempt to find and use a search field on the current active page
        if prefer_current_page and tab.url and not tab.url.startswith("about:"):
            search_input_selectors = [
                'input[name="q"]',
                'textarea[name="q"]',
                'input[type="search"]',
                'input[name="search"]',
                'input[name="query"]',
                'input[placeholder*="search" i]',
                'textarea[placeholder*="search" i]',
                'input[aria-label*="search" i]',
                'input[id*="search" i]',
                'input[type="text"]'
            ]
            for sel in search_input_selectors:
                try:
                    locator = page.locator(sel).first
                    if await locator.count() > 0 and await locator.is_visible():
                        await locator.click(timeout=2000)
                        await locator.fill(query)
                        await locator.press("Enter")
                        search_executed = True
                        try:
                            await page.wait_for_load_state("domcontentloaded", timeout=12000)
                        except Exception:
                            pass
                        await asyncio.sleep(1.2)
                        break
                except Exception:
                    continue

        # 2. If not executed on current page, navigate directly to Google Search
        if not search_executed:
            encoded_q = urllib.parse.quote_plus(query)
            target_url = f"https://www.google.com/search?q={encoded_q}"
            try:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
            except Exception:
                target_url = f"https://duckduckgo.com/?q={encoded_q}"
                await page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.2)

        await tab.update_info()

        # 3. Extract top structured search results
        results = await page.evaluate("""
        () => {
            const items = [];
            const cards = document.querySelectorAll('div.g, li[data-layout], article, .result, .b_algo');
            for (const card of cards) {
                const link = card.querySelector('a[href]');
                const titleEl = card.querySelector('h3, h2, .title, a');
                const snippetEl = card.querySelector('.VwiC3b, .snippet, [data-result="snippet"], p');
                if (link && titleEl) {
                    const href = link.href;
                    const title = (titleEl.innerText || '').trim();
                    const snippet = snippetEl ? (snippetEl.innerText || '').trim() : '';
                    if (title && href && href.startsWith('http') && !href.includes('google.com/search') && !href.includes('duckduckgo.com/?q=')) {
                        items.push({ title, href, snippet });
                    }
                }
                if (items.length >= 6) break;
            }
            if (items.length === 0) {
                const headings = document.querySelectorAll('h3, h2');
                for (const h of headings) {
                    const a = h.closest('a') || h.querySelector('a');
                    if (a && a.href && a.href.startsWith('http') && !a.href.includes('google.com/search')) {
                        items.push({ title: (h.innerText || '').trim(), href: a.href, snippet: '' });
                    }
                    if (items.length >= 5) break;
                }
            }
            return items;
        }
        """)

        self._record_action("search", {"query": query, "url": tab.url, "results_count": len(results)})
        return {
            "status": "success",
            "query": query,
            "url": tab.url,
            "title": tab.title,
            "results": results
        }

    # ================= Extractors & Observations =================

    async def get_observation(self) -> Dict[str, Any]:
        """Gathers full structured observation and formatted summary."""
        page = await self.ensure_active_page()
        summary = await observation_service.get_page_summary(page)
        formatted = observation_service.format_agent_observation(summary)
        summary["formatted_agent_view"] = formatted
        return summary

    async def capture_screenshot(self, quality: int = 75, full_page: bool = False) -> Tuple[str, Dict[str, Any]]:
        page = await self.ensure_active_page()
        return await screenshot_service.capture_viewport(page, quality=quality, full_page=full_page)

    async def extract_text(self, selector: str = "body") -> str:
        page = await self.ensure_active_page()
        resolved = await self._resolve_element_ref(selector)
        text = await page.inner_text(resolved, timeout=5000)
        return browser_security.sanitize_web_observation(text)

    async def extract_links(self) -> List[Dict[str, str]]:
        page = await self.ensure_active_page()
        links = await page.evaluate("""
        () => {
            return Array.from(document.querySelectorAll('a[href]'))
                .slice(0, 100)
                .map(a => ({ text: (a.innerText || '').trim(), href: a.href }))
                .filter(l => l.href && !l.href.startsWith('javascript:'));
        }
        """)
        return links

    async def get_page_metadata(self) -> Dict[str, Any]:
        page = await self.ensure_active_page()
        tab = self.tabs[self.active_tab_id]
        await tab.update_info()
        meta = await page.evaluate("""
        () => {
            const desc = document.querySelector('meta[name="description"]');
            return {
                title: document.title,
                url: window.location.href,
                description: desc ? desc.content : null,
                viewport: { width: window.innerWidth, height: window.innerHeight }
            };
        }
        """)
        return meta

    def get_action_history(self) -> List[Dict[str, Any]]:
        return list(self._action_history)

    def _record_action(self, action: str, details: Dict[str, Any]):
        entry = {
            "action": action,
            "details": details,
            "timestamp": time.time(),
            "tab_id": self.active_tab_id
        }
        self._action_history.append(entry)
        if len(self._action_history) > 200:
            self._action_history.pop(0)

    async def _resolve_element_ref(self, selector: str) -> str:
        """
        If selector is a ref ID (e.g. '@e1'), translates it using the current interactive elements map.
        Otherwise returns the raw CSS/Playwright selector.
        """
        if not selector.startswith("@e"):
            return selector

        obs = await self.get_observation()
        elements = obs.get("interactive_elements", [])
        for el in elements:
            if el.get("ref_id") == selector:
                return el.get("selector", selector)
        return selector
