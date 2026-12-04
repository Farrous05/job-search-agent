# How to use it (simple version)

Your folder is `~/code/job-agent`. Every command below starts there: `cd ~/code/job-agent`.

## Set up once (about 30 minutes, most of it downloads)
Do these in order in Terminal on your Mac. Each box is one command: copy it, paste it, press Enter.

**1. Homebrew** (installs the other tools). Skip if `brew --version` already works.
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```
At the end it prints 2 "Next steps" commands: run them too.

**2. Tools:** Python 3.11+, git, GitHub login, PDF tools.
```bash
brew install python git gh poppler
```
**3. LaTeX** for the CV and cover-letter PDFs (big download, about 5 GB):
```bash
brew install --cask mactex-no-gui
```
Then **close Terminal and open a new one** so it finds the new tools.

**4. Log in to GitHub** (so your results are saved automatically). Choose GitHub.com, HTTPS, "Login with a web browser":
```bash
gh auth login
```
```bash
gh auth setup-git
```

**5. Claude Code**, then sign in with your Claude account (no API key):
```bash
curl -fsSL https://claude.ai/install.sh | bash
```
```bash
claude
```
Sign in in the browser it opens, then type `/exit`.

**6. Get the agent** and make it **your own private GitHub copy** (your CV and applications get saved there):
```bash
mkdir -p ~/code && git clone --single-branch -b claude/generic-onboarding https://github.com/Farrous05/job-agent.git ~/code/job-agent && cd ~/code/job-agent
```
```bash
git branch -m main && git remote remove origin && gh repo create job-agent --private --source . --push
```
Check it works (should end with `OK`):
```bash
python3 -m unittest discover tests
```

**6b. Set it up for you** (about 15 minutes). Have your CV file ready (PDF, Word, LaTeX or text):
```bash
claude
```
Then type `/onboard`. Claude asks about your CV, the jobs you want, where you can work, your visa situation,
and companies you like. It writes `config/profile.toml` and `cv/cv.tex`, then shows you sample jobs to check
the filters. Run `/onboard` again any time to change your answers.

**7. The `findjobs` shortcut:**
```bash
echo 'alias findjobs="~/code/job-agent/scripts/go.sh"' >> ~/.zshrc && source ~/.zshrc
```

**8. Telegram bot (your phone remote).**
1. On your phone, install Telegram and open a chat with **@BotFather**.
2. Send `/newbot`, give it any name, then a username ending in `bot` (e.g. `alex_jobs_bot`).
3. BotFather replies with a token like `123456:ABC-def...`. Open the link to your new bot and send it `hi`.
4. On the Mac:
   ```bash
   python3 -m jobagent notify-setup --telegram
   ```
   Paste the token when asked. You get a test message on your phone straight away.

**9. Switch on everything that runs by itself:**
```bash
scripts/install_mac.sh
```
It starts 3 things:
- **Daily job search at 08:40:** fetch, Claude scores every role, then a summary with buttons on Telegram.
- **The Telegram bot, always on:** answers your commands (below).
- **The job page, always on:** http://127.0.0.1:8765 on the Mac. On your phone (home Wi-Fi) it's the private
  link the script prints. You can also send `/page` to the bot.

If macOS asks to allow incoming connections for Python, click **Allow**. On your phone, open the link in Safari,
then Share → **Add to Home Screen** to get an app icon.

**9b. Email outreach (optional):** connect your Gmail so emails you confirm can be sent:
```bash
python3 -m jobagent email-setup
```
It needs a Google **app password** (the command shows where to make one). Saved on this Mac only.

**10. First search:** send `/run` to the bot (about 20–40 min, then the summary arrives), or type `findjobs` on
the Mac to watch it run.

**Check it's all working:** send `/help` to the bot (it replies), open the job page link on your phone, and
tomorrow at about 08:45 a summary should arrive.

**Optional extras**
- **LinkedIn search and outreach drafts:** install the Claude extension in Chrome, sign in to the same Claude
  account, and sign in to LinkedIn in that Chrome. Then use `findjobs full`.
- **Reed (more UK jobs):** get a free key at https://www.reed.co.uk/developers/jobseeker, then:
  ```bash
  echo 'export REED_API_KEY=your_key_here' >> ~/.zshrc && source ~/.zshrc
  ```
- **Renew the Claude login** when it asks (`claude`, then `/login`): the daily run needs it.
- **Start again from zero:** `python3 -m jobagent reset` (keeps your marked jobs; `--all` forgets them too).
  To stop the background services: `scripts/install_mac.sh --uninstall`.

## Your normal week (almost no typing)
- **Each morning:** Telegram shows the new jobs. Tap **✓** (applied), **★** (interested) or **✕** (not for me).
- **To apply:** send the bot `/apply <company>`. A few minutes later you get the cover letter PDF and the
  form answers. Read them, apply on the company's site, then tap ✓.
- **Got an interview:** send `/interview <company>` (or set the stage to Interviewing on the job page). About
  10 minutes later you get an **interview prep pack**: the company in 60 seconds, what they want vs your CV,
  the likely process, questions to practise, your stories (from your CV only), questions to ask, a 5-day plan.
- **Closing dates in your calendar:** send `/calendar` once and subscribe (steps below). Deadlines of jobs you
  marked Interested, and unmarked fit-4+ roles, appear with alerts 3 days and 1 day before.
- **CV changes:** send `/changes` to get the red/blue PDF with **Accept** and **Reject** buttons (also on the job
  page's **CV** tab).
- **Anything else:** `/jobs` top picks · `/all` best unmarked roles · `/cv` your CV · `/tailored` tailored CVs ·
  `/letter <company>` a drafted letter · `/run` search now · `/page` job-page link · `/reminders` · `/stats`
- Everything is saved to GitHub automatically.

## Telegram bot commands
| Send | You get |
|---|---|
| `/jobs` | today's top picks with ✓ ★ ✕ buttons |
| `/all` | best unmarked roles from All matches (fit 4+) |
| `/apply resonance` | Claude drafts the application; you receive the cover letter PDF, answers and checklist |
| `/interview mistral` | marks it Interviewing and sends you an interview prep pack |
| `/prep mistral` | the interview prep pack only |
| `/calendar` | the deadlines calendar: subscribe link + file |
| `/outreach` | email drafts to companies, each with ✉ Send · ✏ Edit · ✕ Skip (finds new ones if none are waiting) |
| `/outreach mistral, helsing` | drafts for the companies you name |
| `/changes` | suggested CV changes (PDF) with Accept / Reject buttons |
| `/cv`, `/tailored`, `/letter <company>` | the PDFs |
| `/run` | a full job search now (about 20 min), then the summary |
| `/page` | the private job-page link for your phone |
| `/reminders`, `/stats`, `/help` | deadlines, numbers, the command list |

## By hand on the Mac (optional)

### Shortcut
Add a `findjobs` command to your Terminal (not `jobs`: that name is taken by zsh):
```bash
echo 'alias findjobs="~/code/job-agent/scripts/go.sh"' >> ~/.zshrc && source ~/.zshrc
```

**The only command to remember: `findjobs`** (`findjobs help` lists the rest)
| Type | It does |
|---|---|
| `findjobs page` | opens the job page: all jobs with filters, your applications, CV (or bookmark http://127.0.0.1:8765) |
| `findjobs auto` | full search by itself, no questions (same as the daily run); summary on Telegram |
| `findjobs` | full search with Claude on screen, then opens the job page |
| `findjobs log` | follow today's run |
| `findjobs apply <company>` / `findjobs prep <company>` | cover letter + answers / interview prep pack |

## 1. Get new jobs: type `findjobs`
That's it. It:
1. gets the latest version of the agent,
2. starts Claude with `/job-run` (approve the questions; it takes 20–40 minutes the first time, less later),
3. when Claude has finished, type `/exit`: your results are **saved and pushed to GitHub automatically**,
4. opens the job page.

`/job-run` fetches ~16,000 jobs, removes the ones that don't fit your rules, has Claude score every remaining
role against your CV, picks the best 15, checks what it might have missed, suggests CV changes and drafts
LinkedIn notes. By default `findjobs` skips the LinkedIn **job search** (outreach still runs). Variants:
- `findjobs full`: everything, including the LinkedIn job search.
- `findjobs skip-linkedin skip-outreach`: no LinkedIn at all.
- `findjobs skip-linkedin skip-cv skip-outreach`: just jobs and scores (fastest).

## 2. Look at the jobs
Type `python3 -m jobagent view`. Your browser opens the job page with 4 tabs:
- **Top picks:** the best 15. Each card has an **Apply** button, fit score, deadline countdown,
  sponsorship and why it fits.
- **All matches:** every role Claude scored, in a compact list (tap **Detailed view** for descriptions).
  **Filters** (each option shows how many jobs it leaves): fit, role type (ML/AI, data science, quant,
  software), UK/EU and country, big hubs only, your status, closing within 14 days, posted in the last
  7/30 days, new companies only, hide companies you've applied to. Search matches title, company, city and
  Claude's reason. Sort by best match, fit, deadline, newest or company. Your filters are remembered.
- **My applications:** everything you marked. Change the stage (Applied → Interviewing → Offer / Rejected)
  and write notes (who you spoke to, next step).
- **Stats:** how many applications, replies and interviews, and which kinds of roles reply.

On any job, click **✓ Applied**, **★ Interested** or **✕ Not for me**. A yellow box at the top reminds
you of deadlines closing soon and applications with no reply for 2 weeks.
Keep that Terminal window open while you use the page; press Ctrl+C when done. Your marks and notes are
then **saved and pushed to GitHub automatically**. (Open it any time with `python3 -m jobagent view`.)

## 3. Apply to a job
1. In Claude, type `/apply <company>` (e.g. `/apply techwolf`).
2. It writes `applications/<company>-<role>/`:
   - `cover_letter.tex` and `cover_letter.pdf` (same style as your CV, checked to fit on one page)
   - `answers.md` (answers to the form questions, including right to work)
   - `checklist.md` (which CV to attach, the deadline)
   It never invents anything: where it needs a fact from you it writes `[ASK ME: …]`.
3. Read and edit the drafts. If you edit `cover_letter.tex`, rebuild the PDF with
   `scripts/build_letter.sh applications/<folder>`. Attach the CV from `cv/build/` and the cover letter PDF,
   and submit on the company's site yourself.
4. Mark the job **✓ Applied** on the job page.

## 3a. Outreach (emails to companies)
- **Phone:** `/outreach`. Claude picks companies (your Interested jobs, top fits, plus startups and labs in your
  cities), finds a contact email **published on a public page** (never a guessed address), and drafts a short
  email with your CV attached. Each draft arrives with **✉ Send**, **✏ Edit** (reply with new text) and **✕ Skip**.
  Nothing is sent until you tap Send. Companies with no published email get a LinkedIn note you send yourself
  (then tap **✓ I sent it**).
- **Mac:** `findjobs outreach` does the same in Terminal: `s` send, `e` edit, `k` skip, `l` later.
  `findjobs outreach list` shows what was sent.
- Limits (in `config/profile.toml` → `[outreach]`): at most 8 emails a day, one email per company per 30 days.

## 3b. Interview prep
- Phone: `/interview <company>` or `/prep <company>`. Job page: set the stage to **Interviewing** (or tap
  **🎤 Write interview prep** on an Applied job). The bot writes it and sends it; it's also on the job page
  under My applications (**🎤 Interview prep**).
- On the Mac in Claude: `/prep <company>`.
- Saved as `applications/<company>-<role>/interview_prep.md`. Facts about you come only from your CV; anything
  it needs from you is marked `[ASK ME: …]`.

## 3c. Closing dates in your calendar
- **iPhone (updates by itself):** send `/calendar` to the bot and copy the `webcal://` link. Then Settings →
  Calendar → Accounts → Add Account → Other → **Add Subscribed Calendar**, paste, Save. It refreshes when your
  phone is on home Wi-Fi and keeps the last copy when you're out.
