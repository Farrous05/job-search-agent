"""Markdown output for shortlist/YYYY-MM-DD.md."""
from __future__ import annotations

import html
import urllib.parse
import json
import re
from datetime import date
from pathlib import Path

ID_LINE = re.compile(r"<!--\s*id:\s*(?P<id>[^|]+?)\s*\|\s*(?P<company>[^|]*?)\s*\|\s*(?P<title>[^|]*?)\s*\|\s*(?P<url>\S*)\s*-->")


def _cell(s: str) -> str:
    return (s or "—").replace("|", "/").replace("\n", " ").strip()


def write_shortlist(path: Path, run_date: str, rows: list[dict], notes: list[str]) -> None:
    """rows: dicts with keys source_id, title, company, location, url, deadline, sponsorship, why, applied, flags."""
    lines = [f"# Shortlist: {run_date}", "",
             f"{len(rows)} new roles. Ranked by CV fit, start-date fit, sponsorship clarity, then company.", "",
             "| # | Role | Company | Location | Deadline | Sponsorship | Why it fits | Link |",
             "|---|------|---------|----------|----------|-------------|-------------|------|"]
    for i, r in enumerate(rows, 1):
        company = r["company"] + (" **(already applied)**" if r.get("applied") else "")
        why = r.get("why", "")
        if r.get("flags"):
            why += " ⚠ " + "; ".join(r["flags"])
        lines.append(f"| {i} | {_cell(r['title'])} | {_cell(company)} | {_cell(r['location'])} | "
                     f"{_cell(r.get('deadline'))} | {_cell(r.get('sponsorship'))} | {_cell(why)} | "
                     f"[apply]({r['url']}) |")
    lines.append("")
    for r in rows:   # machine-readable ids, used by `python3 -m jobagent mark`
        lines.append(f"<!-- id: {r['source_id']} | {_cell(r['company'])} | {_cell(r['title'])} | {r['url']} -->")
    if notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in notes]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def shortlist_key(path: Path):
    """Sort shortlists by date, then run number: 2026-11-03 < -live < -run2 < -run10."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:-(.*))?$", path.stem)
    if not m:
        return (path.stem, 0, "")
    rest = m.group(2) or ""
    n = re.match(r"run(\d+)$", rest)
    return (m.group(1), int(n.group(1)) if n else (1 if rest else 0), rest)


def next_shortlist_path(folder: Path, run_date: str) -> Path:
    existing = [f for f in folder.glob(f"{run_date}*.md")]
    if not existing:
        return folder / f"{run_date}.md"
    top = max(shortlist_key(f)[1] for f in existing)
    return folder / f"{run_date}-run{max(top + 1, 2)}.md"


def read_ids(path: Path) -> list[dict]:
    return [m.groupdict() for m in ID_LINE.finditer(path.read_text())]


# --------------------------------------------------------------------------- HTML view
ROW = re.compile(r"^\|\s*(\d+)\s*\|(.*)\|\s*$")
LINK = re.compile(r"\[[^\]]*\]\((\S+?)\)")


def parse_shortlist(path: Path) -> list[dict]:
    """Reads the table rows of a shortlist file (any of our formats) into dicts."""
    rows, ids = [], read_ids(path)
    for line in path.read_text().splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        if len(cells) < 7:
            continue
        title, company, location, deadline, sponsorship, why, link = cells[:7]
        url = (LINK.search(link) or LINK.search(line))
        rows.append({"rank": int(m.group(1)), "title": title, "company": company, "location": location,
                     "deadline": deadline, "sponsorship": sponsorship, "why": why,
                     "url": url.group(1) if url else ""})
    for r, i in zip(rows, ids):
        r["id"] = i["id"]
    return rows


def _descriptions(data_dir: Path) -> dict:
    """source_id -> (description, location) from every saved candidates file, newest last."""
    out = {}
    files = sorted((data_dir / "candidates").glob("*.json")) + sorted((data_dir / "runs").glob("*/candidates.json"))
    for f in files:
        try:
            for c in json.loads(f.read_text()).get("candidates", []):
                out[c["source_id"]] = c.get("description", "")
        except Exception:  # noqa: BLE001 - a broken data file shouldn't stop the page
            continue
    return out


ROLE_START = re.compile(r"(about the role|the role|about the team|what you'?ll do|what you will do|your role|"
                        r"the opportunity|responsibilities|in this role|the position|your mission|vos missions|"
                        r"ihre aufgaben|deine aufgaben)\b[:\s]*", re.I)


def _summary(text: str, n: int = 650) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    m = ROLE_START.search(t[:4000])
    if m and m.start() > 80:          # skip the company boilerplate, start at the role
        t = t[m.start():]
    if len(t) <= n:
        return t
    cut = t[:n]
    return cut[: cut.rfind(". ") + 1] if ". " in cut[200:] else cut.rsplit(" ", 1)[0] + "…"


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                       "nov", "dec"], 1)}


def deadline_date(text: str):
    """A deadline like '22 Nov 2026', 'November 22, 2026', '2026-11-22' or '22/11/2026' (UK order) as a date."""
    from datetime import date
    t = (text or "").lower()
    try:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b", t)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*\.?,?\s+(\d{4})", t)
        if m and m.group(2) in MONTHS:
            return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        m = re.search(r"\b([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", t)
        if m and m.group(1) in MONTHS:
            return date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
    except ValueError:
        return None
    return None


def _deadline_days(text: str) -> int | None:
    """Days until a deadline; None if there's no date."""
    from datetime import date
    d = deadline_date(text)
    return None if d is None else (d - date.today()).days


def _sponsor_class(text: str) -> str:
    t = text.lower()
    if re.search(r"none needed|no sponsorship needed|not needed|free movement|offered|can work in", t):
        return "good"
    if re.search(r"check|mixed|remote", t):
        return "warn"
    return "neutral"


def _initials(company: str) -> str:
    words = re.findall(r"[A-Za-zÀ-ÿ0-9]+", company)
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper() if words else "?"


def _logo(company: str, url: str = "") -> str:
    """Company logo tile: coloured initials, covered by the real logo once /logo has it (see logos.py)."""
    src = "/logo?c=" + urllib.parse.quote(company or "") + "&u=" + urllib.parse.quote(url or "")
    return (f'<div class="logo" style="background:hsl({_hue(company)} 45% 45%)"><span>{html.escape(_initials(company))}</span>'
            f'<img src="{html.escape(src)}" alt="" loading="lazy" onload="this.parentNode.classList.add(\'has\')" '
            f'onerror="this.remove()"></div>')


def _hue(s: str) -> int:
    return sum(ord(c) * (i + 1) for i, c in enumerate(s)) % 360


