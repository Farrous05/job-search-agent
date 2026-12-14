"""Interview prep packs: queued when you mark a job Interviewing (job page or bot); the Telegram bot runs
Claude's /prep for each queued job and sends you the pack. Files: applications/<folder>/interview_prep.md.
The same queue carries cover-letter requests (kind "apply", the job page's ✍ button): the bot runs /apply,
which writes applications/<folder>/ and picks or tailors the CV (named in checklist.md)."""
from __future__ import annotations

import json
import time
import re
from pathlib import Path

JOB_LINE = re.compile(r"<!--\s*job:\s*(.+?)\s*-->")
CV_PDF = re.compile(r"cv/build/[\w.\-]+\.pdf")


def queue_path(root: Path) -> Path:
    return root / "data" / "prep_queue.json"


def _load(root: Path) -> list[dict]:
    try:
        return json.loads(queue_path(root).read_text())
    except (OSError, json.JSONDecodeError):
        return []


def _save(root: Path, q: list[dict]) -> None:
    queue_path(root).parent.mkdir(exist_ok=True)
    queue_path(root).write_text(json.dumps(q, indent=1) + "\n")


def queued(root: Path, kind: str = "prep") -> list[dict]:
    return [q for q in _load(root) if q.get("kind", "prep") == kind]


def enqueue(root: Path, job_id: str, company: str, title: str, url: str = "", kind: str = "prep") -> bool:
    """Adds a job to the queue unless it's already queued or already done (prep pack / application draft)."""
    done = find(root, job_id, company) if kind == "prep" else job_id in letters(root)
    if done or any(q["id"] == job_id for q in queued(root, kind)):
        return False
    _save(root, _load(root) + [{"id": job_id, "company": company, "title": title, "url": url, "kind": kind}])
    return True


def pop(root: Path, kind: str = "prep") -> dict | None:
    """Takes the next job to work on. It stays in the queue marked running (so the job page keeps showing
    "being written") until done() is called. A run older than 2 h (bot crashed) is taken again."""
    q = _load(root)
    now = time.time()
    i = next((i for i, x in enumerate(q) if x.get("kind", "prep") == kind
              and now - x.get("started", 0) > 7200), None)
    if i is None:
        return None
    q[i]["started"] = now
    _save(root, q)
    return q[i]


def done(root: Path, job_id: str, kind: str = "prep") -> None:
    _save(root, [x for x in _load(root) if not (x["id"] == job_id and x.get("kind", "prep") == kind)])


def _marked(root: Path, fname: str) -> dict[str, Path]:
    """job id -> applications/*/<fname> (from the file's first-line <!-- job: id --> marker)."""
    out = {}
    for f in sorted((root / "applications").glob(f"*/{fname}")):
        m = JOB_LINE.search(f.read_text(errors="replace")[:300])
        out[m.group(1) if m else f.parent.name] = f
    return out


def packs(root: Path) -> dict[str, Path]:
    return _marked(root, "interview_prep.md")


def letters(root: Path) -> dict[str, dict]:
    """job id -> {"dir": "applications/<folder>", "letter": bool, "cv": "cv/build/<name>.pdf" or ""}
    for application drafts written by /apply (marker on checklist.md's first line)."""
    out = {}
    for jid, f in _marked(root, "checklist.md").items():
        m = CV_PDF.search(f.read_text(errors="replace"))
        out[jid] = {"dir": f"applications/{f.parent.name}", "letter": (f.parent / "cover_letter.pdf").exists(),
                    "cv": m.group(0) if m and (root / m.group(0)).exists() else ""}
    return out


def apply_states(root: Path) -> dict:
    """job id -> "queued" or the letters() entry, for the job page's ✍ button."""
    st: dict = {q["id"]: "queued" for q in queued(root, "apply")}
    st.update(letters(root))
    return st


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def find(root: Path, job_id: str = "", company: str = "") -> Path | None:
    p = packs(root)
    if job_id and job_id in p:
        return p[job_id]
    c = _slug(company)
    if c:
        return next((f for f in p.values() if f.parent.name.startswith(c)), None)
    return None


def prompt(root: Path, job: dict) -> str:
    body = (root / ".claude" / "commands" / "prep.md").read_text()
    parts = body.split("---", 2)
    arg = f"{job['company']}: {job['title']} (job id {job['id']}; {job.get('url', '')})"
    return ((parts[2] if len(parts) == 3 else body).replace("$ARGUMENTS", arg)
            + "\n\nYou're running unattended from my phone: don't ask questions, put them in the file as "
              "[ASK ME: …] and in your final reply.")
