from nexus_ai.browser.browser_manager import browser_manager, BrowserManager, BrowserControlMode
from nexus_ai.browser.browser_session import BrowserSession, TabInfo
from nexus_ai.browser.playwright_engine import PlaywrightEngine
from nexus_ai.browser.browser_security import browser_security, BrowserSecurityManager
from nexus_ai.browser.screenshot_service import screenshot_service, ScreenshotService
from nexus_ai.browser.observation_service import observation_service, ObservationService
from nexus_ai.browser.browser_artifacts import browser_artifacts, BrowserArtifactsManager

def __getattr__(name):
    if name == "get_browser_tools_definitions":
        from nexus_ai.browser.browser_tools import get_browser_tools_definitions
        return get_browser_tools_definitions
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

__all__ = [
    "browser_manager",
    "BrowserManager",
    "BrowserControlMode",
    "BrowserSession",
    "TabInfo",
    "PlaywrightEngine",
    "browser_security",
    "BrowserSecurityManager",
    "screenshot_service",
    "ScreenshotService",
    "observation_service",
    "ObservationService",
    "browser_artifacts",
    "BrowserArtifactsManager",
    "get_browser_tools_definitions"
]