CSS = """
:root{--bg:#f4f5f7;--card:#fff;--ink:#1b2130;--mute:#606a7b;--line:#e2e5ea;--soft:#eef1f5;--accent:#2f5bd3;
--accent-ink:#fff;--good:#1d7a45;--good-bg:#e6f4ec;--warn:#8a5a00;--warn-bg:#fbf1dc;--bad:#a23a3a;--bad-bg:#f9e5e5;
--shadow:0 1px 2px rgba(20,30,50,.06),0 4px 14px rgba(20,30,50,.05);--round:ui-rounded,"SF Pro Rounded",-apple-system,system-ui,sans-serif;
--r:16px;--ease:cubic-bezier(.2,.7,.2,1)}
@media (prefers-color-scheme:dark){:root{--bg:#101318;--card:#181c24;--ink:#e7eaf0;--mute:#9aa3b3;--line:#2a303b;
--soft:#212733;--accent:#7f9fff;--accent-ink:#0d1220;--good:#62d394;--good-bg:#173126;--warn:#eac46a;--warn-bg:#33291a;
--bad:#f29191;--bad-bg:#3a1f22;--shadow:none}}
*{box-sizing:border-box} [hidden]{display:none!important} html{scroll-behavior:smooth;interpolate-size:allow-keywords}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,system-ui,"Segoe UI",sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
a{color:var(--accent)} main{max-width:920px;margin:0 auto;padding:0 18px 80px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:8px}
button,select,input,textarea,a{transition:background-color .18s var(--ease),border-color .18s var(--ease),color .18s var(--ease),box-shadow .18s var(--ease)}
/* header */
header.top{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 86%,transparent);
backdrop-filter:saturate(1.4) blur(12px);-webkit-backdrop-filter:saturate(1.4) blur(12px);
border-bottom:1px solid var(--line);margin:0 -18px 20px;padding:16px 18px 12px;
display:grid;grid-template-columns:1fr auto;gap:10px 16px;align-items:center}
header.top>*{grid-column:1/-1} header.top>.row1{grid-column:1} header.top>nav.tabs{grid-column:2;grid-row:1}
.row1{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;min-width:0}
h1{font:700 22px/1.2 var(--round);margin:0;letter-spacing:-.015em} .date{color:var(--mute);font-size:13.5px}
nav.tabs{display:flex;gap:2px;padding:3px;background:var(--soft);border-radius:12px;overflow-x:auto;scrollbar-width:none}
nav.tabs a{padding:6px 12px;border-radius:9px;text-decoration:none;color:var(--mute);font-size:13.5px;font-weight:600;white-space:nowrap}
nav.tabs a:hover{color:var(--ink)} nav.tabs a.cur{background:var(--card);color:var(--ink);box-shadow:0 1px 3px rgba(0,0,0,.12)}
nav{font-size:14px} nav a{text-decoration:none}
.stats{display:flex;gap:6px 18px;flex-wrap:wrap;font-size:13px;color:var(--mute)}
.stat{display:flex;align-items:baseline;gap:5px} .stat b{color:var(--ink);font:650 17px/1 var(--round)}
.tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.tools input[type=search]{flex:1;min-width:200px;font:inherit;font-size:14.5px;padding:9px 14px;border-radius:12px;
border:1px solid var(--line);background:var(--card);color:var(--ink)}
.tools input[type=search]:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 18%,transparent)}
.chip{font:inherit;font-size:13px;padding:7px 13px;border-radius:99px;border:1px solid var(--line);background:var(--card);
color:var(--ink);cursor:pointer;display:inline-flex;align-items:center;gap:6px} .chip:hover{border-color:var(--mute)}
.chip.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
select{font:inherit;font-size:13px;padding:7px 10px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
/* reminders: one quiet line, open for the list */
.remind{background:var(--warn-bg);color:var(--warn);border-radius:12px;margin:0 0 16px;font-size:14px}
.remind summary{width:auto;list-style:none;cursor:pointer;padding:10px 14px;font-weight:600;color:var(--warn);display:flex;gap:8px;align-items:center}
.remind summary::-webkit-details-marker{display:none} .remind summary::after{content:"Show";margin-left:auto;font-weight:500;font-size:13px;opacity:.8}
.remind[open] summary::after{content:"Hide"} .remind ul{margin:0;padding:0 14px 12px 32px} .remind li+li{margin-top:3px}
p.remind{padding:10px 14px}
/* cards */
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px 22px;margin:0 0 14px;
box-shadow:var(--shadow);transition:background-color .35s var(--ease),border-color .35s var(--ease),box-shadow .35s var(--ease),opacity .35s var(--ease)}
.card.s-applied{border-color:color-mix(in srgb,var(--good) 45%,var(--line));background:color-mix(in srgb,var(--good-bg) 45%,var(--card))}
.card.s-interested{border-color:color-mix(in srgb,var(--warn) 45%,var(--line));background:color-mix(in srgb,var(--warn-bg) 50%,var(--card))}
.card.s-interviewing,.card.s-offer{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent),var(--shadow)}
.card.s-not_interested,.card.s-rejected{opacity:.5} .card.s-not_interested:hover,.card.s-rejected:hover{opacity:.85}
.top-line{display:flex;gap:16px;align-items:center} .card:hover{border-color:color-mix(in srgb,var(--accent) 35%,var(--line))}
.logo{flex:none;position:relative;overflow:hidden;width:60px;height:60px;border-radius:15px;display:grid;place-items:center;font:700 19px var(--round);color:#fff;box-shadow:0 0 0 1px var(--line)}
.logo img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:8px;opacity:0;transition:opacity .25s var(--ease)}
.logo.has img{opacity:1} .logo.has{box-shadow:0 0 0 1px var(--line),0 1px 3px rgba(0,0,0,.08)}
.head{flex:1;min-width:0} .co{font-weight:650;font-size:14px;color:var(--mute);margin-bottom:2px}
h2{font:650 18px/1.3 var(--round);margin:0;letter-spacing:-.01em;text-wrap:pretty}
.meta{color:var(--mute);margin-top:3px;font-size:13.5px} .meta:not(:empty)::before{content:"📍 ";font-size:12px} .rank{color:var(--mute);font-weight:500;margin-right:6px}
.side{flex:none;display:flex;align-items:center;align-self:flex-start;gap:8px}
.apply{flex:none;background:var(--accent);color:var(--accent-ink);text-decoration:none;padding:8px 16px;border-radius:11px;
font-weight:650;font-size:14px;white-space:nowrap} .apply:hover{filter:brightness(1.08)} .apply:active{transform:translateY(1px)}
/* the fit meter: the one thing to scan for */
.fitm{display:inline-flex;align-items:center;gap:3px;--c:var(--mute)} .fitm i{width:7px;height:14px;border-radius:3px;background:var(--soft)}
.fitm.f5,.fitm.f4{--c:var(--good)} .fitm.f3{--c:var(--warn)} .fitm.f2,.fitm.f1{--c:var(--bad)}
.fitm.f1 i:nth-child(-n+1),.fitm.f2 i:nth-child(-n+2),.fitm.f3 i:nth-child(-n+3),.fitm.f4 i:nth-child(-n+4),.fitm.f5 i{background:var(--c)}
.fitm b{font:650 13px var(--round);color:var(--c);margin-left:5px}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 0 76px}
.tag{font-size:12.5px;padding:3px 9px;border-radius:8px;background:var(--soft);color:var(--mute)}
.tag.good{background:var(--good-bg);color:var(--good)} .tag.warn{background:var(--warn-bg);color:var(--warn)}
.tag.bad{background:var(--bad-bg);color:var(--bad)} .tag.fam{background:transparent;border:1px solid var(--line);color:var(--ink);font-weight:600}
.why{margin:12px 0 0 76px;max-width:72ch;font-size:15px} .flags{margin:6px 0 0 76px;color:var(--warn);font-size:13.5px;max-width:72ch}
details{margin:8px 0 0 76px;color:var(--mute);font-size:14px} summary{cursor:pointer;color:var(--accent);font-size:13.5px;width:fit-content}
details::details-content{block-size:0;overflow:hidden;transition:block-size .3s var(--ease),content-visibility .3s allow-discrete}
details[open]::details-content{block-size:auto} details p{margin:6px 0 0;max-width:75ch}
.lead{margin:8px 0 0 76px;color:var(--mute);font-size:14px;max-width:75ch}
.actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:16px 0 0 76px;padding-top:14px;border-top:1px solid var(--line)}
.actions .apply{margin-right:6px}
.st{font:inherit;font-size:13px;padding:6px 12px;border-radius:10px;border:1px solid transparent;background:var(--soft);
color:var(--ink);cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}
.st:hover{border-color:var(--line);background:var(--card)} .st:active{transform:translateY(1px)} .st:disabled{opacity:.7;cursor:default}
.st.applied.on{background:var(--good);border-color:var(--good);color:var(--accent-ink)}
.st.interested.on{background:var(--warn);border-color:var(--warn);color:var(--card)}
.st.not_interested.on{background:var(--bad);border-color:var(--bad);color:var(--card)}
.letterbit{display:contents} .letterbit .sub{font-size:13px;color:var(--mute)}
.actions .st.letter,.actions .letterbit .st{margin-left:auto} .actions .letterbit .st~.st{margin-left:0}
.saved{color:var(--good);font-size:13px;margin-left:8px}
/* ready banner */
#letterbox{position:fixed;right:16px;bottom:16px;z-index:50;display:flex;flex-direction:column;gap:8px;max-width:min(420px,calc(100vw - 32px))}
.lmsg{display:flex;align-items:center;gap:10px;background:var(--card);color:var(--ink);border:1px solid var(--line);
border-left:4px solid var(--good);border-radius:14px;padding:12px 14px;box-shadow:0 10px 30px rgba(0,0,0,.18);font-size:14px;
animation:rise .35s var(--ease)} .lmsg.bad{border-left-color:var(--warn)} .lmsg span{flex:1}
.lmsg a{color:var(--accent);font-weight:650} .lmsg button{background:none;border:0;color:var(--mute);cursor:pointer;font-size:15px}
@keyframes rise{from{transform:translateY(12px);opacity:0}}
/* misc pages */
.hint{background:var(--card);border:1px dashed var(--line);border-radius:12px;padding:10px 14px;color:var(--mute);font-size:14px;margin:0 0 16px}
.empty{color:var(--mute);text-align:center;padding:40px 20px} h3{font:650 15px var(--round);color:var(--mute);margin:30px 0 8px}
ul.older{color:var(--mute);padding-left:18px}
.stage{font:inherit;font-size:13px;padding:6px 10px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink)}
textarea.note{width:100%;min-height:58px;font:inherit;font-size:14px;padding:9px 12px;border-radius:11px;
border:1px solid var(--line);background:var(--bg);color:var(--ink);margin-top:10px;resize:vertical}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.big{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:14px 16px}
.big b{font:700 26px/1.2 var(--round);display:block} .big span{color:var(--mute);font-size:13px}
table{width:100%;border-collapse:separate;border-spacing:0;background:var(--card);border:1px solid var(--line);border-radius:var(--r);overflow:hidden;font-size:14px}
th,td{text-align:left;padding:9px 14px;border-bottom:1px solid var(--line)} tr:last-child td{border-bottom:0} th{color:var(--mute);font-weight:600}
/* filters */
.fpanel{width:100%;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:6px 14px;margin-top:2px;
max-height:52vh;overflow:auto;animation:drop .22s var(--ease)} @keyframes drop{from{opacity:0;transform:translateY(-4px)}}
.fsec{display:grid;grid-template-columns:76px 1fr;gap:6px 10px;align-items:start;padding:9px 0;border-bottom:1px solid var(--line)}
.fsec:last-child{border-bottom:0} .fsec>b{grid-column:1;grid-row:1/span 3;font-size:13px;color:var(--mute);font-weight:600;padding-top:4px}
.fsec>.fchips{grid-column:2;display:flex;flex-wrap:wrap;gap:6px;min-width:0}
.fc{font:inherit;font-size:12.5px;padding:4px 11px;border-radius:99px;border:1px solid var(--line);background:transparent;color:var(--ink);cursor:pointer}
.fc:hover{border-color:var(--mute)} .fc .n{color:var(--mute);font-size:11.5px;margin-left:3px}
.fc.on{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)} .fc.on .n{color:inherit;opacity:.8} .fc.zero{opacity:.4}
.resline{width:100%;font-size:13px;color:var(--mute)}
button.link{font:inherit;font-size:13px;background:none;border:0;color:var(--accent);cursor:pointer;padding:0 4px}
.more-wrap{text-align:center;margin:14px 0}
/* compact list (All matches) */
#list.compact .card{padding:14px 18px;margin-bottom:10px} #list.compact .logo{width:46px;height:46px;font-size:15px;border-radius:12px}
#list.compact .logo img{padding:6px}
#list.compact h2{font-size:15.5px} #list.compact .meta{font-size:13px}
#list.compact .tags,#list.compact .why,#list.compact .flags,#list.compact .actions{margin-left:62px}
#list.compact .tags{margin-top:7px} #list.compact .why{margin-top:6px;font-size:14px;display:-webkit-box;
-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden} #list.compact details,#list.compact .lead{display:none}
#list.compact .actions{margin-top:8px;padding-top:8px} #list.compact .st{padding:4px 10px;font-size:12.5px}
#list.compact .apply{padding:5px 12px;font-size:13px}
@media (max-width:640px){header.top{position:static;grid-template-columns:1fr}header.top>nav.tabs{grid-column:1;grid-row:auto}
.top-line{gap:12px}.side{align-items:flex-end}
.tags,.why,.flags,details,.lead,.actions{margin-left:0}
#list.compact .tags,#list.compact .why,#list.compact .flags,#list.compact .actions{margin-left:0}
.fsec{grid-template-columns:1fr} .fsec>b{grid-row:auto;padding:0} .fsec>.fchips{grid-column:1} .fpanel{max-height:none}
.tools input[type=search]{min-width:100%} .logo,#list.compact .logo{width:48px;height:48px;font-size:16px} #list.compact .tag{font-size:12px;padding:2px 7px}
.stats{gap:4px 14px} .actions .st.letter,.actions .letterbit .st{margin-left:0}}
/* split view: dense table left, the chosen job right */
body:has(.split) main,body:has(.board) main{max-width:1360px} body.cardsmode main{max-width:920px}
body:has(.split) header.top{position:static}
.split{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:18px;align-items:start}
.jtwrap{background:var(--card);border:1px solid var(--line);border-radius:var(--r);overflow:hidden;min-width:0}
table.jt{border:0;border-radius:0;font-size:13.5px;table-layout:fixed}
.jt col,.jt th:nth-child(1){width:64px} .jt th:nth-child(3){width:17%} .jt th:nth-child(4){width:64px} .jt th:nth-child(5){width:34px}
.jt th{font-size:12px;font-weight:600;color:var(--mute);background:var(--card);padding:10px 10px;user-select:none;white-space:nowrap}
.jt th.sortable{cursor:pointer} .jt th.sortable:hover{color:var(--ink)} .jt th.cur{color:var(--ink)} .jt th.cur::after{content:" ↓"}
.jt td{padding:11px 10px;vertical-align:top;cursor:pointer;border-bottom:1px solid var(--line)}
.jt tbody tr{transition:background-color .15s var(--ease)} .jt tbody tr:hover{background:var(--soft)}
.jt tbody tr.sel{background:color-mix(in srgb,var(--accent) 13%,var(--card))} .jt tbody tr.sel td:first-child{box-shadow:inset 3px 0 0 var(--accent)}
.jt .role{position:relative;padding-left:56px} .jt .role .logo{position:absolute;left:10px;top:11px;width:36px;height:36px;border-radius:10px;font-size:12px}
.jt .role .logo img{padding:4px}
.jt .role b{display:block;font:600 14.5px/1.35 var(--round);text-wrap:pretty}
.jt .role small{display:block;color:var(--mute);font-size:13px;margin-top:1px}
.jt .rwhy{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin-top:4px;font-size:13px;color:var(--ink);opacity:.8;line-height:1.45}
.jt td:first-child,.jt .dl,.jt .c-st,.jt .c-city{padding-top:14px}
.jt .c-city{color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis} .jt .c-city-m{display:none}
.jt .dl{color:var(--mute);white-space:nowrap} .jt .dl.bad{color:var(--bad);font-weight:600} .jt .dl.warn{color:var(--warn)}
.jt .c-st{text-align:center;font-size:13px} .jt tr.s-applied .c-st{color:var(--good)} .jt tr.s-interested .c-st{color:var(--warn)}
.jt tr.s-not_interested{opacity:.5} .jt .fitm i{width:6px;height:12px;border-radius:2px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.keys{margin:0;padding:10px 12px;font-size:12px;color:var(--mute);border-top:1px solid var(--line)}
kbd{font:600 11px var(--round);padding:1px 5px;border:1px solid var(--line);border-bottom-width:2px;border-radius:5px;color:var(--ink)}
.jtwrap .more-wrap{margin:12px 0} .jtwrap #none{padding:30px}
.split.cards{display:block} .split.cards .jtwrap{display:none}
.split:not(.cards) #list.pane{position:sticky;top:16px;max-height:calc(100vh - 32px);overflow:auto;border-radius:var(--r);scrollbar-width:thin}
.split:not(.cards) #list.pane>.card:not(.sel){display:none!important}
.split:not(.cards) #list.pane>.card{margin:0;padding:22px 24px;animation:paneIn .2s var(--ease)}
@keyframes paneIn{from{opacity:.4}}
.split:not(.cards) #list.pane h2{font-size:21px} .split:not(.cards) #list.pane .tags,.split:not(.cards) #list.pane .why,.split:not(.cards) #list.pane .flags,.split:not(.cards) #list.pane details,.split:not(.cards) #list.pane .lead,.split:not(.cards) #list.pane .actions{margin-left:0}
.split:not(.cards) #list.pane .why{font-size:15.5px;margin-top:14px} .split:not(.cards) #list.pane details summary{display:none} .split:not(.cards) #list.pane details{margin-top:14px}
.split:not(.cards) #list.pane details p{color:var(--ink);opacity:.85;font-size:14.5px;line-height:1.65;white-space:pre-line}
.split:not(.cards) #list.pane>.card.sel{display:flex;flex-direction:column} .split:not(.cards) #list.pane .actions{order:1;border-top:0;padding-top:0;margin-top:16px}
.split:not(.cards) #list.pane details,.split:not(.cards) #list.pane .lead{order:2;border-top:1px solid var(--line);padding-top:14px;margin-top:16px}
.st.back{display:none}
@media (max-width:860px){.split{grid-template-columns:1fr} .split:not(.cards) #list.pane{display:none}
.split.open #list.pane{display:block;position:fixed;inset:0;z-index:40;max-height:none;border-radius:0;background:var(--bg);padding:12px;
animation:sheet .25s var(--ease)} @keyframes sheet{from{transform:translateY(24px);opacity:0}}
.split.open .st.back{display:inline-flex;margin:0 0 10px} .jt .c-city{display:none} .jt .c-city-m{display:inline} .keys{display:none}
.split:not(.cards) #list.pane>.card{padding:16px}}
/* applications board */
.calnote{margin:0 0 14px;color:var(--mute);font-size:14px}
.board{display:grid;grid-template-columns:repeat(5,minmax(230px,1fr));gap:12px;overflow-x:auto;padding-bottom:10px;align-items:start;
scroll-snap-type:x proximity}
.col{background:var(--soft);border-radius:var(--r);padding:10px;scroll-snap-align:start;border:2px solid transparent;transition:border-color .15s var(--ease),background-color .15s var(--ease)}
.col.over{border-color:var(--accent);border-style:dashed;background:color-mix(in srgb,var(--accent) 8%,var(--soft))}
.col h3{margin:2px 4px 10px;display:flex;align-items:center;gap:8px;font-size:14px;color:var(--ink)}
.col h3 .n{font:600 12px var(--round);color:var(--mute);background:var(--card);border-radius:99px;padding:1px 8px}
.col .drop{min-height:80px;display:flex;flex-direction:column;gap:8px}
.cempty{margin:8px 4px;font-size:13px;color:var(--mute)}
.board .card{margin:0;padding:12px 12px 10px;cursor:grab;background:var(--card);border-color:var(--line);box-shadow:var(--shadow);opacity:1}
.board .card.dragging{opacity:.4} .board .card.open{cursor:auto}
.col[data-stage=rejected] .card{opacity:.6}
.bhead{all:unset;display:grid;grid-template-columns:34px 1fr;column-gap:10px;align-items:center;width:100%;cursor:pointer}
.bhead .logo{grid-row:span 2;width:34px;height:34px;border-radius:9px;font-size:12px} .bhead .logo img{padding:4px} .bhead b{display:block;font:650 14.5px/1.3 var(--round)}
.bhead span{display:block;color:var(--mute);font-size:13px;margin-top:2px} .bhead:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.board .tags{margin:8px 0 0;gap:4px} .board .tag{font-size:11.5px;padding:2px 7px}
.board .more{display:none;margin-top:10px;padding-top:10px;border-top:1px solid var(--line)} .board .card.open .more{display:block}
.board .actions{margin:0;padding:0;border:0;gap:6px} .board .actions .st.letter,.board .actions .letterbit .st{margin-left:0}
.board .stage{width:100%} .hist{margin:0 0 8px;font-size:12.5px;color:var(--mute)}
.board textarea.note{min-height:64px}
@media (max-width:860px){.board{grid-template-columns:repeat(5,82vw)}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important}html{scroll-behavior:auto}}
"""



