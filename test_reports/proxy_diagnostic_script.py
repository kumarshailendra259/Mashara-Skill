"""Read-only proxy diagnostic: public login pages only, SSL verification ON, no credentials sent."""
import asyncio, json, re, socket, ssl, statistics, struct, sys, time
import httpx

PROXIES = ["http://103.51.223.133:8080", "http://20.235.56.94:8080", "http://185.222.30.155:31623",
           "http://111.92.88.27:3128", "socks5://80.225.224.2:10808", None]
PORTALS = {
    "SIDH Admin": "https://admin.skillindiadigital.gov.in/admin-profile/login",
    "Sankalp": "https://sankalp.skillattendance.ac.in/",
    "JSDMS": "https://jsdm.jharkhand.gov.in/jsdm/cms/en/",
}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
ATTEMPTS, TIMEOUT = 3, 20
DENY = re.compile(r"access denied|request rejected|forbidden|not authori[sz]ed|blocked|captcha challenge|"
                  r"attention required|web application firewall|bad request", re.I)
LOGIN = re.compile(r"type=[\"']?password|login|log in|sign in|user ?name", re.I)


def connect_test(px: str) -> str:
    """Raw tunnel test to admin.skillindiadigital.gov.in:443 through the proxy."""
    scheme, rest = px.split("://")
    host, port = rest.rsplit(":", 1)
    target = "admin.skillindiadigital.gov.in"
    try:
        s = socket.create_connection((host, int(port)), timeout=10)
        s.settimeout(12)
        if scheme == "http":
            s.sendall(f"CONNECT {target}:443 HTTP/1.1\r\nHost: {target}:443\r\n\r\n".encode())
            line = s.recv(200).split(b"\r\n")[0].decode(errors="ignore")
            ok = " 200" in line
        else:
            s.sendall(b"\x05\x01\x00")
            if s.recv(2) != b"\x05\x00":
                return "Failed (SOCKS greeting refused)"
            s.sendall(b"\x05\x01\x00\x03" + bytes([len(target)]) + target.encode() + struct.pack(">H", 443))
            rep = s.recv(10)
            ok, line = rep[:2] == b"\x05\x00", f"SOCKS reply {rep[:2].hex()}"
        if not ok:
            return f"Failed ({line[:40] or 'no reply'})"
        ctx = ssl.create_default_context()
        with ctx.wrap_socket(s, server_hostname=target) as tls:
            cert = tls.getpeercert()
            return f"Passed (TLS ok, cert valid until {cert.get('notAfter')})"
    except ssl.SSLCertVerificationError as e:
        return f"Failed (certificate invalid: {e.verify_message})"
    except socket.timeout:
        return "Timeout"
    except Exception as e:  # noqa: BLE001
        return f"Failed ({type(e).__name__})"


def classify_exc(e: Exception) -> str:
    if isinstance(e, httpx.TimeoutException):
        return "Timeout"
    if isinstance(e, httpx.ConnectError) and "CERTIFICATE" in str(e).upper():
        return "SSL invalid"
    if isinstance(e, httpx.ProxyError):
        return "Proxy refused"
    return f"Failed ({type(e).__name__})"


async def genuine(c, portal, r) -> tuple[bool, str]:
    body = r.text[:200000]
    ct = r.headers.get("content-type", "")
    if r.status_code in (401, 403, 407, 429) or (r.status_code >= 400 and DENY.search(body[:5000])):
        return False, "Access Denied"
    if r.status_code >= 400:
        return False, f"Failed (HTTP {r.status_code})"
    if "html" not in ct:
        return False, f"Failed (not a web page: {ct[:30]})"
    if portal == "SIDH Admin":
        m = re.search(r'<script[^>]+src="(main\.[0-9a-f]+\.js)"', body)
        if not m:
            return False, "Failed (portal app not referenced)"
        js = await c.get(str(r.url.join(m.group(1))))
        jct, cache = js.headers.get("content-type", ""), js.headers.get("x-cache", "")
        if "html" in jct or "Error" in cache:
            return False, f"Access Denied (app files replaced by error page, x-cache={cache or '-'})"
        return True, f"Passed (app file served as {jct[:24]})"
    if DENY.search(body[:3000]) and not LOGIN.search(body):
        return False, "Access Denied (error page)"
    return (True, "Passed (login page)") if LOGIN.search(body) else (True, "Passed (portal page, no login form text)")


async def portal_test(px, portal, url):
    out = {"attempts": [], "times": []}
    kw = {"proxy": px} if px else {}
    for _ in range(ATTEMPTS):
        t = time.time()
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, verify=True,
                                         headers={"User-Agent": UA}, **kw) as c:
                r = await c.get(url)
                ok, why = await genuine(c, portal, r)
                dt = time.time() - t
                out["attempts"].append({"status": r.status_code, "verdict": why, "ok": ok, "secs": round(dt, 1),
                                        "final_url": str(r.url)[:90], "pop": r.headers.get("x-amz-cf-pop")})
                if ok:
                    out["times"].append(dt)
        except Exception as e:  # noqa: BLE001
            out["attempts"].append({"status": None, "verdict": classify_exc(e), "ok": False,
                                    "secs": round(time.time() - t, 1)})
        await asyncio.sleep(1)
    oks = sum(a["ok"] for a in out["attempts"])
    verdicts = [a["verdict"] for a in out["attempts"]]
    if oks:
        out["result"] = "Passed"
    elif any(v.startswith("Access Denied") for v in verdicts):
        out["result"] = "Access Denied"
    elif all(v == "Timeout" for v in verdicts):
        out["result"] = "Timeout"
    else:
        out["result"] = "Failed"
    out["stability"] = f"{oks}/{ATTEMPTS}"
    out["median_secs"] = round(statistics.median(out["times"]), 1) if out["times"] else None
    return out


async def exit_ip(px):
    kw = {"proxy": px} if px else {}
    for _ in range(3):
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, verify=True, **kw) as c:
                j = (await c.get("https://ipinfo.io/json")).json()
                return {"ip": j.get("ip"), "country": j.get("country"), "city": j.get("city"), "org": j.get("org")}
        except Exception as e:  # noqa: BLE001
            last = classify_exc(e)
    return {"error": last}


async def one_proxy(px):
    res = {"proxy": px or "DIRECT (no proxy, this server)"}
    res["exit"] = await exit_ip(px)
    res["connect"] = await asyncio.to_thread(connect_test, px) if px else "N/A"
    res["portals"] = {}
    for name, url in PORTALS.items():
        res["portals"][name] = await portal_test(px, name, url)
    print(json.dumps(res)[:400], flush=True)
    return res


async def main():
    results = await asyncio.gather(*[one_proxy(p) for p in PROXIES])
    json.dump(results, open("/tmp/proxy_diag.json", "w"), indent=1)
    print("DONE", flush=True)

asyncio.run(main())
