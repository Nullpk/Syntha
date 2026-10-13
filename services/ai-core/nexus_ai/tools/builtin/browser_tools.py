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