# --------------------------------------------------------------------------- page building blocks
def _job(r: dict, desc: dict) -> dict:
    """Normalises a shortlist row or a match into what a card needs."""
    sid = r.get("id") or r.get("source_id", "")
    d = r.get("description") or desc.get(sid) or next(
        (v for k, v in desc.items() if sid and (sid.endswith(k) or k.endswith(sid))), "")
    why_raw = r.get("why", "")
    if "fit" in r and r.get("llm_reason") is not None:
        fit = int(r["fit"])
        why_raw = r["llm_reason"] + (" ⚠ " + "; ".join(r.get("flags") or []) if r.get("flags") else "") \
            + (f" ⚠ {r['concerns']}" if r.get("concerns") else "")
        new = bool(r.get("new_company"))
    else:
        m = re.match(r"\s*(\d)/5", why_raw)
        fit = int(m.group(1)) if m else 0
        new = "(new)" in why_raw
    company_raw = r.get("company", "").replace("**", "")
    why = re.sub(r"^\s*\d/5:\s*", "", why_raw).replace("(new)", "").strip()
    reason, _, flags = why.partition("⚠")
    return {"id": sid, "rank": r.get("rank", 0), "title": r.get("title", ""),
            "company": re.sub(r"\s*\(already applied\)", "", company_raw).strip(),
            "applied_prev": "already applied" in company_raw.lower() or bool(r.get("applied")),
            "location": r.get("location", ""), "url": r.get("url", ""), "deadline": r.get("deadline") or "",
            "sponsorship": r.get("sponsorship", ""), "fit": fit, "new": new, "reason": reason.strip(),
            "flags": " · ".join(x.strip() for x in flags.split("⚠") if x.strip()), "description": d,
            "seen": bool(r.get("seen"))}


def _short_loc(loc: str) -> str:
    parts = [x.strip() for x in re.split(r";|\s\|\s", loc or "") if x.strip()]
    return loc if len(parts) <= 2 else f"{'; '.join(parts[:2])} +{len(parts) - 2} more"


def _short_sponsor(t: str) -> str:
    low = (t or "").lower()
    if low.startswith("no sponsorship needed"):
        return "No visa needed"
    if low == "not stated":
        return "Visa: not stated"
    return t


def _fit_meter(fit: int) -> str:
    if not fit:
        return ""
    return (f'<span class="fitm f{fit}" role="img" aria-label="Fit {fit} out of 5" title="Fit {fit}/5">'
            + "<i></i>" * 5 + f"<b>{fit}/5</b></span>")


