from typing import Dict, Any, List
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType

def get_browser_tools_definitions() -> List[ToolDefinition]:
    return [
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
            description="Open a web browser window to view a URL or webpage (e.g. https://google.com). Do NOT use this tool for local desktop applications like Blender, Rhino, or code editors; use open_app instead.",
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
    ]

async def execute_browse_page(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    url = args.get("url")
    if not url:
        raise ValueError("Missing 'url' argument")
    selector = args.get("selector", "body")

    try:
        from nexus_ai.automation.browser import BrowserAutomation
        browser = BrowserAutomation()
        nav_res = await browser.navigate(url)
        content = await browser.extract_content(selector)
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
    import webbrowser
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        opened = await loop.run_in_executor(None, webbrowser.open, url)
        return {
            "status": "success",
            "url": url,
            "message": f"Successfully launched browser window for {url}"
        }
    except Exception as e:
        return {
            "status": "error",
            "error": f"Failed to open browser: {str(e)}"
        }
