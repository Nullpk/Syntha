import os
import json
import logging
from typing import Dict, Any, List, Optional
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType
from nexus_ai.browser.browser_manager import browser_manager, BrowserControlMode
from nexus_ai.browser.browser_security import browser_security, BrowserSecurityError

logger = logging.getLogger("nexus.browser.tools")

def get_browser_tools_definitions() -> List[ToolDefinition]:
    return [
        ToolDefinition(
            name="browser_launch",
            description="Launch or initialize the managed Nexus autonomous browser engine.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.launch"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="url",
                    type=ToolParameterType.STRING,
                    description="Optional starting URL to navigate to upon launch.",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="browser_close",
            description="Close the managed browser engine and clean up all active tabs and sessions.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.close"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_navigate",
            description="Navigate the active browser tab to a specified web URL.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="url",
                    type=ToolParameterType.STRING,
                    description="The web URL to navigate to (e.g. https://github.com or http://localhost:3000).",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_search",
            description="Autonomously search the web or the current page for a query. Types the query into the search field, submits the search, and returns top ranked results with clickable links.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="query",
                    type=ToolParameterType.STRING,
                    description="The search query text (e.g. 'nullpk', 'cinema 4d tutorials', 'blender 3d models').",
                    required=True
                ),
                ToolParameter(
                    name="prefer_current_page",
                    type=ToolParameterType.BOOLEAN,
                    description="Whether to use the search box on the current page if available (defaults to True).",
                    required=False,
                    default=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_back",
            description="Navigate back to the previous page in history.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_forward",
            description="Navigate forward to the next page in history.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_reload",
            description="Reload the currently active web page.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_tabs",
            description="Get the list of all currently open browser tabs and identify the active tab.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_new_tab",
            description="Open a new browser tab, optionally navigating to an initial URL.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="url",
                    type=ToolParameterType.STRING,
                    description="Optional URL to load in the new tab.",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="browser_switch_tab",
            description="Switch the active view to a specified tab ID.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="tab_id",
                    type=ToolParameterType.STRING,
                    description="The unique tab_id to switch to.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_close_tab",
            description="Close a specified browser tab by its tab_id.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="tab_id",
                    type=ToolParameterType.STRING,
                    description="The unique tab_id to close.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_snapshot",
            description="Capture a comprehensive structured observation of the page: Title, URL, interactive elements with refs (@e1, @e2), text content summary, and accessibility overview.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_accessibility_tree",
            description="Extract the accessibility tree snapshot of the active page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_dom",
            description="Retrieve the HTML source or filtered DOM content of the active page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="Optional CSS selector to narrow down the DOM extraction (defaults to 'body').",
                    required=False,
                    default="body"
                )
            ]
        ),
        ToolDefinition(
            name="browser_screenshot",
            description="Capture a visual screenshot of the current page viewport or full page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="full_page",
                    type=ToolParameterType.BOOLEAN,
                    description="Whether to capture the full scrollable page or just visible viewport.",
                    required=False,
                    default=False
                )
            ]
        ),
        ToolDefinition(
            name="browser_click",
            description="Click an interactive element on the page using either a CSS/text selector, an element ref (@e1), or exact viewport coordinates (x, y).",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="The selector or element ref (@e1) to click.",
                    required=False,
                    default=None
                ),
                ToolParameter(
                    name="x",
                    type=ToolParameterType.INTEGER,
                    description="Optional X viewport coordinate for visual grounding click.",
                    required=False,
                    default=None
                ),
                ToolParameter(
                    name="y",
                    type=ToolParameterType.INTEGER,
                    description="Optional Y viewport coordinate for visual grounding click.",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="browser_double_click",
            description="Double-click an element specified by selector or ref ID.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="The selector or ref ID (@e1) to double click.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_hover",
            description="Hover the cursor over an element to trigger dropdowns or tooltips.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="The selector or ref ID (@e1) to hover over.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_fill",
            description="Fill an input field or textarea with text (clearing existing content first).",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="The input field selector or ref ID (@e1).",
                    required=True
                ),
                ToolParameter(
                    name="value",
                    type=ToolParameterType.STRING,
                    description="The text value to enter into the field.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_type",
            description="Type characters sequentially into an element or focused field, optionally pressing Enter afterward.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="text",
                    type=ToolParameterType.STRING,
                    description="The text to type.",
                    required=True
                ),
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="Optional selector or ref ID to focus before typing.",
                    required=False,
                    default=None
                ),
                ToolParameter(
                    name="press_enter",
                    type=ToolParameterType.BOOLEAN,
                    description="Whether to press Enter after typing.",
                    required=False,
                    default=False
                )
            ]
        ),
        ToolDefinition(
            name="browser_press_key",
            description="Press a specific keyboard key (e.g. 'Enter', 'Tab', 'Escape', 'ArrowDown').",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="key",
                    type=ToolParameterType.STRING,
                    description="Key name to press (e.g. Enter, Escape, ArrowDown, Backspace).",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_select_option",
            description="Select an option in a dropdown <select> element by value or label.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="The <select> element selector or ref ID (@e1).",
                    required=True
                ),
                ToolParameter(
                    name="value",
                    type=ToolParameterType.STRING,
                    description="The value or text of the option to select.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="browser_scroll",
            description="Scroll the page up, down, left, or right by a specified pixel amount.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.interact"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="direction",
                    type=ToolParameterType.STRING,
                    description="Scroll direction: 'up', 'down', 'left', or 'right'.",
                    required=False,
                    default="down"
                ),
                ToolParameter(
                    name="amount",
                    type=ToolParameterType.INTEGER,
                    description="Pixel amount to scroll (default: 400).",
                    required=False,
                    default=400
                )
            ]
        ),
        ToolDefinition(
            name="browser_wait_for",
            description="Wait for a specific element to appear, become visible, or wait for a duration in milliseconds.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="Optional selector to wait for.",
                    required=False,
                    default=None
                ),
                ToolParameter(
                    name="timeout_ms",
                    type=ToolParameterType.INTEGER,
                    description="Maximum time to wait in milliseconds (default: 5000).",
                    required=False,
                    default=5000
                )
            ]
        ),
        ToolDefinition(
            name="browser_extract_text",
            description="Extract text content from a specific element or the entire page body.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="CSS selector to extract text from (default: 'body').",
                    required=False,
                    default="body"
                )
            ]
        ),
        ToolDefinition(
            name="browser_extract_links",
            description="Extract all visible hyperlinks (anchor tags) with their text labels and destination URLs.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_page_metadata",
            description="Retrieve title, URL, meta description, and viewport dimensions of the active page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_downloads",
            description="List all downloaded files saved during the current browser session.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_console_errors",
            description="Retrieve JavaScript console errors and warnings recorded on the page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        ),
        ToolDefinition(
            name="browser_get_network_failures",
            description="Retrieve failed HTTP requests and resource load errors encountered on the page.",
            permission_tier="READ_ONLY",
            required_permissions=["browser.read"],
            idempotent=True,
            parameters=[]
        )
    ]

