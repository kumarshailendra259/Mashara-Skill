# Proxy diagnostic — 28 Nov 2026 (read-only)

Public login pages only. No user names, passwords, OTPs or candidate data sent. SSL verification ON everywhere.
JSDMS sends an incomplete certificate chain; its official GlobalSign intermediate (from the AIA URL inside the
certificate, same as browsers do) was added to the trust store — verification still ON.
Each portal: 3 HTTP attempts + 1 real browser render. Raw data: proxy_diagnostic_2026-11-28.json,
proxy_diagnostic_browser_2026-11-28.json, screenshots in proxy_shots/.

| Proxy | Exit IP / location | HTTPS CONNECT + TLS | SIDH Admin | Sankalp | JSDMS |
|---|---|---|---|---|---|
| http://103.51.223.133:8080 | IN, Kurseong WB (Galaxynet ISP, home Xiaomi router) | Failed (nginx 400) | Failed 0/3 | Failed 0/3 | Failed 0/3 |
| http://20.235.56.94:8080 | IN, Chennai (Microsoft Azure) | Passed, cert valid | Access Denied (CDN MAA52 error page) | Passed 3/3, ~1.5s | Passed 3/3, ~2.5s (browser 30s) |
| http://185.222.30.155:31623 | NL, Eygelshoven (VDSka hosting) — NOT Indian | Passed, cert valid | Passed 1/3 (CDN AMS58 genuine, 7–32s) | Failed (tunnel refused) | Timeout |
| http://111.92.88.27:3128 | IN, Perumpavoor KL (Cable ISP) | Timeout (raw), slow | Access Denied (CDN MAA52 error page) | Passed 3/3, 14–31s | Partial (HTTP 3/3 12–16s, browser timeout) |
| socks5://80.225.224.2:10808 | IN, Mumbai (Oracle Cloud) | Failed (resets most connections) | Access Denied (CDN BOM78 error page) | Failed | Failed |
| Direct (this server) | US, Council Bluffs (Google Cloud) | n/a | Access Denied (CDN ORD56 error page) | Timeout | Timeout |

No proxy reached all three portals.

Findings:
- SIDH Admin: SIDH's CloudFront serves its own error page (x-cache "Error from cloudfront") instead of the app
  files at Chicago ORD56, Chennai MAA52, Mumbai BOM78 — for cloud AND Indian ISP IPs. Amsterdam AMS58 fetched the
  real file from origin (application/javascript, 2.3 MB, same build 26 Nov 15:39). So it is a SIDH CDN fault at
  some locations, not geo/datacenter blocking. Where it works, /admin-profile/login itself says "This page is
  permanently moved" and links to https://www.skillindiadigital.gov.in/home.
- Sankalp and JSDMS: block non-Indian IPs; Indian datacenter IPs work.
- JSDMS certificate: genuine *.jharkhand.gov.in, GlobalSign RSA OV SSL CA 2018, valid to 7 Feb 2027, same via
  every proxy (no interception); server omits the intermediate certificate.