- **Once only:** open the `.ics` file the bot sends (or `python3 -m jobagent calendar` on the Mac, then open
  `data/deadlines.ics`) and add the events.
- Included: jobs you marked Interested, and unmarked roles with Claude fit 4+, that have a closing date.
  Applied or "Not for me" jobs drop out at the next refresh.

## 4. Your CV
- Tailored CVs (one per top job): `cv/build/<company>-<role>.pdf`. Main CV: `cv/build/cv.pdf`.
  If they're missing (e.g. on a new computer), run `scripts/build_cv.sh`.
- Suggested changes to your main CV: run `scripts/cv_diff.sh` (a PDF opens: red = removed, blue = added).
  To accept: `git merge cv-edits && git push`. To reject: do nothing.

## 5. LinkedIn messages
`outreach/<date>.md`: who to contact, their profile link, a message ready to copy. You send them yourself.

## 5b. Phone notifications (once)
**Telegram (recommended, reliable on iPhone):** run `python3 -m jobagent notify-setup --telegram` and follow
the steps: create a bot with @BotFather, send your bot "hi", paste the token. You get a test message straight away.
After every scheduled run you get "N new jobs picked" with the top 3 and any deadline reminders.
Send one any time: `python3 -m jobagent notify`. (Alternative: `notify-setup` without `--telegram` uses the
ntfy app, but its iPhone notifications can be unreliable.)

