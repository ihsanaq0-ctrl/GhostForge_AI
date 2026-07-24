"""Take screenshots of all frontend pages to verify they load without errors."""

import os, sys, json, asyncio
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from playwright.async_api import async_playwright

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "verification_screenshots")
PAGES = [
    ("/", "landing"), ("/dashboard", "dashboard"), ("/alerts", "alerts"),
    ("/cases", "cases"), ("/approvals", "approvals"), ("/iocs", "iocs"),
    ("/chat", "chat"), ("/browser", "browser"),
]

ERROR_STRINGS = [
    "Connection Error", "Authentication temporarily unavailable",
    "Failed to load", "WebSocket connection error", "Not Found",
]

async def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        base = "http://127.0.0.1:3000"

        # Login via the API directly to set the token
        import httpx
        async with httpx.AsyncClient() as cl:
            resp = await cl.post("http://127.0.0.1:8001/api/v1/auth/login",
                json={"email":"admin@test.com","password":"TestPass123!"})
            data = resp.json()
            token = data.get("access_token","")
            print(f"Login: {resp.status_code}, token present: {bool(token)}")

        # Set token in localStorage before navigating for real
        await page.goto(f"{base}/login", wait_until="domcontentloaded", timeout=15000)
        await page.evaluate(f"localStorage.setItem('ghostforge_token', '{token}')")
        stored = await page.evaluate("localStorage.getItem('ghostforge_token')")
        print(f"Token in localStorage: {bool(stored)}")

        results = []
        for path, name in PAGES:
            print(f"\n=== {name} ({path}) ===")
            try:
                await page.goto(f"{base}{path}", wait_until="domcontentloaded", timeout=15000)
                await asyncio.sleep(3)  # Let JS render & fetch data
                spath = os.path.join(OUTPUT_DIR, f"{name}.png")
                await page.screenshot(path=spath)

                content = await page.content()
                found = [e for e in ERROR_STRINGS if e in content]
                status = "OK" if not found else "ERROR"

                # Check if there's visible error text
                visible_errors = []
                for e in found:
                    vis = await page.get_by_text(e, exact=False).count()
                    if vis > 0:
                        visible_errors.append(e)

                print(f"  HTTP loaded: OK, Errors in DOM: {found}")
                print(f"  Visible errors: {visible_errors}")
                results.append({"page": name, "status": status, "dom_errors": found, "visible_errors": visible_errors})
            except Exception as ex:
                print(f"  FAILED: {ex}")
                results.append({"page": name, "status": "FAILED", "error": str(ex)})

        await browser.close()
        with open(os.path.join(OUTPUT_DIR, "results.json"), "w") as f:
            json.dump(results, f, indent=2)
        print(f"\n{'='*40}\nSUMMARY")
        ok = all(r["status"] == "OK" for r in results)
        for r in results:
            print(f"  {r['page']}: {r['status']}")
        print(f"All OK: {ok}")

if __name__ == "__main__":
    asyncio.run(main())
