from playwright.async_api import async_playwright

class BrowserAutomation:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    async def _ensure_initialized(self):
        if not self.playwright:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=False)
            self.context = await self.browser.new_context()
            self.page = await self.context.new_page()

    async def navigate(self, url: str):
        await self._ensure_initialized()
        if not url.startswith("http"):
            url = "https://" + url
        await self.page.goto(url)
        return {"status": "success", "message": f"Navigated to {url}"}

    async def extract_content(self, selector: str = "body") -> str:
        await self._ensure_initialized()
        try:
            content = await self.page.inner_text(selector)
            return content
        except Exception as e:
            return f"Error extracting content: {str(e)}"
        
    async def click(self, selector: str):
        await self._ensure_initialized()
        try:
            await self.page.click(selector)
            return {"status": "success", "message": f"Clicked {selector}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
