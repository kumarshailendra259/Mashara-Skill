"""Read-only check of the configured India connection against the 3 portals. Nothing is typed; SSL verification ON."""
import asyncio, json, os, re, ssl, sys, time
sys.path.insert(0, "/app/backend")
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/pw-browsers")
import httpx
from playwright.async_api import async_playwright
from portal_sync.common import USER_AGENT, VIEWPORT, browser_proxy, proxy_url

PORTALS = {
    "SIDH Admin": "https://admin.skillindiadigital.gov.in/admin-profile/login",
    "SIDH Home": "https://www.skillindiadigital.gov.in/home",
    "Sankalp": "https://sankalp.skillattendance.ac.in/",
    "JSDMS": "https://jsdm.jharkhand.gov.in/jsdm/cms/en/",
}
OUT = "/app/test_reports/iproyal_check"


def tls_ctx():
    ctx = ssl.create_default_context()
    pem = f"{OUT}/gsrsaovsslca2018.pem"  # official GlobalSign intermediate JSDMS forgets to send
    if os.path.exists(pem):
        ctx.load_verify_locations(pem)
    return ctx


async def http_check(name, url):
    rows = []
    for _ in range(3):
        t = time.time()
        try:
            async with httpx.AsyncClient(proxy=proxy_url(), timeout=30, verify=tls_ctx(), follow_redirects=True,
                                         headers={"User-Agent": USER_AGENT}) as c:
                r = await c.get(url)
                row = {"status": r.status_code, "secs": round(time.time() - t, 1), "pop": r.headers.get("x-amz-cf-pop")}
                if name == "SIDH Admin":
                    m = re.search(r'src="(main\.[0-9a-f]+\.js)"', r.text)
                    js = await c.get(str(r.url.join(m.group(1)))) if m else None
                    row["app_file"] = (js.headers.get("content-type"), js.headers.get("x-cache"),
                                       js.headers.get("x-amz-cf-pop")) if js else None
                rows.append(row)
        except Exception as e:  # noqa: BLE001
            rows.append({"error": type(e).__name__, "secs": round(time.time() - t, 1)})
        await asyncio.sleep(1)
    return rows


async def render(pw, name, url):
    b = await pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                                 proxy=browser_proxy())
    try:
        page = await (await b.new_context(user_agent=USER_AGENT, viewport=VIEWPORT, locale="en-IN",
                                          timezone_id="Asia/Kolkata")).new_page()
        bad = []
        page.on("response", lambda r: bad.append(r.url) if r.request.resource_type == "script"
                and "text/html" in (r.headers.get("content-type") or "") else None)
        t = time.time()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:  # noqa: BLE001
            return {"verdict": "Timeout" if "Timeout" in str(e) else f"Failed ({str(e).splitlines()[0][:80]})"}
        try:
            await page.wait_for_load_state("networkidle", timeout=25000)
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(3)
        info = await page.evaluate("""() => ({pw: document.querySelectorAll('input[type=password]').length,
            text: (document.body ? document.body.innerText : '').trim().slice(0, 200), title: document.title,
            links: [...document.querySelectorAll('a')].map(a => a.innerText.trim()).filter(Boolean).slice(0, 15)})""")
        await page.screenshot(path=f"{OUT}/{name.replace(' ', '_')}.png")
        ok = bool(info["text"]) and not bad
        return {"verdict": "Passed" if ok else ("Access Denied (app files replaced by error page)" if bad else "Failed (empty)"),
                "secs": round(time.time() - t, 1), "password_fields": info["pw"], "title": info["title"][:70],
                "text": info["text"][:160], "links": info["links"], "bad_scripts": len(bad)}
    finally:
        await b.close()


async def main():
    os.makedirs(OUT, exist_ok=True)
    res = {}
    async with httpx.AsyncClient(proxy=proxy_url(), timeout=30) as c:
        j = (await c.get("https://ipinfo.io/json")).json()
        res["exit"] = {k: j.get(k) for k in ("country", "city", "region", "org")}
    async with async_playwright() as pw:
        for name, url in PORTALS.items():
            res[name] = {"http": await http_check(name, url), "browser": await render(pw, name, url)}
            print(name, json.dumps(res[name])[:700], flush=True)
    json.dump(res, open(f"{OUT}/result.json", "w"), indent=1)
    print("DONE", flush=True)

asyncio.run(main())
