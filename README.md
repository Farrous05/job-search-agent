# job-agent

A job-search agent that runs on your Mac with [Claude Code](https://claude.com/claude-code). Every day it reads
~16,000 postings from company job boards and aggregators, filters them by your level, regions and visa
situation, has Claude score **every** remaining role 1–5 against your CV, and sends the best ones to your phone.
It drafts cover letters, form answers, tailored CVs, interview prep and outreach. **It never applies or sends
anything by itself:** you review and submit.

Works for any field and level: `/onboard` interviews you and writes your profile and CV.

**Get started:** one command on a Mac, see **[HOW_TO_USE.md](HOW_TO_USE.md)**.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/Farrous05/job-search-agent/main/scripts/setup_mac.sh)
```

**How it works**
1. `python3 -m jobagent run --dry-run` fetches ~16,000 jobs: company boards (Greenhouse, Lever, Ashby, Workday,
   SmartRecruiters, Personio, Recruitee, Teamtailor, Workable), boards it found by itself in earlier runs
   (`jobagent boards`), freehire.me (search terms + every role at watch-list firms) and Reed. It applies your filters and writes
   **every** remaining role to `data/runs/<date>/candidates.json`.
2. `/job-run` in Claude Code adds web-search and LinkedIn finds (`jobagent import`), then **Claude scores every
   role 1–5 against your CV** (`jobagent batches` → score files → `jobagent merge-scores`; scores are cached).
   Then it writes the top 15, runs a recall check against known postings, does CV work and outreach drafts.
3. `python3 -m jobagent view` is the job page: Top picks, All matches, My applications (stages and notes), Stats.
4. `/apply <company>` drafts the cover letter and form answers. You submit.
5. `/prep <company>` writes an interview prep pack (also automatic when you mark a job Interviewing).
6. `python3 -m jobagent calendar`: closing dates as a calendar your phone can subscribe to.

```
config/profile.toml      your profile from /onboard (schema: config/profile.example.toml)
config/regions.toml      region presets: place names, hub cities, country codes
config/companies.toml    ATS boards + [[watch]] companies checked by web search
jobagent/                sources, filters, pipeline (score/merge/recall), tracker, job page (stdlib only)
data/runs/DATE/          candidates, scoring batches + scores, matches, recall report (local only)
seen_jobs.json           every job already reported (reruns show only new ones)
shortlist/DATE.md        top 15 per run
outreach/DATE.md         people + draft connection notes (you send them)
cv/cv.tex                master CV (edited only on branch cv-edits, merged by you)
cv/tailored/*.tex        per-role versions; cv/build/ holds PDFs
cv/cv_feedback.md        CV review summary + questions for you
.claude/commands/        /onboard, /job-run, /cv-review, /outreach (email), /linkedin-outreach, /linkedin-jobs, /apply, /prep
config/discovered_boards.json  company boards found automatically (fetched every run)
applications/            drafted cover letters and answers per role
scripts/                 build_cv.sh, run_scheduled.sh, launchd plist
```

## Setup
Step by step, from a fresh Mac: **[HOW_TO_USE.md → Set up once](HOW_TO_USE.md#set-up-once-about-30-minutes-most-of-it-downloads)**.
In short: `scripts/setup_mac.sh` (tools + your private copy) → `/onboard` → `notify-setup --telegram` → `scripts/install_mac.sh`.

## Running it
- **Full agent run** (interactive, about 10–20 min):
  ```bash
  claude --chrome
  ```
  Then type `/job-run`, or `/job-run skip-outreach`.
- **Just the fetcher** (free): `python3 -m jobagent run`
- **Just CV work:** `/cv-review` · **Email outreach:** `findjobs outreach` or `/outreach` in Telegram · **LinkedIn notes:** `/linkedin-outreach`
- **Mark a hand-edited shortlist as seen:** `python3 -m jobagent mark shortlist/<date>.md`
- **Compile CVs and check one page:** `scripts/build_cv.sh`
- **See suggested CV changes (red/blue PDF):** `scripts/cv_diff.sh`

## Scheduling
`scripts/install_mac.sh` installs the daily 08:40 run (Claude mode), the Telegram bot and the always-on job page
as launchd agents. Logs: `data/logs/`. Remove them: `scripts/install_mac.sh --uninstall`.
Outreach is **never** scheduled: LinkedIn browsing stays interactive and supervised.

## CV workflow (you approve everything)
- General edits live on branch **`cv-edits`**. Review them:
  ```bash
  git diff main..cv-edits -- cv/cv.tex
  ```
  Merge only when you're happy:
  ```bash
  git checkout main && git merge cv-edits
  ```
- Tailored versions in `cv/tailored/` start with a `% TAILORING:` comment listing their 2–3 tweaks.
- Claude never invents metrics. Open questions are listed in `cv/cv_feedback.md`.

## Tuning
- `config/profile.toml`: role families (title patterns + weights), regions, work rights, title exclusions,
  max years, company tiers, shortlist size. Easiest: run `/onboard` again.
- `config/companies.toml`: add boards (`[[board]]`) or web-checked companies (`[[watch]]`).
- Mark a job `"status": "applied"` or `"dismissed"` in `seen_jobs.json` to keep your own record.

## License
MIT, see [LICENSE](LICENSE).
