"""Company logos for the job page. The first time a company's logo is asked for, find its website by name
(Clearbit's free company search, or the posting's own site), take the site's apple-touch-icon or else Google's favicon, and keep it in
data/logos/. Misses are remembered for 30 days so the page falls back to coloured initials without re-asking.
Domain order: data/logos/domains.json, KNOWN, the posting's own site, then the name search.
ponytail: the name search needs an exact name match, so some companies get initials instead of a logo."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (job-page logo fetcher)"}
MISS_TTL = 30 * 86400
# hosts that belong to job boards / ATSs, not to the company: never use them as the company's site
NOT_COMPANY = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com", "recruitee.com",
               "teamtailor.com", "personio.", "myworkdayjobs.com", "workday.com", "freehire.me", "linkedin.com",
               "indeed.", "welcometothejungle.com", "gradireland.com", "targetjobs.co.uk", "builtin", "everythingquant.com",
               "gradcracker.com", "brightnetwork.co.uk", "jobs.co.uk", "jobleads.com", "glassdoor.", "ycombinator.com",
               "workatastartup.com", "eures", "europa.eu", "dayforcehcm.com", "icims.com", "taleo.net", "successfactors",
               "jobvite.com", "bamboohr.com", "join.com", "breezy.hr", "pinpointhq.com", "avature.net", "huntr", "simplify.jobs")
# names the company search gets wrong or doesn't know; add your own in data/logos/domains.json {"Company": "domain"}
KNOWN = {"mistralai": "mistral.ai", "googledeepmind": "deepmind.google", "deepmind": "deepmind.google", "imc": "imc.com",
         "imctrading": "imc.com", "gresearch": "gresearch.com", "xtxmarkets": "xtxmarkets.com"}
_lock = threading.Lock()


def _dir(root: Path) -> Path:
    d = root / "data" / "logos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = s.replace(".", "")                                   # "S.A." -> "sa", so the suffix rule catches it
    s = re.sub(r"\b(ltd|limited|inc|llc|plc|gmbh|sas|sa|ag|bv|group|holdings?|the)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def _get(url: str, limit: int = 400_000) -> bytes | None:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=6) as r:
            return r.read(limit) if r.status == 200 else None
    except Exception:
        return None


def png_width(b: bytes | None) -> int:
    if not b or b[:8] != b"\x89PNG\r\n\x1a\n" or len(b) < 24:
        return 0
    return int.from_bytes(b[16:20], "big")


def find_domain(company: str) -> str | None:
    """The website of the company with exactly this name (after normalising), or None."""
    raw = _get("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + urllib.parse.quote(company))
    try:
        hits = json.loads(raw or b"[]")
    except ValueError:
        return None
    want = norm(company)
    for h in hits:
        if want and norm(h.get("name", "")) == want and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", h.get("domain", "")):
            return h["domain"]
    return None


def fetch_icon(domain: str) -> bytes | None:
    """The sharpest PNG icon we can get for the domain, at least 48 px wide (smaller looks blurry on a card)."""
    best = None
    for url in (f"https://{domain}/apple-touch-icon.png",
                f"https://www.google.com/s2/favicons?domain={domain}&sz=256"):
        b = _get(url)
        if png_width(b) >= 48 and (best is None or png_width(b) > png_width(best)):
            best = b
        if png_width(best) >= 120:
            break
    return best


def site_of(url: str) -> str | None:
    """The company's own domain from a posting URL (careers.acme.com -> acme.com), or None for job boards
    and for anything that doesn't resolve to a public address."""
    host = (urllib.parse.urlparse(url or "").hostname or "").lower()
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host) or any(x in host for x in NOT_COMPANY):
        return None
    parts = host.split(".")
    keep = 3 if len(parts) >= 3 and parts[-2] in ("co", "com", "ac", "org", "gov") and len(parts[-1]) == 2 else 2
    domain = ".".join(parts[-keep:])
    try:
        ips = {a[4][0] for a in socket.getaddrinfo(domain, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        return None
    return domain if ips and all(ipaddress.ip_address(i.split("%")[0]).is_global for i in ips) else None


def logo(root: Path, company: str, url: str = "") -> Path | None:
    """Path to the cached logo for this company, fetching it the first time. None if there isn't one.
    url: the job posting, used for the company's own site when it isn't on a job board."""
    key = norm(company)[:60]
    if not key:
        return None
    d = _dir(root)
    idx_path = d / "index.json"
    with _lock:
        try:
            idx = json.loads(idx_path.read_text())
        except (OSError, ValueError):
            idx = {}
        hit = idx.get(key)
    if hit and hit.get("file") and (d / hit["file"]).exists():
        return d / hit["file"]
    if hit and not hit.get("file") and time.time() - hit.get("t", 0) < MISS_TTL:
        return None
    try:
        own = {norm(k): v for k, v in json.loads((d / "domains.json").read_text()).items()}
    except (OSError, ValueError, AttributeError):
        own = {}
    domain = own.get(key) or KNOWN.get(key) or site_of(url) or find_domain(company)
    data = fetch_icon(domain) if domain else None
    entry = {"domain": domain, "file": None, "t": time.time()}
    if data:
        entry["file"] = f"{key}.png"
        (d / entry["file"]).write_bytes(data)
    with _lock:
        try:
            idx = json.loads(idx_path.read_text())
        except (OSError, ValueError):
            idx = {}
        idx[key] = entry
        idx_path.write_text(json.dumps(idx, indent=1))
    return d / entry["file"] if entry["file"] else None