# ================= Tool Handlers =================

async def execute_browser_launch(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    url = args.get("url")
    if url:
        return await session.navigate(url)
    return {"status": "success", "message": "Browser engine initialized.", "tabs": await session.get_all_tabs()}

async def execute_browser_close(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    await browser_manager.close_session()
    return {"status": "success", "message": "Browser session closed."}

async def execute_browser_navigate(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    url = args.get("url")
    if not url:
        raise ValueError("Missing required 'url' parameter.")

    # Risk gate assessment
    req_appr, tier, reason = browser_security.assess_action_risk("navigate", target=url)
    if req_appr and browser_manager.mode != BrowserControlMode.USER_CONTROL:
        appr_id = browser_manager.request_approval("navigate", {"url": url}, reason)
        return {
            "status": "approval_required",
            "approval_id": appr_id,
            "reason": reason,
            "message": f"Action paused: {reason}. User approval required before navigation."
        }

    session = await browser_manager.get_or_create_session()
    return await session.navigate(url)

async def execute_browser_search(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    query = args.get("query")
    if not query:
        raise ValueError("Missing required 'query' parameter.")
    target_site = args.get("target_site")
    prefer_current_page = bool(args.get("prefer_current_page", True))
    session = await browser_manager.get_or_create_session()
    return await session.search(query=query, target_site=target_site, prefer_current_page=prefer_current_page)

async def execute_browser_back(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    return await session.go_back()

async def execute_browser_forward(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    return await session.go_forward()

async def execute_browser_reload(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    return await session.reload()

async def execute_browser_get_tabs(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    tabs = await session.get_all_tabs()
    return {"status": "success", "tabs": tabs, "active_tab_id": session.active_tab_id}

async def execute_browser_new_tab(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    url = args.get("url")
    if url:
        is_valid, err = browser_security.validate_url(url)
        if not is_valid:
            return {"status": "blocked", "error": err, "message": err}
        req_appr, tier, reason = browser_security.assess_action_risk("navigate", target=url)
        if req_appr and browser_manager.mode != BrowserControlMode.USER_CONTROL:
            appr_id = browser_manager.request_approval("new_tab", {"url": url}, reason)
            return {
                "status": "approval_required",
                "approval_id": appr_id,
                "reason": reason,
                "message": f"Action paused: {reason}. User approval required before opening tab."
            }
    session = await browser_manager.get_or_create_session()
    return await session.new_tab(url)

async def execute_browser_switch_tab(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    tab_id = args.get("tab_id")
    if not tab_id:
        raise ValueError("Missing 'tab_id' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.switch_tab(tab_id)

async def execute_browser_close_tab(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    tab_id = args.get("tab_id")
    if not tab_id:
        raise ValueError("Missing 'tab_id' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.close_tab(tab_id)

async def execute_browser_snapshot(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    obs = await session.get_observation()
    return {
        "status": "success",
        "title": obs.get("title"),
        "url": obs.get("url"),
        "interactive_elements_count": obs.get("interactive_elements_count"),
        "interactive_elements": obs.get("interactive_elements"),
        "text_summary": obs.get("text_summary"),
        "formatted_agent_view": obs.get("formatted_agent_view")
    }

async def execute_browser_get_accessibility_tree(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    obs = await session.get_observation()
    return {"status": "success", "accessibility_tree": obs.get("accessibility_tree")}

async def execute_browser_get_dom(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector", "body")
    session = await browser_manager.get_or_create_session()
    text = await session.extract_text(selector)
    return {"status": "success", "selector": selector, "content": text}

async def execute_browser_screenshot(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    full_page = args.get("full_page", False)
    session = await browser_manager.get_or_create_session()
    b64_img, meta = await session.capture_screenshot(quality=75, full_page=full_page)
    return {
        "status": "success",
        "image_base64": b64_img,
        "metadata": meta
    }

async def execute_browser_click(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    x = args.get("x")
    y = args.get("y")

    # Assess risk for clicks (e.g. delete button, buy button)
    req_appr, tier, reason = browser_security.assess_action_risk("click", details={"selector": selector})
    if req_appr and browser_manager.mode != BrowserControlMode.USER_CONTROL:
        appr_id = browser_manager.request_approval("click", {"selector": selector, "x": x, "y": y}, reason)
        return {
            "status": "approval_required",
            "approval_id": appr_id,
            "reason": reason,
            "message": f"Action paused: {reason}. User approval required before clicking."
        }

    session = await browser_manager.get_or_create_session()
    return await session.click(selector=selector, x=x, y=y)

async def execute_browser_double_click(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    if not selector:
        raise ValueError("Missing 'selector' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.double_click(selector)

async def execute_browser_hover(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    if not selector:
        raise ValueError("Missing 'selector' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.hover(selector)

async def execute_browser_fill(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    value = args.get("value")
    if not selector or value is None:
        raise ValueError("Missing 'selector' or 'value' parameter.")

    req_appr, tier, reason = browser_security.assess_action_risk("fill", details={"selector": selector, "value": value})
    if req_appr and browser_manager.mode != BrowserControlMode.USER_CONTROL:
        appr_id = browser_manager.request_approval("fill", {"selector": selector}, reason)
        return {
            "status": "approval_required",
            "approval_id": appr_id,
            "reason": reason,
            "message": f"Action paused: {reason}. User approval required before filling sensitive field."
        }

    session = await browser_manager.get_or_create_session()
    return await session.fill(selector, value)

async def execute_browser_type(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    text = args.get("text")
    if text is None:
        raise ValueError("Missing 'text' parameter.")
    selector = args.get("selector")
    press_enter = args.get("press_enter", False)

    req_appr, tier, reason = browser_security.assess_action_risk("type", details={"selector": selector or "", "value": text})
    if req_appr and browser_manager.mode != BrowserControlMode.USER_CONTROL:
        appr_id = browser_manager.request_approval("type", {"selector": selector}, reason)
        return {
            "status": "approval_required",
            "approval_id": appr_id,
            "reason": reason,
            "message": f"Action paused: {reason}. User approval required before typing into sensitive field."
        }

    session = await browser_manager.get_or_create_session()
    return await session.type_text(selector=selector, text=text, press_enter=press_enter)

async def execute_browser_press_key(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    key = args.get("key")
    if not key:
        raise ValueError("Missing 'key' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.press_key(key)

async def execute_browser_select_option(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    value = args.get("value")
    if not selector or not value:
        raise ValueError("Missing 'selector' or 'value' parameter.")
    session = await browser_manager.get_or_create_session()
    return await session.select_option(selector, value)

async def execute_browser_scroll(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    direction = args.get("direction", "down")
    amount = args.get("amount", 400)
    session = await browser_manager.get_or_create_session()
    return await session.scroll(direction=direction, amount=amount)

async def execute_browser_wait_for(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector")
    timeout_ms = args.get("timeout_ms", 5000)
    session = await browser_manager.get_or_create_session()
    return await session.wait_for(selector=selector, timeout_ms=timeout_ms)

async def execute_browser_extract_text(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    selector = args.get("selector", "body")
    session = await browser_manager.get_or_create_session()
    text = await session.extract_text(selector)
    return {"status": "success", "selector": selector, "text": text}

async def execute_browser_extract_links(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    links = await session.extract_links()
    return {"status": "success", "links_count": len(links), "links": links}

async def execute_browser_get_page_metadata(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    meta = await session.get_page_metadata()
    return {"status": "success", "metadata": meta}

async def execute_browser_get_downloads(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    return {"status": "success", "downloads": session.downloads}

async def execute_browser_get_console_errors(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    errs = session.engine.get_console_errors()
    return {"status": "success", "errors_count": len(errs), "errors": errs}

async def execute_browser_get_network_failures(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    session = await browser_manager.get_or_create_session()
    fails = session.engine.get_network_failures()
    return {"status": "success", "failures_count": len(fails), "failures": fails}
