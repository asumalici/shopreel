#!/bin/zsh
# One-time setup on a Mac. Needs: Python 3.11+, Node.js (for Higgsfield), Claude Code logged in.
cd "$(dirname "$0")"
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt || { echo "Python setup failed"; exit 1; }
if command -v npm >/dev/null; then npm install --prefix tools @higgsfield/cli@1.2.2; else echo "Node.js missing: Higgsfield videos won't work until you install it (nodejs.org) and run this again."; fi
command -v claude >/dev/null || echo "Claude Code missing: drafts need it (claude.ai/code). Run 'claude' once to log in."
echo "Setup done. Start the app with start.command"
