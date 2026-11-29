"""Reading a portal detail screen: label/value fields that are not laid out as a table."""
import re

from . import ingest

# Runs in the portal page. Returns the visible text pieces in reading order, with position and a group number
# for two pieces that sit alone inside the same box (the usual "label + value" block).
FIELDS_JS = r"""() => {
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION', 'BUTTON', 'SVG', 'NAV', 'FOOTER', 'IFRAME']);
  const ROLES = new Set(['navigation', 'menu', 'menubar', 'tablist', 'grid', 'table', 'treegrid']);
  const seen = new Map();
  const isData = t => {
    if (!seen.has(t)) {
      const first = t.rows && t.rows[0];
      seen.set(t, !!(t.tHead && t.tHead.rows.length) ||
        !!(first && first.cells.length >= 3 && Array.from(first.cells).every(c => c.tagName === 'TH')));
    }
    return seen.get(t);
  };
  const skip = el => {
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      const tag = a.tagName.toUpperCase();
      if (SKIP.has(tag) || a.getAttribute('aria-hidden') === 'true' || ROLES.has(a.getAttribute('role'))) return true;
      if (tag === 'TABLE' && isData(a)) return true;
    }
    return false;
  };
  const toks = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  let n;
  while ((n = w.nextNode()) && toks.length < 2500) {
    let t = '', el = null, kind = 't', node = null;
    if (n.nodeType === 3) {
      el = n.parentElement; node = n; t = n.nodeValue;
      if (!el || el.closest('textarea,select')) continue;
    } else {
      const tag = n.tagName.toUpperCase();
      if (tag === 'INPUT') {
        const ty = (n.type || 'text').toLowerCase();
        if (['password', 'hidden', 'checkbox', 'radio', 'file', 'submit', 'button', 'search', 'image'].includes(ty)) continue;
        t = n.value;
      } else if (tag === 'TEXTAREA') t = n.value;
      else if (tag === 'SELECT') t = n.selectedOptions && n.selectedOptions[0] ? n.selectedOptions[0].text : '';
      else continue;
      el = n; kind = 'v';
    }
    t = (t || '').replace(/\s+/g, ' ').trim();
    if (!t || t.length > 300 || !vis(el) || skip(el)) continue;
    toks.push({t, el, kind, node});
  }
  const start = k => (k.kind === 'v' ? k.el.parentElement : k.el);
  const count = new Map();
  toks.forEach(k => { for (let a = start(k); a && a !== document.documentElement; a = a.parentElement) count.set(a, (count.get(a) || 0) + 1); });
  const groups = new Map();
  toks.forEach(k => {
    let a = start(k);
    while (a && a !== document.body && count.get(a) === 1) a = a.parentElement;
    k.g = -1;
    if (a && a !== document.body && count.get(a) === 2) {
      if (!groups.has(a)) groups.set(a, groups.size);
      k.g = groups.get(a);
    }
  });
  const out = toks.map(k => {
    let r;
    if (k.node) { const rg = document.createRange(); rg.selectNodeContents(k.node); r = rg.getBoundingClientRect(); }
    else r = k.el.getBoundingClientRect();
    return {t: k.t, k: k.kind, g: k.g, x: Math.round(r.left + window.scrollX), y: Math.round(r.top + window.scrollY),
            w: Math.round(r.width), h: Math.round(r.height)};
  });
  const main = document.querySelector('main, [role=main], mat-sidenav-content, .main-content, .content-wrapper') || document.body;
  const text = (main.innerText || '').replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim().slice(0, 20000);
  return {tokens: out, text};
}"""

MAX_PAIRS = 80
_SAFE_SINGLE = {"district", "state", "scheme", "course", "qualification", "status", "trade", "sector", "gender",
                "mobile", "email", "dob"}
KNOWN = {s for fields in ingest.TYPE_FIELDS.values() for syns in fields.values() for s in syns
         if " " in s or s in _SAFE_SINGLE}
_COLON = re.compile(r"^([^:]{2,60}?)\s*:\s*(\S.*)$")
_BATCH_ID_TAIL = re.compile(r"batch\s*id$", re.I)
_URL_BATCH_ID = re.compile(r"batch[_-]?id[=/:]([A-Za-z0-9_\-]{2,40})", re.I)
_ID_VALUE = re.compile(r"[A-Za-z0-9_\-/.]{2,40}")


def _clean_label(t: str) -> str:
    return re.sub(r"[\s:*]+$", "", (t or "").strip())


def _is_label(t: str) -> bool:
    t = _clean_label(t)
    return 2 <= len(t) <= 60 and bool(re.search(r"[A-Za-z]", t)) and not ingest.to_date(t)


def _known(t: str) -> bool:
    return ingest.norm_header(_clean_label(t)) in KNOWN


