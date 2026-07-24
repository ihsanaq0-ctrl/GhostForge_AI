"""Debug dashboard — capture console errors, find why API calls aren't made."""

import asyncio, httpx
from playwright.async_api import async_playwright

async def main():
    async with httpx.AsyncClient() as cl:
        r = await cl.post("http://127.0.0.1:8001/api/v1/auth/login",
            json={"email":"admin@test.com","password":"TestPass123!"})
        token = r.json().get("access_token","")
        print(f"Got token: {len(token)} chars")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        await ctx.add_init_script(f"""localStorage.setItem('ghostforge_token', '{token}')""")
        page = await ctx.new_page()

        logs = []
        page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text[:200]}"))
        page.on("pageerror", lambda err: logs.append(f"[PAGE_CRASH] {err}"))

        await page.goto("http://127.0.0.1:3000/dashboard", wait_until="networkidle", timeout=20000)
        await asyncio.sleep(5)

        print("\n=== Last 30 console outputs ===")
        for l in logs[-30:]:
            print(f"  {l}")

        has_ce = await page.get_by_text("Connection Error").count()
        has_ul = await page.get_by_text("Unable to load").count()
        print(f"\nConnection Error visible: {has_ce > 0}")
        print(f"Unable to load visible:  {has_ul > 0}")

        await browser.close()

asyncio.run(main())
