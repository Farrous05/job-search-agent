"""Email outreach: Claude finds a PUBLISHED contact email for a company you'd like to work at and drafts a short
email; nothing is sent until you confirm it (Telegram button or `findjobs outreach` in Terminal).

Files (all local, never pushed):
  data/outreach.json     the drafts and what was sent (status draft / sent / skipped / failed)
  config/email.json      your Gmail address + app password (set up with `python3 -m jobagent email-setup`)

Rules enforced here, whatever a draft says:
  - an email address is only used if Claude recorded the public page it was published on (no guessed addresses)
  - at most [outreach].max_per_day emails a day, and one email per company per [outreach].company_gap_days
  - a draft is sent at most once
"""
from __future__ import annotations

import json
import re
import smtplib
import ssl
import threading
import uuid
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

EMAIL_RX = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_lock = threading.Lock()


def path(root: Path) -> Path:
    return root / "data" / "outreach.json"


def load(root: Path) -> list[dict]:
    try:
        return json.loads(path(root).read_text())
    except (OSError, json.JSONDecodeError):
        return []


def save(root: Path, items: list[dict]) -> None:
    path(root).parent.mkdir(exist_ok=True)
    path(root).write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n")


def settings(cfg: dict) -> dict:
    o = cfg.get("outreach", {})
    return {"max_per_day": int(o.get("max_per_day", 8)), "company_gap_days": int(o.get("company_gap_days", 30)),
            "attach_cv": bool(o.get("attach_cv", True))}


def _company_key(c: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (c or "").lower())


def recently_contacted(items: list[dict], company: str, days: int) -> bool:
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    k = _company_key(company)
    return any(_company_key(i["company"]) == k and i["status"] == "sent" and i.get("sent_at", "")[:10] >= cutoff
               for i in items)


def add(root: Path, new: list[dict], cfg: dict) -> tuple[int, list[str]]:
    """Adds Claude's drafts after checking them. Returns (added, problems)."""
    s = settings(cfg)
    with _lock:
        items = load(root)
        added, problems = 0, []
        for n in new:
            email = str(n.get("email", "")).strip()
            company = str(n.get("company", "")).strip()
            linkedin_only = not email and n.get("linkedin_note") and str(n.get("linkedin_url", "")).startswith("http")
            if not company or (not linkedin_only and not EMAIL_RX.match(email)):
                problems.append(f"{company or '?'}: missing company, or invalid email '{email}' and no LinkedIn note")
                continue
            if not linkedin_only and not str(n.get("email_source", "")).startswith("http"):
                problems.append(f"{company}: no public page recorded for {email} (guessed addresses aren't allowed)")
                continue
            if not linkedin_only and (not n.get("subject") or not n.get("body")):
                problems.append(f"{company}: subject or body missing")
                continue
            if any(email and i["email"].lower() == email.lower() and i["status"] in ("draft", "sent") for i in items):
                problems.append(f"{company}: {email} already has a draft or was emailed")
                continue
            if recently_contacted(items, company, s["company_gap_days"]):
                problems.append(f"{company}: already emailed in the last {s['company_gap_days']} days")
                continue
            items.append({
                "id": uuid.uuid4().hex[:8], "company": company, "role": str(n.get("role", ""))[:200],
                "job_id": str(n.get("job_id", "")), "job_url": str(n.get("job_url", "")),
                "contact_name": str(n.get("contact_name", ""))[:120], "contact_role": str(n.get("contact_role", ""))[:160],
                "email": email, "email_source": str(n.get("email_source", ""))[:500],
                "subject": str(n.get("subject", ""))[:200], "body": str(n.get("body", ""))[:4000],
                "channel": "linkedin" if linkedin_only else "email",
                "linkedin_url": str(n.get("linkedin_url", ""))[:300], "linkedin_note": str(n.get("linkedin_note", ""))[:300],
                "status": "draft", "created": datetime.now().isoformat(timespec="seconds")})
            added += 1
        save(root, items)
    return added, problems


def drafts(root: Path) -> list[dict]:
    return [i for i in load(root) if i["status"] == "draft"]


