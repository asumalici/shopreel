#!/bin/zsh
# Start ShopReel and open it in the browser. Keep this window open: the schedule only runs while it does.
cd "$(dirname "$0")"
export PYTHONUTF8=1
(sleep 2; open http://127.0.0.1:8765) &
caffeinate -i .venv/bin/python app.py
