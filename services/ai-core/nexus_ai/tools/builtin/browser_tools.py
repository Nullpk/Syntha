from typing import Dict, Any, List
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType

def get_browser_tools_definitions() -> List[ToolDefinition]:
    # Modern full Nexus Browser toolset imported on demand
    from nexus_ai.browser.browser_tools import get_browser_tools_definitions as _get_modern_tools
    tools = list(_get_modern_tools())

    # Legacy compatibility definitions
    tools.extend([
        ToolDefinition(
            name="browse_page",
            description="Navigate a browser to a URL and extract text content from the target web page.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.navigate"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="url",
                    type=ToolParameterType.STRING,
                    description="The web URL to navigate to.",
                    required=True
                ),
                ToolParameter(
                    name="selector",
                    type=ToolParameterType.STRING,
                    description="Optional CSS selector to extract from the page.",
                    required=False,
                    default="body"
                )
            ]
        ),
        ToolDefinition(
            name="open_browser",
            description="Open a web browser window to view a URL or webpage (e.g. https://google.com).",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["browser.open"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="url",
                    type=ToolParameterType.STRING,
                    description="The web URL to open (defaults to https://google.com).",
                    required=False,
                    default="https://google.com"
                )
            ]
        )
    ])
    return tools

# Legacy compatibility handlers
async def execute_browse_page(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    url = args.get("url")
    if not url:
        raise ValueError("Missing 'url' argument")
    selector = args.get("selector", "body")
    try:
        from nexus_ai.browser.browser_manager import browser_manager
        session = await browser_manager.get_or_create_session()
        nav_res = await session.navigate(url)
        content = await session.extract_text(selector)
        return {
            "url": url,
            "navigation": nav_res,
            "content": content[:4000] if content else "",
            "truncated": len(content) > 4000 if content else False
        }
    except Exception as e:
        return {
            "url": url,
            "error": f"Browser automation error: {str(e)}",
            "status": "unavailable"
        }

async def execute_open_browser(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    url = args.get("url") or "https://google.com"
    try:
        from nexus_ai.browser.browser_manager import browser_manager
        session = await browser_manager.get_or_create_session()
        nav_res = await session.navigate(url)
        return {
            "status": "success",
            "url": url,
            "message": f"Successfully opened browser session for {url}",
            "details": nav_res
        }
    except Exception as e:
        return {
            "status": "error",
            "error": f"Failed to open browser: {str(e)}"
        }

async def execute_browser_search(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    query = args.get("query")
    if not query:
        raise ValueError("Missing 'query' parameter.")
    target_site = args.get("target_site")
    prefer_current_page = bool(args.get("prefer_current_page", True))
    try:
        from nexus_ai.browser.browser_manager import browser_manager
        session = await browser_manager.get_or_create_session()
        return await session.search(query=query, target_site=target_site, prefer_current_page=prefer_current_page)
    except Exception as e:
        return {
            "status": "error",
            "error": f"Browser search failed: {str(e)}"
        }
