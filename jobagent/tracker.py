"""Application tracking: reminders (deadlines, follow-ups) and stats (what gets replies)."""
from __future__ import annotations

import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from .store import SeenStore, fuzzy_key

FOLLOW_UP_DAYS = 14        # nudge if an application has had no update for this long
CLOSING_DAYS = 10          # warn about deadlines this close


def _days_since(iso: str) -> int | None:
    try:
        return (date.today() - date.fromisoformat(iso[:10])).days
    except (TypeError, ValueError):
        return None


SHEET = Path.home() / "Documents/Job Applications Tracker.xlsx"   # Excel copy saved by the Gmail tracker task
SHEET_STATUS = {"No reply yet": "applied", "In progress": "interviewing", "Interview": "interviewing",
                "Offer": "offer", "Rejected": "rejected"}
RANK = {"applied": 1, "interviewing": 2, "offer": 3, "rejected": 3}


def read_sheet(path: Path) -> list[dict]:
    """Rows from 7 down as {column letter: text}. Stdlib only: an xlsx is a zip of XML."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = ["".join(t.text or "" for t in si.iterfind(".//m:t", ns))
                  for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iterfind("m:si", ns)]
        rows = []
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iterfind(".//m:row", ns):
            if int(row.get("r")) < 7:
                continue
            cells = {}
            for c in row.iterfind("m:c", ns):
                v = c.findtext("m:v", "", ns)
                if c.get("t") == "s":
                    v = shared[int(v)]
                cells[c.get("r").rstrip("0123456789")] = v.strip()
            rows.append(cells)
    return rows


def _iso(v: str) -> str:
    """A sheet date: text YYYY-MM-DD or an Excel day number. '' if neither."""
    try:
        return (date(1899, 12, 30) + timedelta(days=int(float(v)))).isoformat()
    except (ValueError, OverflowError):
        try:
            return date.fromisoformat(v[:10]).isoformat()
        except ValueError:
            return ""


def sync_sheet(store: SeenStore, path: Path = SHEET) -> int:
    """Copy application statuses from the tracker sheet into the store. Only reads the sheet,
    and only ever moves a status forward. Returns how many jobs changed."""
    rows = [r for r in read_sheet(path) if r.get("A") and r.get("F") in SHEET_STATUS]
    jobs = store.data["jobs"]
    changed = 0
    for r in rows:
        company, title, status = r["A"], r.get("B", ""), SHEET_STATUS[r["F"]]
        key = fuzzy_key(company, title)
        co = key.split("::")[0]
        ids = [i for i, j in jobs.items() if fuzzy_key(j["company"], j["title"]) == key]
        if not ids:
            # emails often name the role differently: match on company if there's only one candidate each side
            mine = [i for i, j in jobs.items() if j.get("status") in SeenStore.APPLIED
                    and fuzzy_key(j["company"], j["title"]).startswith(co + "::")]
            if len(mine) == 1 and sum(fuzzy_key(x["A"], "").startswith(co + "::") for x in rows) == 1:
                ids = mine
        applied, replied = _iso(r.get("C", "")), _iso(r.get("E", ""))
        # the same job can be stored twice (two sources): update every copy
        for i in ids or [f"sheet:{key}"]:
            if i in jobs and RANK.get(jobs[i].get("status"), 0) >= RANK[status]:
                continue
            store.set_status(i, status, company, title)
            if applied:
                jobs[i]["applied_date"] = applied
            jobs[i]["status_date"] = replied or applied or jobs[i]["status_date"]
            changed += 1
    return changed


def sync_and_save(store: SeenStore) -> None:
    if not SHEET.exists():
        return
    try:
        n = sync_sheet(store)
    except Exception as e:   # a locked or odd file must never stop the job search
        print(f"  couldn't read the application tracker: {e}")
        return
    if n:
        store.save()
        print(f"  application tracker: updated {n} job statuses")


def dated_reminders(path: Path, today: date | None = None) -> list[str]:
    """Your own reminders from config/reminders.toml: shown every day from `from` until `until` (inclusive)."""
    if not path.exists():
        return []
    import tomllib
    today = today or date.today()
    out = []
    for r in tomllib.loads(path.read_text()).get("reminder", []):
        start, end = date.fromisoformat(str(r["from"])), date.fromisoformat(str(r.get("until", r["from"])))
        if start <= today <= end:
            out.append(f"Reminder: {r['text']}")
    return out


def reminders(store: SeenStore) -> list[str]:
    from .report import _deadline_days
    out = dated_reminders(store.path.parent / "config/reminders.toml")
    for j in store.data["jobs"].values():
        st = j.get("status", "reported")
        days = _deadline_days(j.get("deadline", "") or "")
        name = f"{j.get('company', '')}: {j.get('title', '')}"
        if st in ("reported", "interested") and days is not None and 0 <= days <= CLOSING_DAYS:
            when = "today" if days == 0 else f"in {days} day{'s' if days != 1 else ''}"
            out.append(f"Closes {when}: {name}" + (" (you marked it Interested)" if st == "interested" else ""))
        if st == "applied":
            since = _days_since(j.get("status_date", ""))
            if since is not None and since >= FOLLOW_UP_DAYS:
                out.append(f"No reply for {since} days: {name}. Follow up or mark it Rejected.")
        if st == "interviewing":
            since = _days_since(j.get("status_date", ""))
            if since is not None and since >= FOLLOW_UP_DAYS:
                out.append(f"Interview stage for {since} days with no update: {name}.")
    order = {"Closes": 0, "Reminder:": 1, "No reply": 2, "Interview": 3}
    return sorted(out, key=lambda s: order.get(s.split(" ")[0], 3))


def stats(store: SeenStore) -> dict:
    """Counts by stage, plus reply rate by role family, region and source."""
    stages = {k: 0 for k in ("interested", "applied", "interviewing", "offer", "rejected", "not_interested")}
    by = {"family": {}, "region": {}, "source": {}}
    for j in store.data["jobs"].values():
        st = j.get("status", "reported")
        if st in stages:
            stages[st] += 1
        if st not in SeenStore.APPLIED:
            continue
        replied = st in ("interviewing", "offer", "rejected")
        positive = st in ("interviewing", "offer")
        keys = {"family": (j.get("families") or ["unknown"])[0], "region": j.get("region") or "unknown",
                "source": j.get("source") or "unknown"}
        for dim, key in keys.items():
            row = by[dim].setdefault(key, {"applied": 0, "replied": 0, "interviews": 0})
            row["applied"] += 1
            row["replied"] += replied
            row["interviews"] += positive
    cal = {"applied": [], "interested": [], "not_interested": []}
    for j in store.data["jobs"].values():
        st = j.get("status", "reported")
        key = "applied" if st in SeenStore.APPLIED else st
        if key in cal and isinstance(j.get("fit"), int):
            cal[key].append(j["fit"])
    calibration = {k: {"n": len(v), "avg": round(sum(v) / len(v), 1) if v else None} for k, v in cal.items()}
    applied_total = sum(stages[s] for s in SeenStore.APPLIED)
    replied_total = stages["interviewing"] + stages["offer"] + stages["rejected"]
    return {"stages": stages, "applied_total": applied_total, "replied_total": replied_total,
            "interview_total": stages["interviewing"] + stages["offer"], "by": by, "calibration": calibration}


def stats_text(s: dict) -> str:
    st = s["stages"]
    lines = [f"Applied: {s['applied_total']} · replies: {s['replied_total']} · interviews/offers: "
             f"{s['interview_total']} · offers: {st['offer']} · rejected: {st['rejected']} · "
             f"interested (not applied): {st['interested']}"]
    cal = s.get("calibration", {})
    if any(v["n"] for v in cal.values()):
        lines.append("\nClaude's average fit for jobs you marked: " + ", ".join(
            f"{k.replace('_', ' ')} {v['avg']} ({v['n']})" for k, v in cal.items() if v["n"]))
    for dim, label in (("family", "role type"), ("region", "region"), ("source", "where found")):
        rows = s["by"][dim]
        if not rows:
            continue
        lines.append(f"\nBy {label}:")
        for k, r in sorted(rows.items(), key=lambda x: -x[1]["applied"]):
            rate = f"{round(100 * r['interviews'] / r['applied'])}% interviews" if r["applied"] else ""
            lines.append(f"  {k:<16} applied {r['applied']:>3} · replies {r['replied']:>3} · {rate}")
    return "\n".join(lines)