def pair_fields(tokens: list) -> list:
    """[(label, value)] from the visible text pieces of a detail screen. First match for a label wins."""
    pairs, used_as_label, consumed = [], set(), set()

    def add(label: str, value: str) -> None:
        label, value = _clean_label(label), (value or "").strip()
        if _is_label(label) and value and len(pairs) < MAX_PAIRS * 3:
            pairs.append((label, value))

    for i, k in enumerate(tokens):                      # "Label: value" written as one piece
        m = _COLON.match(k["t"]) if k["k"] == "t" else None
        if m and re.search(r"[A-Za-z]", m.group(1)) and not m.group(2).startswith("//"):
            label = "Batch ID" if _BATCH_ID_TAIL.search(m.group(1)) else m.group(1)
            add(label, m.group(2))
            consumed.add(i)
    groups: dict = {}
    for i, k in enumerate(tokens):
        if k["g"] >= 0 and i not in consumed:
            groups.setdefault(k["g"], []).append(i)
    for idx in groups.values():                         # two pieces alone in one box
        if len(idx) != 2:
            continue
        a, b = tokens[idx[0]], tokens[idx[1]]
        if a["k"] == "v" and b["k"] == "v":
            continue
        li, vi = (idx[1], idx[0]) if a["k"] == "v" else (idx[0], idx[1])
        if _is_label(tokens[li]["t"]):
            add(tokens[li]["t"], tokens[vi]["t"])
            used_as_label.add(li)
            consumed.update(idx)
    for i, k in enumerate(tokens):                      # "Label:" followed by its value
        if i in consumed or k["k"] != "t" or not k["t"].rstrip().endswith(":"):
            continue
        j = i + 1
        if j < len(tokens) and j not in used_as_label and not tokens[j]["t"].rstrip().endswith(":"):
            add(k["t"], tokens[j]["t"])
            used_as_label.add(i)
            consumed.update((i, j))
    known = [i for i, k in enumerate(tokens) if i not in consumed and k["k"] == "t" and _known(k["t"])]
    if known:                                           # known labels, value found by position on screen
        def below(lab, c):
            return abs(c["x"] - lab["x"]) <= 12 and 0 <= c["y"] - (lab["y"] + lab["h"]) <= 48

        def right(lab, c):
            return abs((c["y"] + c["h"] / 2) - (lab["y"] + lab["h"] / 2)) <= 10 and 0 <= c["x"] - (lab["x"] + lab["w"]) <= 320

        labs = [tokens[i] for i in known]
        stacked_labels = sum(1 for a in labs for b in labs if a is not b and below(a, b))
        side_labels = sum(1 for a in labs for b in labs if a is not b and right(a, b))
        order = (right, below) if stacked_labels > side_labels else (below, right)
        known_set = set(known)
        for i in known:
            lab = tokens[i]
            for rule in order:
                cands = [(abs(c["y"] - lab["y"]) + abs(c["x"] - lab["x"]), j) for j, c in enumerate(tokens)
                         if j != i and j not in known_set and j not in used_as_label and rule(lab, c)]
                if cands:
                    add(lab["t"], tokens[min(cands)[1]]["t"])
                    break
    out, seen = [], set()
    for label, value in pairs:
        key = ingest.norm_header(label)
        if key and key not in seen:
            seen.add(key)
            out.append((label, value[:300]))
    return out[:MAX_PAIRS]


def batch_id_of(url: str, pairs: list) -> str:
    """The portal batch this screen belongs to: from the address first, else from a 'Batch ID' field."""
    m = _URL_BATCH_ID.search(url or "")
    if m:
        return m.group(1)
    labels = [p[0] for p in pairs]
    idx = ingest.auto_map(labels, "batches").get("ext_batch_id")
    if idx is not None:
        v = pairs[idx][1].strip()
        if _ID_VALUE.fullmatch(v) and re.search(r"\d", v):
            return v
    return ""


def fields_table(pairs: list, batch_id: str) -> dict:
    """The fields as a one-row table, so they go through the same reader as a report."""
    labels, values = [p[0] for p in pairs], [p[1] for p in pairs]
    idx = ingest.auto_map(labels, "batches").get("ext_batch_id")
    if batch_id:
        if idx is None:
            labels, values = ["Batch ID"] + labels, [batch_id] + values
        else:
            values[idx] = batch_id
    elif idx is not None:
        del labels[idx], values[idx]
    return {"headers": labels, "rows": [values]} if labels else {"headers": [], "rows": []}


def scrub_text(text: str) -> str:
    """Free text with Aadhaar-like numbers removed."""
    def repl(m):
        n = "".join(m.groups())
        return "" if n[0] not in "01" and ingest._verhoeff_ok(n) else m.group()
    return ingest._AADHAAR_RE.sub(repl, ingest._MASKED_AADHAAR_RE.sub("", text or ""))
