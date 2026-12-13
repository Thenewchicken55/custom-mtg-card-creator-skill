#!/bin/bash
# Start the three local pages. Run it in a terminal you keep open.
#   ./start_pages.sh          start all
#   ./start_pages.sh stop     stop all
cd "$(dirname "$0")" || exit 1

if [ "$1" = "stop" ]; then
  pkill -f "scripts/pick_images.py" 2>/dev/null
  pkill -f "scripts/review_cards.py" 2>/dev/null
  pkill -f "scripts/adjust_cards.py" 2>/dev/null
  pkill -f "scripts/crop_cards.py" 2>/dev/null
  echo "pages stopped"
  exit 0
fi

start() {
  local script=$1 port=$2 name=$3
  if curl -s --max-time 2 -o /dev/null "http://127.0.0.1:$port/"; then
    echo "$name already on http://127.0.0.1:$port"
    return
  fi
  nohup .venv/bin/python -u "scripts/$script" "$port" >> "out/$script.log" 2>&1 &
  disown
  echo "$name on http://127.0.0.1:$port"
}

start pick_images.py 8800 "picture picker"
start adjust_cards.py 8803 "fix a card (pick, upload, scale, move)"
start review_cards.py 8801 "card review"
