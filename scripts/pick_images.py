#!/usr/bin/env python3
"""Picture picker: one card at a time, four pictures, click to choose.

Run it, then open http://127.0.0.1:8800 in your browser.
Pick a picture with a click or the keys 1-4. Move with the arrow keys.
"Get more pictures" pulls four new ones for the card you are looking at.

Choices are saved to art/picks.json; the card builder reads that file.

  python scripts/pick_images.py [port]
"""
import io
import json
import os
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
VARIANTS = os.path.join(ROOT, "art", "variants.json")
PICKS = os.path.join(ROOT, "art", "picks.json")
VAR_DIR = os.path.join(ROOT, "art", "variants")

LOCK = threading.Lock()


def load_cards():
    with open(DATA) as f:
        return json.load(f)["cards"]


def load_variants():
    if not os.path.exists(VARIANTS):
        return {}
    with open(VARIANTS) as f:
        return json.load(f)


def load_picks():
    if not os.path.exists(PICKS):
        return {}
    with open(PICKS) as f:
        return json.load(f)


def save_picks(picks):
    os.makedirs(os.path.dirname(PICKS), exist_ok=True)
    with open(PICKS, "w") as f:
        json.dump(picks, f, indent=1, sort_keys=True)


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Pick the pictures</title>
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
main{max-width:1180px;margin:0 auto;padding:20px}
h2{font-size:22px;margin:0 0 2px}
.sub{color:#6b665c;margin:0 0 14px;font-size:13px}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
figure{margin:0;position:relative;border:3px solid transparent;border-radius:10px;
       background:#fff;padding:6px;cursor:pointer}
figure:hover{border-color:#c9c2b2}
figure.on{border-color:var(--pick)}
figure img{width:100%;height:300px;object-fit:contain;background:#efece3;border-radius:6px;display:block}
figcaption{font-size:12px;color:#6b665c;padding-top:6px;display:flex;justify-content:space-between}
kbd{background:#e7e2d6;border-radius:4px;padding:1px 5px;font-size:11px}
.badge{position:absolute;top:10px;left:10px;background:rgba(29,27,23,.8);color:#fff;
       font-size:12px;border-radius:4px;padding:2px 7px}
footer{position:sticky;bottom:0;background:#fffdf8;border-top:1px solid var(--line);
       padding:10px 18px;display:flex;gap:10px;align-items:center}
.spacer{flex:1}
select{font:inherit;padding:6px;border:1px solid var(--line);border-radius:6px;max-width:330px}
.done{color:var(--pick);font-weight:600}
</style></head><body>
<header>
  <h1>Pick the pictures</h1>
  <div class="meter"><i id="bar"></i></div>
  <span id="count">0 / 0</span>
</header>
<main>
  <h2 id="name">…</h2>
  <p class="sub" id="sub"></p>
  <div class="grid" id="grid"></div>
</main>
<footer>
  <button id="prev">← Previous</button>
  <button id="next">Next →</button>
  <button id="more">Get more pictures</button>
  <button id="up">Upload your own picture</button>
  <input type="file" id="file" accept="image/*" style="display:none">
  <span class="spacer"></span>
  <select id="jump"></select>
</footer>
<script>
let state = {cards: [], picks: {}, variants: {}}, i = 0;
const $ = (id) => document.getElementById(id);

function esc(s){return (s||"").replace(/[&<>]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}

async function load(){
  state = await (await fetch('/state')).json();
  const sel = $('jump');
    const order = state.cards.map((c,idx)=>({c,idx}))
    .sort((a,b)=>{
      const pa = state.picks[String(a.c.index)] ? 0 : 1;
      const pb = state.picks[String(b.c.index)] ? 0 : 1;
      return pa - pb || a.c.index - b.c.index;
    });
  sel.innerHTML = order.map(({c,idx})=>{
    const p = state.picks[String(c.index)];
    return `<option value="${idx}">${String(c.index).padStart(3,'0')} ${esc(c.display_name)}${p?'  ✓':'   (no picture yet)'}</option>`;
  }).join('');
  sel.onchange = () => { i = +sel.value; render(); };
  const first = state.cards.findIndex(c => !state.picks[String(c.index)]);
  i = first >= 0 ? first : 0;
  render();
}

function render(){
  const c = state.cards[i];
  if(!c) return;
  $('name').textContent = String(c.index).padStart(3,'0') + '  ' + c.display_name;
  $('sub').textContent = c.franchise + '  ·  real card: ' + c.scryfall.name + '  ·  ' + c.category;
  const vs = (state.variants[String(c.index)] || {}).variants || [];
  const picked = state.picks[String(c.index)];
  $('grid').innerHTML = vs.map((v,idx)=>`
    <figure class="${picked===idx+1?'on':''}" data-v="${idx+1}" title="${esc(v.source_url)}">
      <span class="badge">${idx+1}</span>
      <img src="/img/${String(c.index).padStart(3,'0')}/${String(idx+1).padStart(2,'0')}.jpg">
      <figcaption><span>${v.width} × ${v.height}</span><kbd>${idx+1}</kbd></figcaption>
    </figure>`).join('');
  [...$('grid').children].forEach(f=>f.onclick=()=>pick(+f.dataset.v));
  const done = Object.keys(state.picks).length;
  $('count').textContent = done + ' / ' + state.cards.length;
  $('count').className = done === state.cards.length ? 'done' : '';
  $('bar').style.width = (100*done/state.cards.length) + '%';
  $('jump').value = i;
}

async function pick(v){
  const c = state.cards[i];
  await fetch('/pick', {method:'POST', headers:{'Content-Type':'application/json'},
                        body: JSON.stringify({n: c.index, v: v})});
  state.picks[String(c.index)] = v;
  render();
  const nextEmpty = state.cards.findIndex((cc,idx)=> idx>i && !state.picks[String(cc.index)]);
  if(nextEmpty>=0){ i = nextEmpty; render(); }
}

async function upload(){
  const c = state.cards[i];
  $('up').textContent = 'Uploading…';
  $('up').disabled = true;
  const r = await (await fetch('/upload?n=' + c.index, {method:'POST',
      headers:{'Content-Type':'application/octet-stream'}, body: fileInput.files[0]})).json();
  $('up').textContent = 'Upload your own picture';
  $('up').disabled = false;
  if(!r.ok){ $('up').textContent = 'Upload failed'; return; }
  state.variants[String(c.index)] = r.card;
  render();
}

async function more(){
  const c = state.cards[i];
  $('more').textContent = 'Getting pictures…';
  $('more').disabled = true;
  const r = await (await fetch('/more', {method:'POST', headers:{'Content-Type':'application/json'},
                                        body: JSON.stringify({n: c.index})})).json();
  state.variants[String(c.index)] = r.card;
  $('more').textContent = 'Get more pictures';
  $('more').disabled = false;
  render();
}

const fileInput = $('file');
$('up').onclick = ()=> fileInput.click();
fileInput.onchange = ()=>{ if(fileInput.files && fileInput.files[0]) upload(); };
$('prev').onclick = ()=>{ if(i>0){i--; render();} };
$('next').onclick = ()=>{ if(i<state.cards.length-1){i++; render();} };
$('more').onclick = more;
document.onkeydown = (e)=>{
  if(e.key>='1' && e.key<='9') pick(+e.key);
  if(e.key==='ArrowRight') $('next').click();
  if(e.key==='ArrowLeft') $('prev').click();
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

    def _file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/state":
            cards = load_cards()
            keep = [{"index": c["index"], "display_name": c["display_name"],
                     "franchise": c["franchise"], "category": c["category"],
                     "scryfall": {"name": c["scryfall"]["name"]}} for c in cards]
            self._json({"cards": keep, "picks": load_picks(),
                        "variants": load_variants()})
        elif self.path.startswith("/img/"):
            rel = self.path[len("/img/"):].strip("/")
            parts = rel.split("/")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].endswith(".jpg"):
                self._file(os.path.join(VAR_DIR, parts[0], parts[1]), "image/jpeg")
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}

        if self.path == "/pick":
            n = int(payload.get("n"))
            v = int(payload.get("v"))
            with LOCK:
                picks = load_picks()
                picks[str(n)] = v
                save_picks(picks)
            self._json({"ok": True})

        elif self.path.startswith("/upload"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                n = int((q.get("n") or ["0"])[0])
            except ValueError:
                n = 0
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if not n or len(raw) < 4096:
                self._json({"ok": False, "error": "no picture"}, 400)
                return
            try:
                im = Image.open(io.BytesIO(raw))
                im.load()
                im = im.convert("RGB")
            except Exception as e:
                self._json({"ok": False, "error": str(e)[:200]}, 400)
                return
            folder = os.path.join(VAR_DIR, "%03d" % n)
            os.makedirs(folder, exist_ok=True)
            used = [int(f[:2]) for f in os.listdir(folder)
                    if f.endswith(".jpg") and f[:2].isdigit()]
            num = (max(used) + 1) if used else 1
            path = os.path.join(folder, "%02d.jpg" % num)
            im.save(path, "JPEG", quality=94)
            with LOCK:
                data = load_variants()
                entry = data.get(str(n), {"query": "uploaded", "variants": []})
                entry.setdefault("variants", []).append({
                    "file": os.path.relpath(path, ROOT), "source_url": "your own upload",
                    "page": None, "width": im.size[0], "height": im.size[1],
                    "query": "uploaded"})
                data[str(n)] = entry
                with open(VARIANTS, "w") as f:
                    json.dump(data, f, indent=1)
            self._json({"ok": True, "card": entry})

        elif self.path == "/more":
            n = int(payload.get("n"))
            existing = len((load_variants().get(str(n), {}) or {}).get("variants", []))
            cmd = [sys.executable, os.path.join(HERE, "fetch_variants.py"),
                   "--only", str(n), "--count", "4", "--skip", str(existing)]
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
            if r.returncode not in (0, 1):
                self._json({"error": (r.stderr or r.stdout)[-400:]}, 500)
                return
            self._json({"ok": True, "card": load_variants().get(str(n), {})})
        else:
            self.send_error(404)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8800
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("picker on http://127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
