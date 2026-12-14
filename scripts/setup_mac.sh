#!/usr/bin/env bash
# From a fresh Mac to your own private, working copy, in one command. Safe to re-run: it skips what's done.
#   bash <(curl -fsSL https://raw.githubusercontent.com/Farrous05/job-search-agent/main/scripts/setup_mac.sh)
# Installs Homebrew, Python, git, gh, poppler, MacTeX (~5 GB) and Claude Code; logs you in to GitHub; clones
# the agent into ~/code/job-agent (or $JOBAGENT_DIR) as YOUR private GitHub repo; adds the `findjobs` command.
set -euo pipefail
UPSTREAM="https://github.com/Farrous05/job-search-agent.git"
DIR="${JOBAGENT_DIR:-$HOME/code/job-agent}"

if ! command -v brew >/dev/null; then
  echo "==> Installing Homebrew (it asks for your Mac password)"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  BREW="$( [ -x /opt/homebrew/bin/brew ] && echo /opt/homebrew/bin/brew || echo /usr/local/bin/brew )"
  grep -qs 'brew shellenv' ~/.zprofile || echo "eval \"\$($BREW shellenv)\"" >> ~/.zprofile
  eval "$($BREW shellenv)"
fi
echo "==> Tools: python, git, gh, poppler"
brew install -q python git gh poppler
if ! command -v pdflatex >/dev/null && [ ! -x /Library/TeX/texbin/pdflatex ]; then
  echo "==> LaTeX for the CV and cover-letter PDFs (big download, ~5 GB)"
  brew install -q --cask mactex-no-gui
fi
export PATH="/Library/TeX/texbin:$HOME/.local/bin:$PATH"

echo "==> GitHub login (your results are saved to your own private repo)"
gh auth status >/dev/null 2>&1 || gh auth login --web --git-protocol https --hostname github.com
gh auth setup-git

command -v claude >/dev/null || { echo "==> Claude Code"; curl -fsSL https://claude.ai/install.sh | bash; }

if [ ! -d "$DIR/.git" ]; then
  echo "==> Your private copy in $DIR"
  mkdir -p "$(dirname "$DIR")"
  git clone -q "$UPSTREAM" "$DIR"
  cd "$DIR"
  git remote rename origin upstream          # `findjobs update` pulls fixes from here
  gh repo create "$(basename "$DIR")" --private --source . --push --remote origin
fi
cd "$DIR"
grep -qs 'alias findjobs=' ~/.zshrc || echo "alias findjobs=\"$DIR/scripts/go.sh\"" >> ~/.zshrc

echo "==> Checking it works"
python3 -m unittest discover -q tests
cat <<TXT

All set. Next:
  1. Open a new Terminal window (so it finds the new tools).
  2. cd $DIR && claude      sign in to Claude in the browser, then type /onboard (have your CV file ready)
  3. Follow HOW_TO_USE.md from "Telegram bot" for the phone remote and the daily run.
TXT
