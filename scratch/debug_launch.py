import asyncio
import os
import sys

ai_core_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core"))
if ai_core_dir not in sys.path:
    sys.path.insert(0, ai_core_dir)

from nexus_ai.browser.browser_manager import browser_manager

async def test():
    try:
        print("1. Calling get_or_create_session()...")
        session = await browser_manager.get_or_create_session()
        print("2. Session created:", session)
        print("Tabs count:", len(session.tabs))
        print("Active tab ID:", session.active_tab_id)
        print("3. Calling navigate('https://example.com')...")
        res = await session.navigate("https://example.com")
        print("4. Navigate result:", res)
        await browser_manager.close_session()
        print("5. Done successfully!")
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test())
