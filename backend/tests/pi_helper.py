"""Quick end-to-end check of the portal import pipeline (preview environment only)."""
import io
import json
import os
import sys
import time

import openpyxl
import requests

API = os.environ.get("API") or open("/app/frontend/.env").read().split(
    "REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip()
S = requests.Session()


def login(email="admin@finance.app", pw="Admin@123"):
    r = S.post(f"{API}/api/auth/login", json={"email": email, "password": pw})
    r.raise_for_status()
    S.headers["X-CSRF-Token"] = S.cookies.get("csrf_token") or ""
    return r.json()


def sheet(name, headers, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = name
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def upload(files, portal=""):
    data = {"portal": portal}
    fl = [("files", (n, b, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
          for n, b in files]
    r = S.post(f"{API}/api/portal-import/jobs", data=data, files=fl)
    if r.status_code >= 400:
        print("UPLOAD FAILED", r.status_code, r.text[:600])
        return None
    return r.json()


def wait(jid, want=("preview", "failed", "committed", "partial", "needs_mapping"), secs=90):
    for _ in range(secs * 2):
        j = S.get(f"{API}/api/portal-import/jobs/{jid}").json()
        if j["status"] in want:
            return j
        time.sleep(0.5)
    return j


def show(job):
    print(f"  job {job['id'][:8]} status={job['status']} counters="
          f"{ {k: v for k, v in job['counters'].items() if v} }")
    for f in job["files"]:
        d = f["detection"]
        print(f"   · {f['filename']} [{f['sheet']}] -> {f['portal'].upper()} {f['report_label']} "
              f"({d['confidence']}, {d['reason']}) state={f['state']} rows={f['n_rows']}")
        if f["missing_required"]:
            print(f"     missing: {f['missing_required']}")
        auto = [m for m in f["mapping"] if m["status"] in ("auto", "saved", "manual")]
        sugg = [m for m in f["mapping"] if m["status"] == "suggested"]
        print(f"     mapped {len(auto)}/{len(f['mapping'])}  suggested={[(m['label'], m['source'], m['confidence']) for m in sugg]}")
    if job.get("errors"):
        print("   errors:", job["errors"])


def rows(jid, **kw):
    return S.get(f"{API}/api/portal-import/jobs/{jid}/rows", params=kw).json()


if __name__ == "__main__":
    me = login()
    print("logged in as", me["role"], me["company_id"])
    print(json.dumps(sys.argv[1:]))
