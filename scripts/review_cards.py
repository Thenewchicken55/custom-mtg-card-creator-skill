#!/usr/bin/env python3
"""Card review: one finished card at a time, with a note per card.

Run it, then open http://127.0.0.1:8801 in your browser.
Arrow keys move between cards. The style buttons rebuild the card you see.
Notes go to data/review.json; style choices go to data/styles.json.

  python scripts/review_cards.py [port]
"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
STYLES = os.path.join(ROOT, "data", "styles.json")
NOTES = os.path.join(ROOT, "data", "review.json")
OUT = os.path.join(ROOT, "out", "card_review")

LOCK = threading.Lock()


def load_json(path, default=None):
    if not os.path.exists(path):
        return {} if default is None else default
    with open(path) as f:
        return json.load(f)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)


def rebuild(n):
    cmd = [sys.executable, os.path.join(HERE, "build_real_cards.py"),
           "--only", str(n), "--out", OUT]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Review the cards</title>
<style>
:root{--ink:#1d1b17;--paper:#f6f4ee;--line:#d9d3c6;--pick:#1f7a3f}
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 -apple-system,"Helvetica Neue",Helvetica,sans-serif;
     background:var(--paper);color:var(--ink)}
header{position:sticky;top:0;background:#fffdf8;border-bottom:1px solid var(--line);
       padding:10px 18px;display:flex;gap:16px;align-items:center;z-index:5}
header h1{font-size:15px;margin:0;font-weight:650}
.meter{flex:1;height:8px;background:#e7e2d6;border-radius:4px;overflow:hidden}
.meter i{display:block;height:100%;background:var(--pick);width:0}
button{font:inherit;padding:6px 12px;border:1px solid var(--line);background:#fff;
       border-radius:6px;cursor:pointer}
button:hover{background:#f2efe6}
button.primary{background:var(--ink);color:#fff;border-color:var(--ink)}
button.on{background:var(--pick);color:#fff;border-color:var(--pick)}
main{display:grid;grid-template-columns:minmax(300px,520px) 1fr;gap:26px;
     max-width:1180px;margin:0 auto;padding:20px}
.card img{width:100%;border-radius:8px;box-shadow:0 6px 22px rgba(0,0,0,.18)}
h2{font-size:22px;margin:0 0 2px}
.sub{color:#6b665c;margin:0 0 12px;font-size:13px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}
textarea{width:100%;min-height:170px;font:inherit;padding:10px;border:1px solid var(--line);
         border-radius:8px;background:#fff;resize:vertical}
.hint{color:#8a8478;font-size:12px;margin-top:6px}
footer{position:sticky;bottom:0;background:#fffdf8;border-top:1px solid var(--line);
       padding:10px 18px;display:flex;gap:10px;align-items:center}
.spacer{flex:1}
select{font:inherit;padding:6px;border:1px solid var(--line);border-radius:6px;max-width:330px}
.done{color:var(--pick);font-weight:600}
.saved{color:var(--pick);font-size:12px}
</style></head><body>
<header>
  <h1>Review the cards</h1>
  <div class="meter"><i id="bar"></i></div>
  <span id="count">0 / 0</span>
</header>
<main>
  <div class="card"><img id="shot" alt="card"></div>
  <div>
    <h2 id="name">…</h2>
    <p class="sub" id="sub"></p>
    <div class="row">
      <button data-style="auto" id="b-auto">Automatic</button>
      <button data-style="full" id="b-full">Full art</button>
      <button data-style="window" id="b-window">Window art</button>
    </div>
    <textarea id="note" placeholder="What should change on this card?"></textarea>
    <p class="hint" id="hint"></p>
  </div>
</main>
<footer>
  <button id="prev">← Previous</button>
  <button id="next">Next →</button>
  <span class="spacer"></span>
  <select id="jump"></select>
</footer>
<script>
let state = {cards: [], styles: {}, notes: {}}, i = 0;
const $ = (id) => document.getElementById(id);
const esc = (s) => (s||"").replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const pad = (n) => String(n).padStart(3,'0');

async function load(){
  state = await (await fetch('/state')).json();
  $('jump').innerHTML = state.cards.map((c,idx)=>
    `<option value="${idx}">${pad(c.index)} ${esc(c.display_name)}${state.notes[String(c.index)]?'  ✎':''}</option>`).join('');
  $('jump').onchange = () => { i = +$('jump').value; render(); };
  render();
}

function render(){
  const c = state.cards[i];
  if(!c) return;
  $('name').textContent = pad(c.index) + '  ' + c.display_name;
  $('sub').textContent = c.franchise + '  ·  ' + c.character + '  ·  real card: ' + c.real;
  const style = state.styles[String(c.index)] || 'auto';
  ['auto','full','window'].forEach(s => $('b-' + s).className = (s === style ? 'on' : ''));
  $('note').value = state.notes[String(c.index)] || '';
  $('shot').src = '/img/' + pad(c.index) + '.png?v=' + Date.now();
  const done = Object.values(state.notes).filter(Boolean).length;
  $('count').textContent = done + ' / ' + state.cards.length;
  $('count').className = done === state.cards.length ? 'done' : '';
  $('bar').style.width = (100 * done / state.cards.length) + '%';
  $('jump').value = i;
  $('hint').textContent = '';
}

async function setStyle(style){
  const c = state.cards[i];
  state.styles[String(c.index)] = style;
  $('hint').textContent = 'Rebuilding…';
  await fetch('/style', {method:'POST', headers:{'Content-Type':'application/json'},
                         body: JSON.stringify({n: c.index, style: style})});
  const r = await (await fetch('/rebuild', {method:'POST', headers:{'Content-Type':'application/json'},
                                            body: JSON.stringify({n: c.index})})).json();
  $('hint').textContent = r.ok ? 'Card rebuilt.' : 'Rebuild failed: ' + (r.error||'');
  render();
}

let timer = null;
function saveNote(){
  const c = state.cards[i];
  const text = $('note').value;
  state.notes[String(c.index)] = text;
  fetch('/note', {method:'POST', headers:{'Content-Type':'application/json'},
                  body: JSON.stringify({n: c.index, text: text})});
  $('hint').textContent = text ? 'Note saved.' : '';
}
$('note').oninput = () => { clearTimeout(timer); timer = setTimeout(saveNote, 600); };
document.querySelectorAll('[data-style]').forEach(b => b.onclick = () => setStyle(b.dataset.style));
$('prev').onclick = () => { saveNote(); if(i>0){i--; render();} };
$('next').onclick = () => { saveNote(); if(i<state.cards.length-1){i++; render();} };
document.onkeydown = (e) => {
  if(e.target.tagName === 'TEXTAREA') return;
  if(e.key === 'ArrowRight') $('next').click();
  if(e.key === 'ArrowLeft') $('prev').click();
};
load();
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/state":
            cards = load_json(DATA)["cards"]
            keep = [{"index": c["index"], "display_name": c["display_name"],
                     "franchise": c["franchise"], "character": c["character"],
                     "real": c["scryfall"]["name"]} for c in cards]
            self._json({"cards": keep, "styles": load_json(STYLES), "notes": load_json(NOTES)})
        elif self.path.startswith("/img/"):
            name = self.path[len("/img/"):].split("?")[0].strip("/")
            if not name.endswith(".png") or not name[:-4].isdigit():
                self.send_error(404)
                return
            path = os.path.join(OUT, name)
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}
        n = str(payload.get("n", ""))

        if self.path == "/style":
            style = payload.get("style")
            if style not in ("auto", "full", "window") or not n.isdigit():
                self._json({"error": "bad style"}, 400)
                return
            with LOCK:
                styles = load_json(STYLES)
                if style == "auto":
                    styles.pop(n, None)
                else:
                    styles[n] = style
                save_json(STYLES, styles)
            self._json({"ok": True})

        elif self.path == "/note":
            if not n.isdigit():
                self._json({"error": "bad card"}, 400)
                return
            with LOCK:
                notes = load_json(NOTES)
                text = (payload.get("text") or "").strip()
                if text:
                    notes[n] = text
                else:
                    notes.pop(n, None)
                save_json(NOTES, notes)
            self._json({"ok": True})

        elif self.path == "/rebuild":
            if not n.isdigit():
                self._json({"error": "bad card"}, 400)
                return
            ok, out = rebuild(n)
            self._json({"ok": ok, "error": None if ok else out})
        else:
            self.send_error(404)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8801
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("review page on http://127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
