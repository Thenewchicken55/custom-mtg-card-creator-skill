#!/usr/bin/env python3
"""Crop page: drag and zoom the picture inside one card, then rebuild it.

Run it, then open http://127.0.0.1:8802 in your browser.
Drag the picture to move it, use the wheel or the buttons to zoom.
"Save and rebuild" writes data/framing.json and rebuilds that card.

  python scripts/crop_cards.py [port]
"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

import build_real_cards as brc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
STYLES = os.path.join(ROOT, "data", "styles.json")
FRAMING = os.path.join(ROOT, "data", "framing.json")
PICKS = os.path.join(ROOT, "art", "picks.json")
VAR_DIR = os.path.join(ROOT, "art", "variants")
OUT = os.path.join(ROOT, "out", "card_review")

LOCK = threading.Lock()
GEOM = {}


def load_json(path, default=None):
    if not os.path.exists(path):
        return {} if default is None else default
    with open(path) as f:
        return json.load(f)


def save_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)


def geometry(n):
    """Art window, style and picture for one card, worked out once."""
    if n in GEOM:
        return GEOM[n]
    card = [c for c in load_json(DATA)["cards"] if c["index"] == n][0]
    png = brc.official_png(card)
    orig = Image.open(png).convert("RGB")
    crop = brc.art_crop(card)
    box = brc.find_art_window(orig, crop)
    picks = load_json(PICKS)
    variant = picks.get(str(n), 1)
    pic = os.path.join(VAR_DIR, "%03d" % n, "%02d.jpg" % variant)
    if not os.path.exists(pic):
        pic = None
    style = load_json(STYLES).get(str(n), "auto")
    if style == "auto":
        art = Image.open(pic).convert("RGB") if pic else crop
        style = brc.choose_style(card, art, box, orig.size[1], {})
    out = {"n": n, "name": card["display_name"],
           "real": card["scryfall"]["name"], "style": style,
           "w": orig.size[0], "h": orig.size[1],
           "box": list(box[:4]), "pic_ok": pic is not None}
    GEOM[n] = out
    return out


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Crop the pictures</title>
<style>
:root{--ink:#1d1b17;--paper:#f6f4ee;--line:#d9d3c6;--pick:#1f7a3f}
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 -apple-system,"Helvetica Neue",Helvetica,sans-serif;
     background:var(--paper);color:var(--ink)}
header{position:sticky;top:0;background:#fffdf8;border-bottom:1px solid var(--line);
       padding:10px 18px;display:flex;gap:12px;align-items:center;z-index:5;flex-wrap:wrap}
h1{font-size:15px;margin:0;font-weight:650}
button{font:inherit;padding:6px 12px;border:1px solid var(--line);background:#fff;
       border-radius:6px;cursor:pointer}
button:hover{background:#f2efe6}
main{max-width:1100px;margin:0 auto;padding:18px;display:grid;
     grid-template-columns:minmax(260px,420px) 1fr;gap:26px}
#stage{position:relative;background:#ddd;border-radius:8px;overflow:hidden;
       box-shadow:0 6px 22px rgba(0,0,0,.2);cursor:grab}
#stage.drag{cursor:grabbing}
canvas{display:block;width:100%;height:auto}
h2{font-size:20px;margin:0 0 2px}
.sub{color:#6b665c;font-size:13px;margin:0 0 14px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px}
.note{color:#8a8478;font-size:12px}
img#shot{width:100%;border-radius:8px;box-shadow:0 6px 22px rgba(0,0,0,.18)}
select{font:inherit;padding:6px;border:1px solid var(--line);border-radius:6px;max-width:280px}
footer{position:sticky;bottom:0;background:#fffdf8;border-top:1px solid var(--line);
       padding:10px 18px;display:flex;gap:10px;align-items:center}
</style></head><body>
<header>
  <h1>Crop the pictures</h1>
  <select id="jump"></select>
  <span id="style" class="note"></span>
</header>
<main>
  <div>
    <div id="stage"><canvas id="cv" width="745" height="1040"></canvas></div>
    <p class="note" id="geo"></p>
  </div>
  <div>
    <h2 id="name">…</h2>
    <p class="sub" id="sub"></p>
    <div class="row">
      <button id="zin">Zoom in</button>
      <button id="zout">Zoom out</button>
      <button id="auto">Automatic</button>
    </div>
    <div class="row">
      <button id="up">Move up</button><button id="down">Move down</button>
      <button id="left">Move left</button><button id="right">Move right</button>
    </div>
    <div class="row"><button id="save" style="background:#1d1b17;color:#fff">Save and rebuild</button></div>
    <p class="note">Drag the picture to move it. Wheel to zoom.</p>
    <img id="shot" alt="">
  </div>
</main>
<footer><span class="note" id="msg">Pick a card, move the picture, then save.</span></footer>
<script>
const $ = (id) => document.getElementById(id);
const cv = $('cv'), ctx = cv.getContext('2d');
let cards = [], i = 0, geo = null, pic = null;
let W = 745, H = 1040, box = [0,0,745,1040], full = true;
let f = {x: 0.5, y: 0.3, zoom: 1};

async function load(){
  cards = (await (await fetch('/cards')).json()).cards;
  $('jump').innerHTML = cards.map((c,idx)=>
    `<option value="${idx}">${String(c.index).padStart(3,'0')} ${c.display_name}</option>`).join('');
  $('jump').onchange = () => { i = +$('jump').value; open(); };
  const first = cards.findIndex(c => c.next);
  i = first >= 0 ? first : 0;
  $('jump').value = i;
  open();
}

async function open(){
  const c = cards[i];
  geo = await (await fetch('/geom?n=' + c.index)).json();
  f = {x: geo.x, y: geo.y, zoom: geo.zoom};
  W = geo.w; H = geo.h; box = geo.box; full = geo.style === 'full';
  $('name').textContent = String(c.index).padStart(3,'0') + '  ' + geo.name;
  $('sub').textContent = 'real card: ' + geo.real;
  $('style').textContent = full ? 'full art' : 'art window';
  $('geo').textContent = full ? 'Picture covers the whole card.' :
    'Picture sits in the art window: ' + (box[2]-box[0]) + ' x ' + (box[3]-box[1]) + ' px.';
  cv.width = full ? W : (box[2]-box[0]);
  cv.height = full ? H : (box[3]-box[1]);
  if(geo.pic_ok){
    pic = new Image();
    pic.onload = draw;
    pic.src = '/pic/' + String(c.index).padStart(3,'0') + '.jpg?t=' + Date.now();
  } else { pic = null; draw(); }
  shot(c.index);
}

function shot(n){
  $('shot').src = '/card/' + String(n).padStart(3,'0') + '.png?t=' + Date.now();
  $('shot').style.display = 'block';
}

function draw(){
  const cw = cv.width, ch = cv.height;
  ctx.clearRect(0,0,cw,ch);
  ctx.fillStyle = '#c9c6bf'; ctx.fillRect(0,0,cw,ch);
  if(!pic) return;
  const iw = pic.naturalWidth, ih = pic.naturalHeight;
  const s = Math.max(cw/iw, ch/ih) * f.zoom;
  const nw = iw*s, nh = ih*s;
  const left = (nw-cw) * f.x, top = (nh-ch) * f.y;
  ctx.drawImage(pic, -left, -top, nw, nh);
  if(full){
    // name bar and text box drawn as a hint only
    ctx.fillStyle = 'rgba(20,18,16,0.35)';
    ctx.fillRect(0, 0, cw, Math.round(H*0.105));
    ctx.fillRect(0, Math.round(H*0.63), cw, H);
  }
}

let drag = null;
cv.onpointerdown = (e) => { drag = {x:e.clientX, y:e.clientY, f:{...f}}; cv.setPointerCapture(e.pointerId); };
cv.onpointermove = (e) => {
  if(!drag) return;
  const iw = pic.naturalWidth, ih = pic.naturalHeight;
  const s = Math.max(cv.width/iw, cv.height/ih) * drag.f.zoom;
  const slackX = Math.max(1, iw*s - cv.width), slackY = Math.max(1, ih*s - cv.height);
  const k = cv.getBoundingClientRect().width / cv.width;
  f.x = Math.min(1, Math.max(0, drag.f.x - (e.clientX-drag.x)*k/slackX));
  f.y = Math.min(1, Math.max(0, drag.f.y - (e.clientY-drag.y)*k/slackY));
  draw();
};
cv.onpointerup = () => { drag = null; };
cv.onwheel = (e) => { e.preventDefault(); zoom(e.deltaY < 0 ? 1.08 : 1/1.08); };

function zoom(k){ f.zoom = Math.min(3, Math.max(1, f.zoom*k)); draw(); }
function nudge(dx, dy){ f.x = Math.min(1, Math.max(0, f.x+dx)); f.y = Math.min(1, Math.max(0, f.y+dy)); draw(); }

$('zin').onclick = ()=>zoom(1.12);
$('zout').onclick = ()=>zoom(1/1.12);
$('auto').onclick = ()=>{ f = {x:0.5, y:0.3, zoom:1}; draw(); };
$('up').onclick = ()=>nudge(0,-0.05);
$('down').onclick = ()=>nudge(0,0.05);
$('left').onclick = ()=>nudge(-0.05,0);
$('right').onclick = ()=>nudge(0.05,0);

$('save').onclick = async () => {
  $('msg').textContent = 'Rebuilding…';
  const r = await (await fetch('/save', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({n: cards[i].index, x: f.x, y: f.y, zoom: f.zoom})})).json();
  $('msg').textContent = r.ok ? 'Card rebuilt.' : ('Failed: ' + (r.error||''));
  if(r.ok) shot(cards[i].index);
};
document.onkeydown = (e) => {
  if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
    e.preventDefault();
    nudge(e.key==='ArrowLeft'?-0.03:e.key==='ArrowRight'?0.03:0,
          e.key==='ArrowUp'?-0.03:e.key==='ArrowDown'?0.03:0);
  }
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
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/cards":
            picks = load_json(PICKS)
            cards = [{"index": c["index"], "display_name": c["display_name"],
                      "next": str(c["index"]) not in picks}
                     for c in load_json(DATA)["cards"]]
            self._json({"cards": cards})
        elif path == "/geom":
            try:
                n = int(self.path.split("n=")[1].split("&")[0])
                g = dict(geometry(n))
            except Exception:
                self._json({"error": "bad card"}, 400)
                return
            frame = load_json(FRAMING).get(str(n), {})
            g["x"] = float(frame.get("x", 0.5))
            g["y"] = float(frame.get("y", 0.3))
            g["zoom"] = float(frame.get("zoom", 1.0))
            self._json(g)
        elif path.startswith("/pic/") or path.startswith("/card/"):
            kind, name = path.strip("/").split("/")
            if not name[:-4].isdigit():
                self.send_error(404)
                return
            n = int(name[:-4])
            if kind == "pic":
                picks = load_json(PICKS)
                v = picks.get(str(n), 1)
                self._file(os.path.join(VAR_DIR, "%03d" % n, "%02d.jpg" % v), "image/jpeg")
            else:
                self._file(os.path.join(OUT, "%03d.png" % n), "image/png")
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw or b"{}")
        except Exception:
            payload = {}
        if self.path == "/save":
            try:
                n = int(payload.get("n"))
            except (TypeError, ValueError):
                self._json({"ok": False, "error": "bad card"}, 400)
                return
            with LOCK:
                framing = load_json(FRAMING)
                framing[str(n)] = {"x": round(float(payload.get("x", 0.5)), 3),
                                   "y": round(float(payload.get("y", 0.3)), 3),
                                   "zoom": round(float(payload.get("zoom", 1.0)), 3)}
                save_json(FRAMING, framing)
                GEOM.pop(n, None)
                cmd = [sys.executable, os.path.join(HERE, "build_real_cards.py"),
                       "--only", str(n), "--out", OUT]
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
            self._json({"ok": r.returncode == 0,
                        "error": None if r.returncode == 0 else (r.stdout + r.stderr)[-300:]})
        else:
            self.send_error(404)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8802
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("crop page on http://127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
