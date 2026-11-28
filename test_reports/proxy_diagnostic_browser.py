"""Browser-level check of public portal login pages through proxies. SSL verification stays ON; nothing is typed."""
import asyncio, json, os, sys, time
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/pw-browsers")
import httpx
from playwright.async_api import async_playwright

PROXIES = ["http://20.235.56.94:8080", "http://111.92.88.27:3128", "http://185.222.30.155:31623", None]
PORTALS = {
    "SIDH Admin": "https://admin.skillindiadigital.gov.in/admin-profile/login",
    "Sankalp": "https://sankalp.skillattendance.ac.in/",
    "JSDMS": "https://jsdm.jharkhand.gov.in/jsdm/cms/en/",
}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
INTERMEDIATE = "/tmp/gsrsaovsslca2018.pem"


async def exit_ip(px):
    for url in ("https://api.ipify.org?format=json", "https://ifconfig.co/json"):
        try:
            async with httpx.AsyncClient(proxy=px, timeout=20, verify=True) as c:
                j = (await c.get(url)).json()
                return j.get("ip"), j.get("country_iso") or ""
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
    return None, err


async def jsdms_with_intermediate(px):
    import ssl
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(INTERMEDIATE)  # official GlobalSign intermediate (what browsers fetch via AIA)
    res = []
    for _ in range(3):
        t = time.time()
        try:
            async with httpx.AsyncClient(proxy=px, timeout=25, verify=ctx, follow_redirects=True,
                                         headers={"User-Agent": UA}) as c:
                r = await c.get(PORTALS["JSDMS"])
                res.append(f"{r.status_code} {time.time()-t:.1f}s login_text={'login' in r.text.lower()}")
        except Exception as e:  # noqa: BLE001
            res.append(f"{type(e).__name__} {time.time()-t:.1f}s")
    return res


async def render(pw, px, name, url):
    b = await pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                                 proxy={"server": px} if px else None)
    try:
        ctx = await b.new_context(user_agent=UA, viewport={"width": 1280, "height": 800}, locale="en-IN",
                                  timezone_id="Asia/Kolkata")
        page = await ctx.new_page()
        bad_js = 0

        def on_resp(r):
            nonlocal bad_js
            if r.request.resource_type == "script" and "text/html" in (r.headers.get("content-type") or ""):
                bad_js += 1
        page.on("response", on_resp)
        t = time.time()
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:  # noqa: BLE001
            msg = str(e).split("\n")[0][:90]
            return {"verdict": "Timeout" if "Timeout" in msg else f"Failed ({msg})", "secs": round(time.time() - t, 1)}
        try:
            await page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(3)
        info = await page.evaluate("""() => ({
            pw: document.querySelectorAll('input[type=password]').length,
            text: (document.body ? document.body.innerText : '').trim().slice(0, 160),
            title: document.title})""")
        slug = f"{(px or 'direct').split('//')[-1].replace(':', '_').replace('.', '-')}_{name.replace(' ', '')}"
        await page.screenshot(path=f"/app/test_reports/proxy_shots/{slug}.png")
        genuine = bool(info["text"]) and not bad_js
        verdict = ("Passed (login form visible)" if info["pw"] else "Passed (portal page, login button)") if genuine \
            else ("Access Denied (portal app files replaced by error page)" if bad_js else "Failed (empty page)")
        return {"verdict": verdict, "status": resp.status if resp else None, "secs": round(time.time() - t, 1),
                "password_fields": info["pw"], "title": info["title"][:60], "text": info["text"][:120],
                "bad_scripts": bad_js, "shot": slug}
    finally:
        await b.close()


async def main():
    os.makedirs("/app/test_reports/proxy_shots", exist_ok=True)
    out = []
    async with async_playwright() as pw:
        for px in PROXIES:
            row = {"proxy": px or "DIRECT", "exit": await exit_ip(px) if px else await exit_ip(None)}
            row["jsdms_strict_chain"] = await jsdms_with_intermediate(px)
            row["browser"] = {}
            for name, url in PORTALS.items():
                row["browser"][name] = await render(pw, px, name, url)
            print(json.dumps(row)[:600], flush=True)
            out.append(row)
    json.dump(out, open("/app/test_reports/proxy_diagnostic_browser_2026-11-28.json", "w"), indent=1)
    print("DONE", flush=True)

asyncio.run(main())