def get(root: Path, item_id: str) -> dict | None:
    return next((i for i in load(root) if i["id"] == item_id), None)


def update(root: Path, item_id: str, **changes) -> dict | None:
    with _lock:
        items = load(root)
        for i in items:
            if i["id"] == item_id:
                i.update(changes)
                save(root, items)
                return i
    return None


def sent_today(items: list[dict]) -> int:
    today = date.today().isoformat()
    return sum(1 for i in items if i["status"] == "sent" and i.get("sent_at", "")[:10] == today)


# ----------------------------------------------------------------------------------------- email account
def email_file(root: Path) -> Path:
    return root / "config" / "email.json"


def account(root: Path) -> dict | None:
    try:
        a = json.loads(email_file(root).read_text())
        return a if a.get("address") and a.get("app_password") else None
    except (OSError, json.JSONDecodeError):
        return None


def setup(root: Path, address: str, app_password: str, name: str) -> str:
    pw = app_password.replace(" ", "").strip()
    if len(pw) != 16:
        return (f"The app password should be 16 letters; I got {len(pw)}. Copy it again from "
                "https://myaccount.google.com/apppasswords (paste works even though nothing shows).")
    a = {"address": address.strip(), "app_password": pw, "name": name.strip(), "smtp": "smtp.gmail.com", "port": 465}
    try:
        server, port = _connect(a)
        server.quit()
    except smtplib.SMTPAuthenticationError:
        return ("Gmail refused the login: the address or app password is wrong. Make a new app password at "
                "https://myaccount.google.com/apppasswords and try again (use the app password, not your normal one).")
    except ssl.SSLCertVerificationError:
        return ("Python can't check Gmail's certificate. Fix (once): open Finder → Applications → your Python 3.x "
                "folder → double-click 'Install Certificates.command', then try again.")
    except (smtplib.SMTPException, OSError) as e:
        return (f"Couldn't reach Gmail's mail server on port 465 or 587 ({e}). Your network is probably blocking "
                "email sending (common on university Wi-Fi like eduroam, VPNs or antivirus 'email protection'). "
                "Try again on another network (e.g. your phone's hotspot) or with the VPN off.")
    a["port"] = port
    email_file(root).write_text(json.dumps(a) + "\n")
    try:
        email_file(root).chmod(0o600)
    except OSError:
        pass
    return f"Saved. Gmail login works (port {port})."


def _open(a: dict, port: int) -> smtplib.SMTP:
    host = a.get("smtp", "smtp.gmail.com")
    ctx = ssl.create_default_context()
    if port == 465:
        s = smtplib.SMTP_SSL(host, 465, context=ctx, timeout=30)
    else:
        s = smtplib.SMTP(host, port, timeout=30)
        s.ehlo()
        s.starttls(context=ctx)
        s.ehlo()
    s.login(a["address"], a["app_password"])
    return s


def _connect(a: dict) -> tuple[smtplib.SMTP, int]:
    """Tries the saved port first, then the other Gmail port (465 SSL / 587 STARTTLS). A wrong password
    isn't retried."""
    first = int(a.get("port", 465))
    last = None
    for port in (first, 587 if first == 465 else 465):
        try:
            return _open(a, port), port
        except (smtplib.SMTPAuthenticationError, ssl.SSLCertVerificationError):
            raise
        except (smtplib.SMTPException, OSError) as e:
            last = e
    raise last


def _smtp_login(a: dict) -> smtplib.SMTP:
    return _connect(a)[0]


def cv_for(root: Path, company: str) -> Path | None:
    build = root / "cv" / "build"
    k = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    tailored = sorted(build.glob(f"{k}*.pdf")) if k else []
    if tailored:
        return tailored[0]
    main = build / "cv.pdf"
    return main if main.exists() else None


def build_message(root: Path, item: dict, acct: dict, attach_cv: bool = True) -> tuple[EmailMessage, Path | None]:
    m = EmailMessage()
    m["From"] = f"{acct.get('name', '')} <{acct['address']}>" if acct.get("name") else acct["address"]
    m["To"] = item["email"]
    m["Subject"] = item["subject"]
    m.set_content(item["body"])
    cv = cv_for(root, item["company"]) if attach_cv else None
    if cv:
        name = (acct.get("name") or "CV").replace(" ", "_") + "_CV.pdf"
        m.add_attachment(cv.read_bytes(), maintype="application", subtype="pdf", filename=name)
    return m, cv


