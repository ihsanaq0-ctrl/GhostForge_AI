"""Debug chat page — capture WS connection console output."""

import asyncio, httpx
from playwright.async_api import async_playwright

async def main():
    async with httpx.AsyncClient() as cl:
        r = await cl.post("http://127.0.0.1:8001/api/v1/auth/login",
            json={"email":"admin@test.com","password":"TestPass123!"})
        token = r.json().get("access_token","")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        await ctx.add_init_script(f"""localStorage.setItem('ghostforge_token', '{token}')""")
        page = await ctx.new_page()

        logs = []
        page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text[:200]}"))
        page.on("pageerror", lambda err: logs.append(f"[CRASH] {err}"))

        await page.goto("http://127.0.0.1:3000/chat", wait_until="domcontentloaded", timeout=15000)
        await asyncio.sleep(6)

        print("Chat console (filtered):")
        for l in logs:
            lower = l.lower()
            if any(k in lower for k in ["ws", "websocket", "auth", "error", "token", "connect", "fallback"]):
                print(f"  {l}")

        has_wse = await page.get_by_text("WebSocket connection error").count()
        print(f"\nWS error visible: {has_wse > 0}")
        print(f"Total console lines: {len(logs)}")

        await browser.close()

asyncio.run(main())