## 6. Saving
Automatic: after `findjobs`, when you close the job page, and after the daily schedule. To save by hand at any
time: `python3 -m jobagent save`.

## Handy commands
- `python3 -m jobagent reminders`: deadlines closing soon and follow-ups due.
- `python3 -m jobagent stats`: your application numbers in the terminal.
- `python3 -m jobagent status`: did any job source fail last time?
- `python3 -m jobagent boards`: company boards the agent found by itself (see below).
- `python3 -m jobagent calendar`: closing dates + the calendar subscription link.

## Where the jobs are
The regions you accepted in `config/profile.toml` → `[regions]` (UK, EU/EEA/Switzerland, US, Canada,
Australia/NZ, Singapore, UAE/Saudi Arabia; the cities of each are in `config/regions.toml`).
Your preferred cities rank highest, then each region's big hubs, then other major cities, then the rest.
Where you need a visa (`[work_rights]`), a job is removed only if its description says it won't sponsor.

## Where the jobs come from
- ~50 company boards in `config/companies.toml` (Greenhouse, Lever, Ashby, Workday, SmartRecruiters, and the
  EU systems Personio, Recruitee, Teamtailor, Workable), plus freehire.me and Reed.
- **Boards found automatically:** when a role from freehire or Reed passes your filters, the agent notes that
  company's board and fetches **all** its roles from the next run on (`config/discovered_boards.json`). Boards
  that fail 3 runs in a row are dropped. To stop one, add its slug to `[discovery] skip` in `config/companies.toml`.

## How good is it? (recall check)
Each `/job-run` checks itself against real postings from other job boards and writes
`data/runs/<date>/recall_report.md`: what it found, what a filter removed, and what no source returned.

## Something went wrong?
- "No shortlist yet" → run `/job-run` first.
- `ModuleNotFoundError: tomllib` → you need Python 3.11+: `brew install python`, then open a new Terminal.
- `claude: command not found` → open a new Terminal, or rerun step 5.
- No Telegram messages → check the bot log: `tail -20 data/logs/com.jobagent.bot.log`, then rerun step 8.
- Results not saved to GitHub → rerun step 4, then `python3 -m jobagent save`.
- The daily run didn't happen → `tail -40 data/logs/com.jobagent.log`.
- Chrome not connected → in Claude type `/chrome` and follow the steps.
- LinkedIn shows a warning or CAPTCHA → the agent stops by itself. Wait a day before LinkedIn steps again.
