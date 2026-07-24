"""Phase 0 final verification — test all pages from a real browser."""

import asyncio, os, httpx, json
from playwright.async_api import async_playwright

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "verification_screenshots")
os.makedirs(OUTPUT_DIR, exist_ok=True)

PAGES = [
    "/dashboard", "/alerts", "/cases", "/approvals", "/iocs",
    "/browser", "/chat",
]
ERROR_STRINGS = [
    "Connection Error", "Authentication temporarily unavailable",
    "Failed to load", "WebSocket connection error",
]

async def main():
    # Get fresh token
    async with httpx.AsyncClient() as cl:
        r = await cl.post("http://127.0.0.1:8001/api/v1/auth/login",
            json={"email":"admin@test.com","password":"TestPass123!"})
        token = r.json().get("access_token", "")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})

        # Inject token before any page loads
        await ctx.add_init_script(f"""localStorage.setItem('ghostforge_token', '{token}')""")

        # Create new page
        page = await ctx.new_page()
        base = "http://127.0.0.1:3000"

        results = []
        for path in PAGES:
            name = path.strip("/")
            print(f"\n=== {name} ===")

            # Clear logs per page
            logs = []
            page.on("console", lambda msg: logs.append(msg.text[:150]))
            page.on("pageerror", lambda err: logs.append(f"[CRASH] {err}"))

            try:
                await page.goto(f"{base}{path}", wait_until="domcontentloaded", timeout=15000)
                await asyncio.sleep(4)

                # Screenshot
                spath = os.path.join(OUTPUT_DIR, f"{name}.png")
                await page.screenshot(path=spath)

                # Check DOM for error text
                content = await page.content()
                found_errors = [e for e in ERROR_STRINGS if e in content]
                visible = []
                for e in found_errors:
                    cnt = await page.get_by_text(e, exact=False).count()
                    if cnt > 0:
                        visible.append(e)

                # Check for CORS errors in console
                cors_errors = [l for l in logs if "CORS" in l or "blocked by CORS" in l]

                status = "OK" if not visible else "ERROR"
                print(f"  Errors in DOM: {found_errors}")
                print(f"  Visible: {visible}")
                if cors_errors:
                    print(f"  CORS errors: {len(cors_errors)}")
                else:
                    print(f"  CORS errors: 0")

                results.append({
                    "page": name, "status": status,
                    "dom_errors": found_errors,
                    "visible_errors": visible,
                    "cors_count": len(cors_errors),
                })
            except Exception as ex:
                print(f"  FAILED: {ex}")
                results.append({"page": name, "status": "FAILED", "error": str(ex)})

        await browser.close()

        print(f"\n{'='*50}")
        print("FINAL VERIFICATION")
        print("="*50)
        for r in results:
            print(f"  {r['page']}: {r['status']}" +
                  (f" (CORS: {r['cors_count']})" if 'cors_count' in r else ""))
        all_ok = all(r["status"] == "OK" for r in results)
        print(f"\nAll clean: {all_ok}")

        with open(os.path.join(OUTPUT_DIR, "results_final.json"), "w") as f:
            json.dump(results, f, indent=2)

asyncio.run(main())