def _card(j: dict, st: str, interactive: bool, compact: bool = False, letter=None) -> str:
    esc = html.escape
    days = _deadline_days(j["deadline"])
    tags = []
    if days is not None:
        cls = "bad" if days <= 14 else "warn" if days <= 30 else ""
        when = "closed" if days < 0 else "today" if days == 0 else f"{days} days left"
        tags.append(f'<span class="tag {cls}">Deadline {esc(j["deadline"])} · {when}</span>')
    elif j["deadline"] and j["deadline"] not in ("—", "Not stated"):
        tags.append(f'<span class="tag">Deadline: {esc(j["deadline"])}</span>')
    if j["sponsorship"]:
        sp = _short_sponsor(j["sponsorship"]) if compact else j["sponsorship"]
        tags.append(f'<span class="tag {_sponsor_class(j["sponsorship"])}" title="{esc(j["sponsorship"])}">{esc(sp)}</span>')
    if j["new"]:
        tags.append('<span class="tag">New company</span>')
    if j["applied_prev"]:
        tags.append('<span class="tag good">Already applied</span>')
    if j.get("seen"):
        tags.append('<span class="tag">Shown before</span>')
    summ, more = _summary(j["description"]), _summary(j["description"], 2500)
    body = (f'<details><summary>Show description</summary><p>{esc(more)}</p></details>' if summ and len(more) > len(summ) + 40
            else f'<p class="lead">{esc(summ)}</p>' if summ else "")
    buttons = "".join(
        f'<button class="st {k}{" on" if st == k else ""}" data-s="{k}">{label}</button>'
        for k, label in (("applied", "✓ Applied"), ("interested", "★ Interested"), ("not_interested", "✕ Not for me")))
    rank = f'<span class="rank">{j["rank"]}.</span>' if j["rank"] else ""
    return f"""
<article class="card s-{st}" data-id="{esc(j['id'])}" data-company="{esc(j['company'])}" data-title="{esc(j['title'])}"
 data-url="{esc(j['url'])}" data-deadline="{esc(j['deadline'])}" data-location="{esc(j['location'])}"
 data-rank="{j['rank'] or 999}" data-fit="{j['fit']}" data-days="{days if days is not None else 9999}"
 data-text="{esc((j['title'] + ' ' + j['company'] + ' ' + j['location']).lower())}">
  <div class="top-line">
    {_logo(j['company'], j['url'])}
    <div class="head"><div class="co">{esc(j['company'])}</div><h2>{rank}{esc(j['title'])}</h2>
      <div class="meta" title="{esc(j['location'])}">{esc(_short_loc(j['location']) if compact else j['location'])}</div></div>
    <div class="side">{_fit_meter(j['fit'])}</div>
  </div>
  <div class="tags">{''.join(tags)}</div>
  {f'<p class="why">{esc(j["reason"].rstrip("."))}.</p>' if j['reason'] else ''}
  {f'<div class="flags">⚠ {esc(j["flags"])}</div>' if j['flags'] else ''}
  {body}
  <div class="actions"><a class="apply" href="{esc(j['url'])}" target="_blank" rel="noopener">Apply ↗</a>{(buttons + _letter_bit(letter)) if interactive else ''}</div>
</article>"""


def _letter_bit(state) -> str:
    """The ✍ button, wrapped so the page can swap it in place when the letter is ready (see /api/apply_states)."""
    return f' <span class="letterbit">{_letter_inner(state)}</span>'


def _letter_inner(state) -> str:
    """The ✍ button: ask Claude (via the bot) for a cover letter + the right CV, then links to them."""
    if state == "queued":
        return '<span class="sub waiting">✍ cover letter being written (~10 min)…</span>'
    if isinstance(state, dict):
        q = lambda p: "/file?p=" + urllib.parse.quote(p)  # noqa: E731
        d = state["dir"]
        return ((f'<a class="st" href="{q(d + "/cover_letter.pdf")}" target="_blank">📄 Cover letter</a>' if state["letter"] else "")
                + (f' <a class="st" href="{q(state["cv"])}" target="_blank">📎 CV to send</a>' if state["cv"] else "")
                + f' <a class="st" href="{q(d + "/checklist.md")}" target="_blank">☑ Checklist</a>'
                + f' <a class="st" href="{q(d + "/answers.md")}" target="_blank">✎ Answers</a>')
    return '<button class="st letter">✍ Cover letter + CV</button>'


TABS = (("/", "Top picks"), ("/all", "All matches"), ("/applied", "My applications"), ("/cv", "CV"),
        ("/stats", "Stats"))


