import os
import time
import asyncio
import logging
from enum import Enum
from typing import Dict, Any, List, Optional, Callable

from nexus_ai.browser.playwright_engine import PlaywrightEngine
from nexus_ai.browser.browser_session import BrowserSession
from nexus_ai.browser.browser_security import browser_security
from nexus_ai.browser.screenshot_service import screenshot_service

logger = logging.getLogger("nexus.browser.manager")

class BrowserControlMode(str, Enum):
    AGENT_CONTROL = "AGENT_CONTROL"
    USER_CONTROL = "USER_CONTROL"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"

class BrowserManager:
    """
    Central coordinator for Nexus Browser.
    Manages active session lifecycle, control modes (Agent vs Human Takeover),
    event streaming, and diagnostics.
    """
    def __init__(self):
        self.engine: Optional[PlaywrightEngine] = None
        self.session: Optional[BrowserSession] = None
        self.mode: BrowserControlMode = BrowserControlMode.AGENT_CONTROL
        self.pending_approval: Optional[Dict[str, Any]] = None
        self._event_subscribers: List[Callable[[Dict[str, Any]], Any]] = []
        self._active_task_id: Optional[str] = None
        self._active_objective: Optional[str] = None

    async def get_or_create_session(self, session_id: str = "default") -> BrowserSession:
        """Retrieves active session or initializes a new managed session."""
        if self.session is None or not self.session.tabs or not self.engine or not self.engine.context:
            if self.engine is None:
                self.engine = PlaywrightEngine(headless=True)
            new_session = BrowserSession(session_id, self.engine)
            try:
                await new_session.initialize()
                self.session = new_session
            except Exception as e:
                self.session = None
                raise e
            logger.info(f"Initialized active browser session '{session_id}'.")
            self._emit_event("session_started", {"session_id": session_id})
        else:
            await self.session.ensure_active_page()
        return self.session

    def get_status(self) -> Dict[str, Any]:
        """Returns verified real-time status of the browser engine and active page."""
        is_running = (self.session is not None and self.engine is not None and self.engine.context is not None)
        active_tab = None
        tabs_count = 0
        if is_running and self.session:
            tabs_count = len(self.session.tabs)
            if self.session.active_tab_id and self.session.active_tab_id in self.session.tabs:
                tab = self.session.tabs[self.session.active_tab_id]
                active_tab = {
                    "tab_id": tab.tab_id,
                    "title": tab.title or "New Tab",
                    "url": tab.url or "about:blank",
                    "is_loading": tab.is_loading
                }

        console_errs = len(self.engine.console_errors) if self.engine else 0
        net_fails = len(self.engine.network_failures) if self.engine else 0
        downloads_count = len(self.session.downloads) if self.session else 0

        return {
            "running": is_running,
            "mode": self.mode.value,
            "active_tab": active_tab,
            "tabs_count": tabs_count,
            "console_errors_count": console_errs,
            "network_failures_count": net_fails,
            "downloads_count": downloads_count,
            "pending_approval": self.pending_approval,
            "active_task_id": self._active_task_id,
            "active_objective": self._active_objective
        }

    # ================= Control Mode & Handoff =================

    def set_mode(self, mode: BrowserControlMode):
        logger.info(f"Switching browser control mode: {self.mode.value} -> {mode.value}")
        self.mode = mode
        self._emit_event("mode_changed", {"mode": mode.value})

    def request_approval(self, action: str, details: Dict[str, Any], reason: str) -> str:
        approval_id = f"appr_br_{int(time.time() * 1000)}"
        self.pending_approval = {
            "approval_id": approval_id,
            "action": action,
            "details": details,
            "reason": reason,
            "created_at": time.time()
        }
        self.set_mode(BrowserControlMode.APPROVAL_REQUIRED)
        return approval_id

    def resolve_approval(self, approval_id: str, approved: bool) -> bool:
        if not self.pending_approval or self.pending_approval.get("approval_id") != approval_id:
            return False

        action = self.pending_approval.get("action")
        self.pending_approval = None
        self.set_mode(BrowserControlMode.AGENT_CONTROL)
        self._emit_event("approval_resolved", {"approval_id": approval_id, "approved": approved, "action": action})
        return approved

    def set_task_context(self, task_id: Optional[str], objective: Optional[str]):
        self._active_task_id = task_id
        self._active_objective = objective
        self._emit_event("task_context_updated", {"task_id": task_id, "objective": objective})

    # ================= Event Subscriptions =================

    def subscribe(self, callback: Callable[[Dict[str, Any]], Any]):
        self._event_subscribers.append(callback)

    def _emit_event(self, event_type: str, payload: Dict[str, Any]):
        data = {
            "event": event_type,
            "timestamp": time.time(),
            "payload": payload
        }
        for sub in self._event_subscribers:
            try:
                sub(data)
            except Exception as e:
                logger.error(f"Error in browser event subscriber: {e}")

    async def close_session(self):
        """Closes active browser session and shuts down engine."""
        if self.session:
            self.session = None
        if self.engine:
            await self.engine.close()
            self.engine = None
        self.pending_approval = None
        self.mode = BrowserControlMode.AGENT_CONTROL
        self._emit_event("session_closed", {})
        logger.info("Active browser session closed.")

# Global singleton browser manager
browser_manager = BrowserManager()