def send(root: Path, item_id: str, cfg: dict, _smtp=None) -> str:
    """Sends one confirmed draft. Returns a one-line result for Telegram / Terminal."""
    s = settings(cfg)
    first = get(root, item_id)
    if first and first["status"] == "draft" and not first.get("email"):
        return "This one is a LinkedIn note: send it yourself from the profile link, then tap ✓ I sent it."
    acct = account(root)
    if not acct:
        return "Email isn't set up yet: run  python3 -m jobagent email-setup  on the Mac."
    with _lock:
        items = load(root)
        item = next((i for i in items if i["id"] == item_id), None)
        if not item:
            return "That draft doesn't exist any more."
        if item["status"] != "draft":
            return f"Not sent: this draft is already {item['status']}."
        if not item.get("email"):
            return "This one is a LinkedIn note: send it yourself from the profile link, then tap ✓ I sent it."
        if sent_today(items) >= s["max_per_day"]:
            return f"Not sent: daily limit of {s['max_per_day']} emails reached. It stays in your drafts for tomorrow."
        if recently_contacted(items, item["company"], s["company_gap_days"]):
            return f"Not sent: you emailed {item['company']} in the last {s['company_gap_days']} days."
        item["status"] = "sending"
        save(root, items)
    try:
        msg, cv = build_message(root, item, acct, s["attach_cv"])
        server = _smtp or _smtp_login(acct)
        server.send_message(msg)
        if _smtp is None:
            server.quit()
    except (smtplib.SMTPException, OSError) as e:
        update(root, item_id, status="draft", error=str(e)[:300])
        return f"Couldn't send to {item['email']}: {e}"
    update(root, item_id, status="sent", sent_at=datetime.now().isoformat(timespec="seconds"),
           cv=cv.name if cv else "", error="")
    return f"✉ Sent to {item['contact_name'] or item['email']} ({item['company']})" + (f" with {cv.name}" if cv else "")


def mark_sent(root: Path, item_id: str) -> str:
    i = update(root, item_id, status="sent", sent_at=datetime.now().isoformat(timespec="seconds"), by_hand=True)
    return f"✓ Marked as sent: {i['company']}" if i else "That draft is gone."


def preview(item: dict, html: bool = False) -> str:
    import html as h
    e = h.escape if html else (lambda x: x)
    who = " · ".join(x for x in (item.get("contact_name"), item.get("contact_role")) if x)
    if not item.get("email"):
        b = (lambda x: f"<b>{x}</b>") if html else (lambda x: x)
        return "\n".join([b(e(item["company"])) + (f" · {e(item['role'])}" if item.get("role") else ""),
                          f"LinkedIn only (no published email): {e(who or 'contact')}",
                          e(item.get("linkedin_url", "")), "", f"Note to paste ({len(item.get('linkedin_note', ''))} chars):",
                          e(item.get("linkedin_note", ""))])
    lines = [f"{'<b>' if html else ''}{e(item['company'])}{'</b>' if html else ''}"
             + (f" · {e(item['role'])}" if item.get("role") else ""),
             f"To: {e(item['email'])}" + (f" ({e(who)})" if who else ""),
             f"Found on: {e(item['email_source'])}",
             f"Subject: {e(item['subject'])}", "", e(item["body"])]
    if item.get("linkedin_note"):
        lines += ["", f"LinkedIn note (you send it): {e(item['linkedin_note'])}"
                  + (f"\n{e(item['linkedin_url'])}" if item.get("linkedin_url") else "")]
    return "\n".join(lines)


def find_prompt(root: Path, extra: str = "") -> str:
    body = (root / ".claude" / "commands" / "outreach.md").read_text()
    parts = body.split("---", 2)
    return (parts[2] if len(parts) == 3 else body).replace("$ARGUMENTS", extra or "")