def _page(title: str, sub: str, active: str, inner: str, interactive: bool, tools: str = "", stats: str = "",
          reminders: list[str] | None = None, script: str = "") -> str:
    esc = html.escape
    tabs = "".join(f'<a class="{"cur" if href == active else ""}" href="{href}">{label}</a>' for href, label in TABS) \
        if interactive else ""
    rem = ""
    if reminders:
        n = len(reminders)
        rem = (f'<details class="remind"><summary>⏰ {n} follow-up{"s" if n != 1 else ""} due</summary><ul>'
               + "".join(f"<li>{esc(r)}</li>" for r in reminders[:8]) + "</ul></details>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><main>
<header class="top">
  <div class="row1"><h1>{esc(title)}</h1><span class="date">{esc(sub)}</span></div>
  {f'<nav class="tabs">{tabs}</nav>' if tabs else ''}
  {f'<div class="stats">{stats}</div>' if stats else ''}
  {f'<div class="tools">{tools}</div>' if tools else ''}
</header>
{'' if interactive else HINT}{rem}
{inner}
</main><script>{script}</script></body></html>"""


def _tools(interactive: bool, fit_filter: bool = False) -> str:
    fits = ('<select id="minfit"><option value="3">Fit 3+/5</option><option value="4">Fit 4+/5</option>'
            '<option value="5">Fit 5/5</option><option value="0">Any fit</option></select>') if fit_filter else ""
    chips = ('<button class="chip" data-f="reported">Not marked</button><button class="chip" data-f="interested">Interested</button>'
             '<button class="chip" data-f="applied">Applied</button>'
             '<label class="chip"><input type="checkbox" id="hide"> hide "not for me"</label>') if interactive else ""
    return (f'<input type="search" id="q" placeholder="Search jobs…"><button class="chip on" data-f="all">All</button>{chips}'
            f'{fits}<select id="sort"><option value="rank">Sort: best match</option><option value="fit">Sort: fit score</option>'
            f'<option value="days">Sort: deadline soonest</option></select>')


def _stat_boxes(n: int, cards: list[str], statuses: list[str]) -> str:
    return (f'<div class="stat"><b>{n}</b>jobs</div>'
            f'<div class="stat"><b>{statuses.count("applied")}</b>applied</div>'
            f'<div class="stat"><b>{statuses.count("interested")}</b>interested</div>'
            f'<div class="stat"><b>{sum(1 for c in cards if re.search(r'data-fit="[45]"', c))}</b>strong fits (4–5/5)</div>')


# --------------------------------------------------------------------------- pages
def write_html(md_path: Path, data_dir: Path, out: Path | None, others: list[Path],
               statuses: dict | None = None, interactive: bool = False, reminders: list[str] | None = None,
               letters: dict | None = None) -> int | str:
    """Top picks page for one shortlist file. Returns the HTML when out is None."""
    statuses = statuses or {}
    desc = _descriptions(data_dir)
    jobs = [_job(r, desc) for r in parse_shortlist(md_path)]
    sts = [statuses.get(j["id"], "reported") for j in jobs]
    letters = letters or {}
    cards = [_card(j, st, interactive, letter=letters.get(j["id"])) for j, st in zip(jobs, sts)]
    esc = html.escape
    href = (lambda o: f"/s/{o.stem}") if interactive else (lambda o: f"{o.stem}.html")
    older = "".join(f'<li><a href="{esc(href(o))}">{esc(o.stem)}</a></li>'
                    for o in sorted(others, key=shortlist_key, reverse=True) if o != md_path)
    inner = (f'<div id="list">{"".join(cards) or "<p class=empty>No roles in this shortlist.</p>"}</div>'
             '<p class="empty" id="none" hidden>No jobs match these filters.</p>'
             + (f'<h3>Earlier shortlists</h3><ul class="older">{older}</ul>' if older else ""))
    page = _page("Your job shortlist", md_path.stem, "/", inner, interactive, _tools(interactive),
                 _stat_boxes(len(jobs), cards, sts), reminders, SCRIPT + (STATUS_SCRIPT if interactive else "") + SPLIT_SCRIPT)
    if out is None:
        return page
    out.write_text(page)
    return len(jobs)


COUNTRIES = {
    "United Kingdom": ["united kingdom", "uk", "england", "scotland", "wales", "london", "cambridge", "oxford",
                       "edinburgh", "manchester", "bristol", "belfast", "glasgow", "leeds", "birmingham", "reading"],
    "France": ["france", "fr", "paris", "île-de-france", "ile-de-france", "lyon", "toulouse", "grenoble", "nice",
               "sophia antipolis", "lille", "bordeaux", "nantes", "montpellier", "marseille", "rennes"],
    "Germany": ["germany", "deutschland", "de", "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne",
                "köln", "stuttgart", "düsseldorf", "leipzig", "heidelberg", "karlsruhe", "tübingen", "darmstadt"],
    "Netherlands": ["netherlands", "nederland", "nl", "amsterdam", "rotterdam", "eindhoven", "utrecht", "the hague",
                    "delft", "veldhoven"],
    "Switzerland": ["switzerland", "ch", "zurich", "zürich", "geneva", "lausanne", "basel", "zug", "bern"],
    "Ireland": ["ireland", "ie", "dublin", "cork", "galway"],
    "Spain": ["spain", "españa", "es", "madrid", "barcelona", "valencia", "seville", "malaga", "málaga"],
    "Italy": ["italy", "italia", "it", "milan", "milano", "rome", "roma", "turin", "torino", "bologna"],
    "Portugal": ["portugal", "pt", "lisbon", "lisboa", "porto"],
    "Belgium": ["belgium", "be", "brussels", "antwerp", "ghent", "leuven"],
    "Sweden": ["sweden", "se", "stockholm", "gothenburg", "malmö"],
    "Denmark": ["denmark", "dk", "copenhagen", "aarhus"],
    "Norway": ["norway", "no", "oslo", "bergen", "trondheim"],
    "Finland": ["finland", "fi", "helsinki", "espoo"],
    "Poland": ["poland", "pl", "warsaw", "krakow", "kraków", "wroclaw", "wrocław", "gdansk", "gdańsk"],
    "Austria": ["austria", "at", "vienna", "wien"],
    "Czechia": ["czechia", "czech republic", "cz", "prague", "brno"],
    "UAE": ["united arab emirates", "uae", "ae", "dubai", "abu dhabi", "sharjah", "ajman", "ras al khaimah"],
    "Saudi Arabia": ["saudi arabia", "ksa", "sa", "riyadh", "jeddah", "jedda", "dammam", "khobar", "dhahran",
                     "neom", "thuwal", "kaust"],
    "Other EU": ["luxembourg", "romania", "bucharest", "cluj", "hungary", "budapest", "bulgaria", "sofia", "greece",
                 "athens", "croatia", "zagreb", "slovenia", "ljubljana", "slovakia", "bratislava", "estonia", "tallinn",
                 "latvia", "riga", "lithuania", "vilnius", "cyprus", "limassol", "malta", "iceland"],
}
_COUNTRY_RX = [(c, re.compile(r"(?<![a-zà-ÿ])(" + "|".join(re.escape(w) for w in sorted(ws, key=len, reverse=True)
                                                          if len(w) > 2) + r")(?![a-zà-ÿ])"),
                {w for w in ws if len(w) <= 2}) for c, ws in COUNTRIES.items()]
def _regions() -> dict:
    import tomllib
    p = Path(__file__).resolve().parent.parent / "config/regions.toml"
    return tomllib.loads(p.read_text()) if p.exists() else {}


def _label(name: str) -> str:
    return name.replace("_", " ").replace("-", " ").title() if len(name) > 3 else name.upper()


def countries_of(location: str) -> list[str]:
    t = (location or "").lower()
    segs = {x.strip() for x in re.split(r"[;,|/]", t)}          # 2-letter codes ("fr", "de") only as a whole part
    out = [c for c, rx, codes in _COUNTRY_RX if rx.search(t) or segs & codes]
    if not out and "remote" in t:
        out = ["Remote"]
    return out or ["Other"]


def _age_days(posted: str) -> int:
    from datetime import date
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", posted or "")
    if not m:
        return 9999
    try:
        return (date.today() - date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
    except ValueError:
        return 9999


def all_matches_html(run: Path | None, statuses: dict, interactive: bool = True,
                     reminders: list[str] | None = None, applied_companies: set | None = None,
                     letters: dict | None = None) -> str:
    """Every role Claude scored in the latest run, with a filter panel (fit, role type, country, status,
    deadline, posted date, extras), live counts, a compact/detailed view and 'show more' paging."""
    esc = html.escape
    matches = []
    if run is not None and (run / "matches.json").exists():
        matches = json.loads((run / "matches.json").read_text()).get("matches", [])
    applied_co = {c.lower() for c in (applied_companies or set())}
    cards, sts, country_n = [], [], {}
    regions = _regions()
    hubs = {h for r in regions.values() for h in r.get("hub", [])}
    fam_labels = sorted({f for m in matches for f in (m.get("families") or [])})
    fam_labels = [(f, _label(f)) for f in fam_labels]
    region_opts = [(r, regions.get(r, {}).get("label", _label(r)))
                   for r in sorted({m.get("region", "") for m in matches} - {""})]
    for i, m in enumerate(matches, 1):
        j = _job(m, {})
        j["rank"] = i
        st = statuses.get(j["id"], "reported")
        fams = set(m.get("families") or [])
        fam = " ".join(sorted(fams))
        cs = countries_of(j["location"])
        for c in cs:
            country_n[c] = country_n.get(c, 0) + 1
        days = _deadline_days(j["deadline"])
        extra = {"fam": fam, "countries": "|".join(cs), "region": m.get("region", ""),
                 "age": _age_days(m.get("posted", "")), "new": "1" if j["new"] else "",
                 "appco": "1" if (j["applied_prev"] or j["company"].lower() in applied_co) else "",
                 "hub": "1" if any(h in j["location"].lower() for h in hubs) else "",
                 "seen": "1" if j.get("seen") else "", "dl": "" if days is None else str(days)}
        attrs = " ".join(f'data-{k}="{esc(str(v))}"' for k, v in extra.items())
        card = _card(j, st, interactive, compact=True, letter=(letters or {}).get(j["id"])).replace("<article ", f"<article {attrs} ", 1)
        fam_tags = "".join(f'<span class="tag fam">{lab}</span>' for k, lab in fam_labels if k in fam.split())
        age = extra["age"]
        if age < 9999:
            fam_tags += f'<span class="tag">{"today" if age <= 0 else f"posted {age}d ago"}</span>'
        cards.append(card.replace('<div class="tags">', f'<div class="tags">{fam_tags}', 1))
        sts.append(st)
    empty = ("<p class=empty>No scored roles yet. Run a job search first (findjobs, or /run in Telegram): Claude "
             "scores every role that passes your filters.</p>")
    top_c = sorted(country_n.items(), key=lambda x: -x[1])

    def chips(group: str, opts, multi: bool = True) -> str:
        return f'<div class="fchips" data-group="{group}" data-multi="{1 if multi else 0}">' + "".join(
            f'<button class="fc" data-v="{esc(v)}">{esc(lab)}<span class="n"></span></button>' for v, lab in opts) + "</div>"
    panel = f"""
<div id="fpanel" class="fpanel">
  <div class="fsec"><b>Fit</b>{chips("fit", (("5", "5/5"), ("4", "4+"), ("3", "3+"), ("0", "Any")), False)}</div>
  <div class="fsec"><b>Role</b>{chips("fam", fam_labels)}</div>
  <div class="fsec"><b>Where</b>{chips("region", region_opts)}
    {chips("country", [(c, c) for c, _ in top_c])}
    {chips("hub", (("1", "Big hubs only"),))}</div>
  <div class="fsec"><b>Status</b>{chips("status", (("reported", "Not marked"), ("interested", "★ Interested"),
                                                    ("applied", "✓ Applied"), ("not_interested", "✕ Not for me")))}</div>
  <div class="fsec"><b>Deadline</b>{chips("dl", (("14", "Closes within 14 days"), ("any", "Has a deadline"),
                                                  ("open", "Not closed")), False)}</div>
  <div class="fsec"><b>Posted</b>{chips("age", (("7", "Last 7 days"), ("30", "Last 30 days")), False)}</div>
  <div class="fsec"><b>More</b>{chips("more", (("new", "New companies only"), ("noappco", "Hide companies I applied to"),
                                              ("noseen", "Hide shown before")))}</div>
</div>"""
    tools = f"""<input type="search" id="q" placeholder="Search title, company, city, reason…">
<button class="chip" id="ftoggle">Filters <span id="fcount"></span></button>
<select id="sort"><option value="rank">Best match</option><option value="fit">Fit score</option>
<option value="days">Deadline soonest</option><option value="age">Newest posted</option>
<option value="company">Company A–Z</option></select>
<button class="chip" id="view">Detailed view</button>{panel}
<div class="resline"><span id="shown"></span> <button class="link" id="clear">Clear filters</button></div>"""
    inner = (f'<div id="list" class="compact">{"".join(cards) or empty}</div>'
             f'<p class="empty" id="none" hidden>No jobs match these filters. <button class="link" id="clear2">'
             f'Clear filters</button></p><div class="more-wrap"><button class="chip" id="more" hidden>Show more</button></div>')
    return _page("All matches", f"{run.name if run else ''} · {len(cards)} scored roles", "/all", inner, interactive,
                 tools, _stat_boxes(len(cards), cards, sts), reminders,
                 ALL_SCRIPT + (STATUS_SCRIPT if interactive else "") + SPLIT_SCRIPT)


ALL_SCRIPT = """
const list = document.getElementById('list'), q = document.getElementById('q'), sortSel = document.getElementById('sort');
const PAGE = 40; let limit = PAGE;
const DEF = {fit: ['4'], status: ['reported', 'interested', 'applied']};
let F = {};
try { F = JSON.parse(localStorage.getItem('allFilters') || 'null') || {}; } catch (e) {}
if (!Object.keys(F).length) F = JSON.parse(JSON.stringify(DEF));
const cards = list ? [...list.querySelectorAll('.card')] : [];
cards.forEach(c => { c.dataset.text = (c.dataset.text + ' ' + (c.querySelector('.why') || {textContent: ''}).textContent).toLowerCase(); });
const stOf = c => (c.className.match(/s-(\\w+)/) || [, 'reported'])[1];
const TESTS = {
  fit: (c, v) => v.some(x => +c.dataset.fit >= +x),
  fam: (c, v) => v.some(x => c.dataset.fam.split(' ').includes(x)),
  region: (c, v) => v.includes(c.dataset.region),
  country: (c, v) => v.some(x => c.dataset.countries.split('|').includes(x)),
  hub: (c, v) => c.dataset.hub === '1',
  status: (c, v) => v.includes(stOf(c)),
  dl: (c, v) => v[0] === '14' ? (c.dataset.dl !== '' && +c.dataset.dl >= 0 && +c.dataset.dl <= 14)
              : v[0] === 'any' ? c.dataset.dl !== '' : (c.dataset.dl === '' || +c.dataset.dl >= 0),
  age: (c, v) => +c.dataset.age <= +v[0],
  more: (c, v) => (!v.includes('new') || c.dataset.new === '1') && (!v.includes('noappco') || c.dataset.appco !== '1')
                  && (!v.includes('noseen') || c.dataset.seen !== '1'),
};
function passes(c, skip) {
  const term = q ? q.value.trim().toLowerCase() : '';
  if (term && !term.split(/\\s+/).every(t => c.dataset.text.includes(t))) return false;
  for (const g in F) { if (g === skip || !F[g] || !F[g].length) continue; if (!TESTS[g](c, F[g])) return false; }
  return true;
}
function saveFilters() { try { localStorage.setItem('allFilters', JSON.stringify(F)); } catch (e) {} }
function apply(resetLimit) {
  if (!list) return; if (resetLimit) limit = PAGE;
  const key = sortSel ? sortSel.value : 'rank';
  const by = {rank: (a, b) => a.dataset.rank - b.dataset.rank,
    fit: (a, b) => (b.dataset.fit - a.dataset.fit) || (a.dataset.rank - b.dataset.rank),
    days: (a, b) => ((a.dataset.dl === '' ? 9999 : +a.dataset.dl) - (b.dataset.dl === '' ? 9999 : +b.dataset.dl)) || (a.dataset.rank - b.dataset.rank),
    age: (a, b) => (a.dataset.age - b.dataset.age) || (a.dataset.rank - b.dataset.rank),
    company: (a, b) => a.dataset.company.localeCompare(b.dataset.company) || (a.dataset.rank - b.dataset.rank)}[key];
  cards.sort(by).forEach(c => list.appendChild(c));
  let match = 0;
  cards.forEach(c => { const ok = passes(c); if (ok) match++; c.style.display = ok && match <= limit ? '' : 'none'; });
  document.querySelectorAll('.fchips').forEach(box => {
    const g = box.dataset.group;
    box.querySelectorAll('.fc').forEach(b => {
      const v = b.dataset.v, on = (F[g] || []).includes(v); b.classList.toggle('on', on);
      const n = cards.filter(c => passes(c, g) && TESTS[g](c, [v])).length;
      b.querySelector('.n').textContent = g === 'more' ? '' : ' ' + n; b.classList.toggle('zero', !n && !on);
    });
  });
  const active = Object.values(F).filter(v => v && v.length).length;
  document.getElementById('fcount').textContent = active ? '(' + active + ')' : '';
  document.getElementById('shown').textContent = 'Showing ' + Math.min(match, limit) + ' of ' + match + ' matching · ' + cards.length + ' scored';
  const more = document.getElementById('more'); more.hidden = match <= limit; more.textContent = 'Show more (' + (match - limit) + ' left)';
  const none = document.getElementById('none'); if (none) none.hidden = match > 0 || !cards.length;
  saveFilters();
}
document.querySelectorAll('.fchips').forEach(box => box.addEventListener('click', e => {
  const b = e.target.closest('.fc'); if (!b) return;
  const g = box.dataset.group, v = b.dataset.v, cur = F[g] || [];
  if (box.dataset.multi === '1') F[g] = cur.includes(v) ? cur.filter(x => x !== v) : [...cur, v];
  else F[g] = cur.includes(v) ? [] : [v];
  if (g === 'fit' && F.fit[0] === '0') F.fit = [];
  apply(true);
}));
function clearAll() { F = {}; if (q) q.value = ''; apply(true); }
document.getElementById('clear').onclick = clearAll;
const c2 = document.getElementById('clear2'); if (c2) c2.onclick = clearAll;
document.getElementById('more').onclick = () => { limit += PAGE * 2; apply(false); };
const panel = document.getElementById('fpanel'), tog = document.getElementById('ftoggle');
let open = false; try { const o = localStorage.getItem('fpanel2'); if (o !== null) open = o === '1'; } catch (e) {}
function showPanel() { panel.hidden = !open; tog.classList.toggle('on', open); }
tog.onclick = () => { open = !open; try { localStorage.setItem('fpanel2', open ? '1' : '0'); } catch (e) {} showPanel(); };
showPanel();
const view = document.getElementById('view');
let detailed = false; try { detailed = localStorage.getItem('detailed') === '1'; } catch (e) {}
function showView() { list && list.classList.toggle('compact', !detailed); view.textContent = detailed ? 'Compact view' : 'Detailed view'; }
view.onclick = () => { detailed = !detailed; try { localStorage.setItem('detailed', detailed ? '1' : '0'); } catch (e) {} showView(); };
showView();
let t; if (q) q.addEventListener('input', () => { clearTimeout(t); t = setTimeout(() => apply(true), 120); });
if (sortSel) { try { sortSel.value = localStorage.getItem('allSort') || 'rank'; } catch (e) {}
  sortSel.addEventListener('change', () => { try { localStorage.setItem('allSort', sortSel.value); } catch (e) {} apply(true); }); }
apply(true);
"""


SPLIT_SCRIPT = """
(() => {
const list = document.getElementById('list');
if (!list || !list.querySelector(':scope > .card')) return;
const cards = () => [...list.querySelectorAll(':scope > .card')];
const narrow = () => matchMedia('(max-width: 860px)').matches;
list.classList.remove('compact'); const vb = document.getElementById('view'); if (vb) vb.hidden = true;
const split = document.createElement('div'); split.className = 'split'; list.before(split);
const wrap = document.createElement('div'); wrap.className = 'jtwrap';
wrap.innerHTML = '<table class="jt"><thead><tr><th data-k="fit">Fit</th><th data-k="rank">Role</th>'
  + '<th data-k="company" class="c-city">City</th><th data-k="days">Closes</th><th class="c-st"><span class="vh">Status</span></th></tr></thead>'
  + '<tbody></tbody></table><p class="keys">↑ ↓ move · <kbd>A</kbd> applied · <kbd>I</kbd> interested · <kbd>X</kbd> not for me · <kbd>Enter</kbd> open posting</p>';
split.append(wrap, list); list.classList.add('pane');
for (const e of [document.querySelector('.more-wrap'), document.getElementById('none')]) if (e) split.after(e);
const lay = document.createElement('button'); lay.className = 'chip'; lay.id = 'layout';
const anchorEl = vb || document.getElementById('sort'); if (anchorEl) anchorEl.after(lay); else { const t = document.querySelector('.tools'); if (t) t.append(lay); }
let cardsMode = true; try { cardsMode = localStorage.getItem('layout2') !== 'table'; } catch (e) {}
function showLayout() {
  split.classList.toggle('cards', cardsMode); document.body.classList.toggle('cardsmode', cardsMode);
  if (cardsMode) list.querySelectorAll('details[open]').forEach(d => d.open = false);
  lay.textContent = cardsMode ? '▤ Table view' : '▦ Card view';
  if (vb) vb.hidden = !cardsMode;
  let det = false; try { det = localStorage.getItem('detailed') === '1'; } catch (e) {}
  list.classList.toggle('compact', cardsMode && !!vb && !det);
  if (vb) vb.textContent = det ? 'Compact view' : 'Detailed view';
}
lay.onclick = () => { cardsMode = !cardsMode; try { localStorage.setItem('layout2', cardsMode ? 'cards' : 'table'); } catch (e) {}
  split.classList.remove('open'); showLayout(); };
showLayout();
const back = document.createElement('button'); back.className = 'st back'; back.textContent = '← Back to the list'; list.prepend(back);
back.onclick = () => split.classList.remove('open');
const tb = wrap.querySelector('tbody'), rows = new Map();
const esc = t => String(t || '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const stOf = c => (c.className.match(/s-(\\w+)/) || [, 'reported'])[1];
const ICON = {applied: '✓', interested: '★', not_interested: '✕', interviewing: '🎤', offer: '🎉', rejected: '✕'};
function closes(c) {
  const v = c.dataset.dl !== undefined ? c.dataset.dl : (c.dataset.days === '9999' ? '' : c.dataset.days);
  if (v === '' || v === undefined) return ['—', ''];
  const n = +v; return n < 0 ? ['closed', 'bad'] : n === 0 ? ['today', 'bad'] : [n + 'd', n <= 14 ? 'bad' : n <= 30 ? 'warn' : ''];
}
cards().forEach(c => {
  const tr = document.createElement('tr'), f = +c.dataset.fit || 0, [d, dc] = closes(c);
  const loc = (c.dataset.location || '').split(/;|\\|/)[0].trim();
  const why = ((c.querySelector('.why') || {}).textContent || '').trim();
  tr.dataset.id = c.dataset.id;
  tr.innerHTML = `<td><span class="fitm f${f}" title="Fit ${f}/5">${'<i></i>'.repeat(5)}</span></td>`
    + `<td class="role"><b>${esc(c.dataset.title)}</b><small>${esc(c.dataset.company)}<span class="c-city-m"> · ${esc(loc)}</span></small>`
    + (why ? `<span class="rwhy">${esc(why)}</span>` : '') + `</td>`
    + `<td class="c-city" title="${esc(c.dataset.location)}">${esc(loc)}</td><td class="dl ${dc}">${d}</td><td class="c-st"></td>`;
  const lg = c.querySelector('.logo'); if (lg) tr.querySelector('.role').prepend(lg.cloneNode(true));
  tr.onclick = () => select(c.dataset.id, true);
  rows.set(c.dataset.id, tr);
});
let selId = null, busy = false;
function select(id, user) {
  const c = cards().find(x => x.dataset.id === id); if (!c) return;
  busy = true;
  list.querySelectorAll(':scope > .card.sel').forEach(x => { if (x !== c) x.classList.remove('sel'); });
  if (!c.classList.contains('sel')) c.classList.add('sel');
  selId = id; rows.forEach((r, k) => r.classList.toggle('sel', k === id));
  const det = c.querySelector('details'); if (det && !cardsMode) det.open = true;
  if (user && narrow() && !cardsMode) split.classList.add('open');
  list.scrollTop = 0; busy = false;
}
function sync() {
  tb.replaceChildren(...cards().map(c => {
    const tr = rows.get(c.dataset.id), s = stOf(c), cell = tr.lastElementChild;
    tr.hidden = c.style.display === 'none';
    tr.classList.toggle('sel', c.dataset.id === selId);
    [...tr.classList].filter(x => x.startsWith('s-')).forEach(x => tr.classList.remove(x)); tr.classList.add('s-' + s);
    cell.textContent = ICON[s] || ''; cell.title = s === 'reported' ? '' : s.replace('_', ' ');
    return tr;
  }));
  const cur = selId && rows.get(selId);
  if (cur && !cur.hidden) { const c = cards().find(x => x.dataset.id === selId); if (c && !c.classList.contains('sel')) select(selId, false); }
  else if (!narrow()) { const first = [...tb.rows].find(r => !r.hidden); if (first) select(first.dataset.id, false); }
}
let queued = false;
new MutationObserver(() => { if (busy || queued) return; queued = true; setTimeout(() => { queued = false; sync(); }, 0); })
  .observe(list, {subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'style']});
const sortSel = document.getElementById('sort');
wrap.querySelectorAll('th[data-k]').forEach(th => {
  if (!sortSel || ![...sortSel.options].some(o => o.value === th.dataset.k)) return;
  th.classList.add('sortable'); th.tabIndex = 0;
  th.onclick = th.onkeydown = e => { if (e.type === 'keydown' && e.key !== 'Enter') return;
    sortSel.value = th.dataset.k; sortSel.dispatchEvent(new Event('change')); markSort(); };
});
function markSort() { wrap.querySelectorAll('th').forEach(th => th.classList.toggle('cur', !!sortSel && th.dataset.k === sortSel.value)); }
markSort();
document.addEventListener('keydown', e => {
  const tg = e.target.closest ? e.target : document.body;
  if (tg.closest('input, textarea, select, [contenteditable]') || e.metaKey || e.ctrlKey || e.altKey) return;
  const vis = [...tb.rows].filter(r => !r.hidden), i = vis.findIndex(r => r.dataset.id === selId);
  const n = e.key === 'ArrowDown' || e.key === 'j' ? vis[Math.min(i + 1, vis.length - 1)]
          : e.key === 'ArrowUp' || e.key === 'k' ? vis[Math.max(i - 1, 0)] : null;
  if (n) { e.preventDefault(); select(n.dataset.id, false); n.scrollIntoView({block: 'nearest'}); return; }
  const c = list.querySelector(':scope > .card.sel'); if (!c) return;
  const s = {a: 'applied', i: 'interested', x: 'not_interested'}[e.key.toLowerCase()];
  if (s) { const b = c.querySelector(`.st[data-s="${s}"]`); if (b) { e.preventDefault(); b.click(); } }
  else if (e.key === 'Enter' && !tg.closest('a, button')) { const a = c.querySelector('a.apply'); if (a) window.open(a.href, '_blank', 'noopener'); }
  else if (e.key === 'Escape') split.classList.remove('open');
});
sync();
})();
"""

BOARD_SCRIPT = """
(() => {
const board = document.querySelector('.board'); if (!board) return;
function counts() { board.querySelectorAll('.col').forEach(col => {
  const n = col.querySelectorAll('.card').length; col.querySelector('h3 .n').textContent = n;
  col.querySelector('.cempty').hidden = n > 0; }); }
function moveTo(card, stage) {
  const col = board.querySelector(`.col[data-stage="${stage}"] .drop`);
  if (col && card.parentElement !== col) { col.prepend(card); counts(); }
}
board.addEventListener('click', e => {
  const h = e.target.closest('.bhead'); if (!h) return;
  const card = h.closest('.card'), open = card.classList.toggle('open'); h.setAttribute('aria-expanded', open);
});
board.addEventListener('change', e => {
  const sel = e.target.closest('select.stage'); if (sel) moveTo(sel.closest('.card'), sel.value);
});
let dragged = null;
board.addEventListener('dragstart', e => { const c = e.target.closest('.card'); if (!c) return;
  dragged = c; c.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', c.dataset.id); });
board.addEventListener('dragend', () => { if (dragged) dragged.classList.remove('dragging'); dragged = null;
  board.querySelectorAll('.col.over').forEach(c => c.classList.remove('over')); });
board.querySelectorAll('.col').forEach(col => {
  col.addEventListener('dragover', e => { if (!dragged) return; e.preventDefault(); col.classList.add('over'); });
  col.addEventListener('dragleave', e => { if (!col.contains(e.relatedTarget)) col.classList.remove('over'); });
  col.addEventListener('drop', e => {
    e.preventDefault(); col.classList.remove('over'); if (!dragged) return;
    const sel = dragged.querySelector('select.stage'), stage = col.dataset.stage;
    if (sel.value === stage) return;
    sel.value = stage; sel.dispatchEvent(new Event('change', {bubbles: true}));
  });
});
counts();
})();
"""

HINT = """<p class="hint">To mark jobs as Applied / Interested / Not for me, run <code>python3 -m jobagent view</code>
in Terminal (this file on its own can't save your clicks).</p>"""

SCRIPT = """
const list = document.getElementById('list'), q = document.getElementById('q'), sortSel = document.getElementById('sort');
const minFit = document.getElementById('minfit'), hideBox = document.getElementById('hide');
let filter = 'all';
function apply() {
  if (!list) return;
  const term = q ? q.value.trim().toLowerCase() : ''; let shown = 0;
  const cards = [...list.querySelectorAll('.card')];
  const key = sortSel ? sortSel.value : 'rank';
  cards.sort((a, b) => key === 'rank' ? a.dataset.rank - b.dataset.rank
    : key === 'fit' ? (b.dataset.fit - a.dataset.fit) || (a.dataset.rank - b.dataset.rank)
    : (a.dataset.days - b.dataset.days) || (a.dataset.rank - b.dataset.rank));
  cards.forEach(c => list.appendChild(c));
  const mf = minFit ? +minFit.value : 0;
  cards.forEach(c => {
    const st = (c.className.match(/s-(\\w+)/) || [, 'reported'])[1];
    const ok = (!term || c.dataset.text.includes(term)) && (filter === 'all' || st === filter)
      && (+c.dataset.fit >= mf || !mf) && !(hideBox && hideBox.checked && st === 'not_interested');
    c.style.display = ok ? '' : 'none'; if (ok) shown++;
  });
  const none = document.getElementById('none'); if (none) none.hidden = shown > 0 || !cards.length;
}
document.querySelectorAll('.chip[data-f]').forEach(ch => ch.addEventListener('click', () => {
  filter = ch.dataset.f; document.querySelectorAll('.chip[data-f]').forEach(x => x.classList.toggle('on', x === ch)); apply();
}));
if (q) q.addEventListener('input', apply);
if (sortSel) sortSel.addEventListener('change', apply);
if (minFit) minFit.addEventListener('change', apply);
if (hideBox) { try { hideBox.checked = localStorage.getItem('hideNI') === '1'; } catch (e) {}
  hideBox.addEventListener('change', () => { try { localStorage.setItem('hideNI', hideBox.checked ? '1' : '0'); } catch (e) {} apply(); }); }
apply();
"""

STATUS_SCRIPT = """
function setStage(card, s) { [...card.classList].filter(c => c.startsWith('s-')).forEach(c => card.classList.remove(c));
  card.classList.add('s-' + s); }
async function save(card, status, note) {
  const body = {id: card.dataset.id, status, company: card.dataset.company, title: card.dataset.title,
                url: card.dataset.url, deadline: card.dataset.deadline || '', location: card.dataset.location || '',
                fit: card.dataset.fit || ''};
  if (note !== undefined) body.note = note;
  let r;
  try { r = await fetch('/api/status', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                        body: JSON.stringify(body)}); } catch (e) { r = null; }
  if (!r || !r.ok) { alert('Could not save. Is "python3 -m jobagent view" still running in Terminal?'); return false; }
  return true;
}
document.querySelectorAll('.card').forEach(card => card.querySelectorAll('.st[data-s]').forEach(btn => {
  btn.addEventListener('click', async () => {
    const s = btn.classList.contains('on') ? 'reported' : btn.dataset.s;
    if (!await save(card, s)) return;
    card.querySelectorAll('.st[data-s]').forEach(b => b.classList.toggle('on', b.dataset.s === s));
    setStage(card, s);
    const stats = document.querySelectorAll('.stat b');
    if (stats.length > 2) { stats[1].textContent = document.querySelectorAll('.card.s-applied').length;
      stats[2].textContent = document.querySelectorAll('.card.s-interested').length; }
    if (typeof apply === 'function') apply();
  });
}));
document.querySelectorAll('.card select.stage').forEach(sel => sel.addEventListener('change', async () => {
  const card = sel.closest('.card');
  if (await save(card, sel.value)) { setStage(card, sel.value); flash(card);
    if (sel.value === 'interviewing') setTimeout(() => location.reload(), 600); }
}));
document.querySelectorAll('.card button.prep').forEach(b => b.addEventListener('click', async () => {
  const card = b.closest('.card');
  let r; try { r = await fetch('/api/prep', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({id: card.dataset.id, company: card.dataset.company, title: card.dataset.title,
                          url: card.dataset.url})}); } catch (e) { r = null; }
  if (r && r.ok) { b.textContent = 'Prep queued: it arrives on Telegram in ~10 min'; b.disabled = true; }
  else alert('Could not queue it. Is the job page still running?');
}));
document.querySelectorAll('.card button.letter').forEach(b => b.addEventListener('click', async () => {
  const card = b.closest('.card');
  let r; try { r = await fetch('/api/apply', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({id: card.dataset.id, company: card.dataset.company, title: card.dataset.title,
                          url: card.dataset.url})}); } catch (e) { r = null; }
  if (r && r.ok) { b.textContent = '✍ Queued: letter + CV in ~10 min (here and on Telegram)'; b.disabled = true;
    b.classList.add('waiting'); watchLetters(); }
  else alert('Could not queue it. Is the job page still running?');
}));
// While a letter is being written, ask the page server every 20 s; when it's ready, swap in the links and show a banner.
let letterTimer = null;
function watchLetters() { if (!letterTimer) { letterTimer = setInterval(checkLetters, 20000); } }
async function checkLetters() {
  const cards = [...document.querySelectorAll('.card')].filter(c => c.querySelector('.letterbit .waiting'));
  if (!cards.length) { clearInterval(letterTimer); letterTimer = null; return; }
  let st; try { st = await (await fetch('/api/apply_states')).json(); } catch (e) { return; }
  for (const card of cards) {
    const s = st[card.dataset.id];
    if (s && s.queued) continue;
    const ok = !!s;
    if (ok) document.querySelectorAll(`.card[data-id="${CSS.escape(card.dataset.id)}"] .letterbit`).forEach(x => x.innerHTML = s.html);
    else card.querySelector('.letterbit').innerHTML = '<span class="sub">✍ finished without a letter: check Telegram</span>';
    letterBanner(card, ok);
  }
}
function letterBanner(card, ok) {
  let box = document.getElementById('letterbox');
  if (!box) { box = document.createElement('div'); box.id = 'letterbox'; document.body.appendChild(box); }
  const m = document.createElement('div'); m.className = 'lmsg' + (ok ? '' : ' bad');
  m.innerHTML = `<span>${ok ? '✍ Cover letter + CV ready' : '✍ No letter written'}: <b></b></span>
    <a href="#">Show</a> <button aria-label="Dismiss">✕</button>`;
  m.querySelector('b').textContent = `${card.dataset.company} · ${card.dataset.title}`;
  m.querySelector('a').onclick = e => { e.preventDefault(); card.scrollIntoView({behavior: 'smooth', block: 'center'}); flash(card); };
  m.querySelector('button').onclick = () => { m.remove(); if (!box.children.length) document.title = document.title.replace(/^\(✍\) /, ''); };
  box.appendChild(m);
  if (!document.title.startsWith('(✍) ')) document.title = '(✍) ' + document.title;
}
if (document.querySelector('.letterbit .waiting')) watchLetters();
document.querySelectorAll('.card button.savenote').forEach(b => b.addEventListener('click', async () => {
  const card = b.closest('.card');
  if (await save(card, card.querySelector('select.stage').value, card.querySelector('textarea.note').value)) flash(card);
}));
function flash(card) { const s = card.querySelector('.saved'); if (s) { s.hidden = false; setTimeout(() => s.hidden = true, 1500); } }
"""

STAGE_LABELS = (("interested", "★ Interested (not applied)"), ("applied", "✓ Applied"),
                ("interviewing", "💬 Interviewing"), ("offer", "🎉 Offer"), ("rejected", "✕ Rejected"),
                ("reported", "Remove from tracker"))


def applications_html(jobs: dict, reminders: list[str] | None = None, preps: dict | None = None,
                      calendar_url: str = "", letters: dict | None = None) -> str:
    """'My applications' as a board: one column per stage. Drag a card to another column to change its stage;
    click a card for the stage picker, interview prep, cover letter and notes.
    preps: job id -> "ready" or "queued" (interview prep packs)."""
    esc = html.escape
    preps = preps or {}
    order = ("interested", "applied", "interviewing", "offer", "rejected")
    labels = {"interested": "Interested", "applied": "Applied", "interviewing": "Interviewing", "offer": "Offer",
              "rejected": "Rejected"}
    empty = {"interested": "Star a job to save it here.", "applied": "Mark a job Applied to track it.",
             "interviewing": "Drag a card here when you get an interview.", "offer": "Nothing yet.",
             "rejected": "Nothing here."}
    groups = {k: [] for k in order}
    for jid, j in jobs.items():
        if j.get("status") in groups:
            groups[j["status"]].append((jid, j))
    today = date.today()
    cols = []
    for key in order:
        items = sorted(groups[key], key=lambda x: x[1].get("status_date", ""), reverse=True)
        cards = []
        for jid, j in items:
            opts = "".join(f'<option value="{k}"{" selected" if k == key else ""}>{lab}</option>' for k, lab in STAGE_LABELS)
            try:
                ago = (today - date.fromisoformat(str(j.get("status_date", ""))[:10])).days
            except ValueError:
                ago = None
            tags = []
            if ago is not None:
                tags.append(f'<span class="tag">{"today" if ago == 0 else f"{ago}d ago"}</span>')
            if key == "applied" and ago is not None and ago >= 14:
                tags.append(f'<span class="tag warn">No reply in {ago}d: follow up</span>')
            days = _deadline_days(j.get("deadline") or "")
            if days is not None and key in ("interested", "applied") and days >= 0:
                tags.append(f'<span class="tag {"bad" if days <= 14 else ""}">Closes in {days}d</span>')
            if j.get("note"):
                tags.append('<span class="tag">📝 note</span>')
            history = " → ".join(f"{h[1]} {h[0]}" for h in j.get("history", [])[-4:])
            cards.append(f"""<article class="card s-{key}" draggable="true" data-id="{esc(jid)}" data-company="{esc(j.get('company', ''))}"
 data-title="{esc(j.get('title', ''))}" data-url="{esc(j.get('url', ''))}" data-deadline="{esc(j.get('deadline', ''))}">
  <button class="bhead" aria-expanded="false">{_logo(j.get('company', ''), j.get('url', ''))}<b>{esc(j.get('title', ''))}</b><span>{esc(j.get('company', ''))}</span></button>
  <div class="tags">{''.join(tags)}</div>
  <div class="more">
    {f'<p class="hist">{esc(history)}</p>' if history else ''}
    <div class="actions"><select class="stage" aria-label="Stage">{opts}</select>
      <a class="st" href="{esc(j.get('url', ''))}" target="_blank" rel="noopener">Posting ↗</a>
      {_prep_bit(jid, key, preps)}{_letter_bit((letters or {}).get(jid))}</div>
    <textarea class="note" placeholder="Notes: who you spoke to, next step, dates…">{esc(j.get('note', ''))}</textarea>
    <button class="st savenote">Save note</button><span class="saved" hidden>Saved ✓</span>
  </div>
</article>""")
        cols.append(f'<section class="col" data-stage="{key}"><h3>{labels[key]} <span class="n">{len(items)}</span></h3>'
                    f'<div class="drop">{"".join(cards)}<p class="cempty">{empty[key]}</p></div></section>')
    cal = (f'<p class="sub calnote">📅 Closing dates in your phone’s calendar: <a href="{esc(calendar_url)}">'
           f'subscribe to the deadlines calendar</a> (or send /calendar to the bot).</p>') if calendar_url else ""
    inner = cal + f'<div class="board">{"".join(cols)}</div>'
    return _page("My applications", "drag a card to change its stage", "/applied", inner, True,
                 reminders=reminders, script=STATUS_SCRIPT + BOARD_SCRIPT)


def _prep_bit(jid: str, stage: str, preps: dict) -> str:
    esc = html.escape
    st = preps.get(jid)
    if st == "ready":
        return f' <a class="st" href="/prep?id={urllib.parse.quote(jid)}">🎤 Interview prep</a>'
    if st == "queued":
        return ' <span class="sub">🎤 prep being written…</span>'
    if stage in ("interviewing", "applied"):
        return ' <button class="st prep">🎤 Write interview prep</button>'
    return ""


def md_html(md: str, title: str) -> str:
    """Tiny Markdown → HTML for prep packs (headings, bullets, bold, links, paragraphs)."""
    esc = html.escape
    out, in_list = [], False

    def inline(t: str) -> str:
        t = esc(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
        return re.sub(r'(?<!href=")(https?://[^\s<]+)', r'<a href="\1" target="_blank" rel="noopener">\1</a>', t)
    for line in md.splitlines():
        if line.strip().startswith("<!--"):
            continue
        m = re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)", line)
        if m:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(m.group(1))}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        h = re.match(r"^(#{1,4})\s+(.*)", line)
        if h:
            n = min(len(h.group(1)) + 1, 4)
            out.append(f"<h{n}>{inline(h.group(2))}</h{n}>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    return _page(title, "interview prep", "/applied", '<div class="card prepdoc">' + "".join(out) + "</div>", True)


def stats_html(s: dict) -> str:
    esc = html.escape
    st = s["stages"]
    boxes = "".join(f'<div class="big"><b>{v}</b><span>{lab}</span></div>' for v, lab in (
        (s["applied_total"], "applied"), (s["replied_total"], "replies"), (s["interview_total"], "interviews / offers"),
        (st["offer"], "offers"), (st["rejected"], "rejected"), (st["interested"], "interested, not applied")))
    rate = f'{round(100 * s["interview_total"] / s["applied_total"])}%' if s["applied_total"] else "—"
    tables = []
    for dim, label in (("family", "Role type"), ("region", "Region"), ("source", "Where the job was found")):
        rows = s["by"][dim]
        if not rows:
            continue
        trs = "".join(f"<tr><td>{esc(k)}</td><td>{r['applied']}</td><td>{r['replied']}</td><td>{r['interviews']}</td>"
                      f"<td>{round(100 * r['interviews'] / r['applied']) if r['applied'] else 0}%</td></tr>"
                      for k, r in sorted(rows.items(), key=lambda x: -x[1]["applied"]))
        tables.append(f"<h3>{label}</h3><table><tr><th>{label}</th><th>Applied</th><th>Replies</th><th>Interviews</th>"
                      f"<th>Interview rate</th></tr>{trs}</table>")
    cal = s.get("calibration", {})
    cal_rows = "".join(f"<tr><td>{esc(lab)}</td><td>{cal[k]['n']}</td><td>{cal[k]['avg']}</td></tr>"
                       for k, lab in (("applied", "Applied (any stage)"), ("interested", "Interested"),
                                      ("not_interested", "Not for me")) if cal.get(k, {}).get("n"))
    cal_html = (f"<h3>Do Claude's scores match your choices?</h3><table><tr><th>You marked</th><th>Jobs</th>"
                f"<th>Avg Claude fit (1–5)</th></tr>{cal_rows}</table><p class='sub'>Good scoring: Applied/Interested "
                f"average clearly higher than Not for me. If not, tell Claude what it gets wrong.</p>") if cal_rows else ""
    tables.insert(0, cal_html)
    inner = (f'<div class="grid">{boxes}</div><p class="sub" style="margin-top:14px">Interview rate overall: <b>{rate}</b>. '
             f'Mark replies on the My applications tab to keep this accurate.</p>' + "".join(tables)
             + ("" if tables else '<p class="empty">Mark jobs as Applied to see which kinds of roles reply.</p>'))
    return _page("Stats", "what's working", "/stats", inner, True)


def cv_html(pending: int, has_changes_pdf: bool, pdf_names: list[str], apps: list[dict], msg: str = "",
            images: list[str] | None = None) -> str:
    """CV tab: suggested changes with Accept / Reject, your CV and tailored CVs, application drafts."""
    esc = html.escape
    parts = []
    if msg:
        parts.append(f'<p class="remind">{esc(msg)}</p>')
    if pending:
        imgs = "".join(f'<img src="/file?p={esc(i)}" alt="CV changes" style="width:100%;border:1px solid var(--line);'
                       f'border-radius:12px;background:#fff;margin-bottom:10px">' for i in (images or []))
        viewer = ((imgs or "") + '<p class="sub"><a href="/file?p=cv/build/cv-changes.pdf" target="_blank">Open the PDF ↗</a></p>') \
            if has_changes_pdf else \
                 '<p class="sub">The changes PDF couldn\'t be built (LaTeX missing?). Text diff: <a href="/cv/diff">open</a>.</p>'
        parts.append(f"""<h3>Suggested changes to your CV ({pending} lines)</h3>
<p class="sub">Red = removed, blue = added. Nothing changes until you press Accept.</p>
<div class="actions" style="margin-left:0">
 <button class="apply" style="border:0;cursor:pointer" onclick="cvAct('accept')">✓ Accept changes</button>
 <button class="st" onclick="cvAct('reject')">✕ Reject</button></div>
<div style="margin-top:12px">{viewer}</div>""")
    else:
        parts.append('<h3>Suggested changes</h3><p class="empty">No suggested CV changes waiting.</p>')
    main = [n for n in pdf_names if n == "cv"]
    tailored = [n for n in pdf_names if n != "cv"]
    links = "".join(f'<li><a href="/file?p=cv/build/{esc(n)}.pdf" target="_blank">{esc(n)}.pdf</a></li>' for n in main + tailored)
    parts.append(f"<h3>Your CVs ({len(pdf_names)})</h3>" + (f'<ul class="older">{links}</ul>' if links else
                 '<p class="empty">No PDFs yet. <button class="st" onclick="cvAct(\'build\')">Build them</button></p>'))
    app_cards = []
    for a in apps:
        letter = (f'<a class="apply" href="/file?p=applications/{esc(a["name"])}/cover_letter.pdf" target="_blank">'
                  f'Cover letter PDF ↗</a>') if a["letter"] else '<span class="tag warn">no cover letter PDF</span>'
        app_cards.append(f"""<article class="card"><div class="top-line"><div class="head"><h2>{esc(a['name'])}</h2>
<div class="meta">applications/{esc(a['name'])}/</div></div>{letter}</div>
{f'<details><summary>Answers to the form</summary><pre style="white-space:pre-wrap">{esc(a["answers"])}</pre></details>' if a['answers'] else ''}
{f'<details><summary>Checklist</summary><pre style="white-space:pre-wrap">{esc(a["checklist"])}</pre></details>' if a['checklist'] else ''}
</article>""")
    parts.append(f"<h3>Application drafts ({len(apps)})</h3>" + ("".join(app_cards) or
                 '<p class="empty">None yet. In Claude (or Telegram) use /apply &lt;company&gt;.</p>'))
    script = """
async function cvAct(what) {
  if (what === 'reject' && !confirm('Throw the suggested CV changes away?')) return;
  if (what === 'accept' && !confirm('Apply the suggested changes to your CV?')) return;
  document.body.style.cursor = 'wait';
  const r = await fetch('/api/cv/' + what, {method: 'POST'});
  const t = await r.text(); location.href = '/cv?msg=' + encodeURIComponent(t);
}"""
    return _page("CV", "your CV, tailored CVs, cover letters", "/cv", "".join(parts), True, script=script)
