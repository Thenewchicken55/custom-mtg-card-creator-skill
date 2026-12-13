#!/bin/bash
# Start the card studio. Run it in a terminal you keep open.
#   ./start_pages.sh          start it
#   ./start_pages.sh stop     stop it
cd "$(dirname "$0")" || exit 1

if [ "$1" = "stop" ]; then
  pkill -f "scripts/studio.py" 2>/dev/null
  echo "studio stopped"
  exit 0
fi

# same site on 8800, and on 8803 so an old bookmark still works
for port in 8800 8803; do
  if curl -s --max-time 2 -o /dev/null "http://127.0.0.1:$port/"; then
    echo "studio already on http://127.0.0.1:$port"
    continue
  fi
  nohup .venv/bin/python -u scripts/studio.py "$port" >> out/studio.log 2>&1 &
  disown
  echo "studio on http://127.0.0.1:$port"
done
