#!/usr/bin/env python3
"""One site for the whole deck: pictures, crops, notes, all cards at once.

  python scripts/studio.py [port]      (default 8800)

Open http://127.0.0.1:8800
  Fix tab    - click a picture, upload your own, drag and scale it, save, rebuild
  All cards  - the whole deck as a grid, click one to work on it
  Notes      - write down what is wrong with the card you are looking at
"""
import io
import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw

import build_real_cards as brc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
STYLES = os.path.join(ROOT, "data", "styles.json")
FRAMING = os.path.join(ROOT, "data", "framing.json")
PICKS = os.path.join(ROOT, "art", "picks.json")
VARIANTS = os.path.join(ROOT, "art", "variants.json")
NOTES = os.path.join(ROOT, "data", "review.json")
FOOT = os.path.join(ROOT, "data", "footer.json")
THUMBS = "/tmp/mtg_thumbs"
VAR_DIR = os.path.join(ROOT, "art", "variants")
OUT = os.path.join(ROOT, "out", "card_review")

LOCK = threading.Lock()
GEOM = {}
OVERLAY = {}


def load_json(path, default=None):
    if not os.path.exists(path):
        return {} if default is None else default
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {} if default is None else default


def save_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)


def cards_list():
    return load_json(DATA)["cards"]


def card_of(n):
    for c in cards_list():
        if c["index"] == n:
            return c
    return None


def pictures(n):
    folder = os.path.join(VAR_DIR, "%03d" % n)
    if not os.path.isdir(folder):
        return []
    nums = sorted(int(f[:2]) for f in os.listdir(folder)
                  if f.endswith(".jpg") and f[:2].isdigit())
    return nums


def geometry(n):
    """Art window and the bands of the card, worked out once per card."""
    if n in GEOM:
        return GEOM[n]
    card = card_of(n)
    orig = Image.open(brc.official_png(card)).convert("RGB")
    box = brc.find_art_window(orig, brc.art_crop(card))
    w, h = orig.size
    bar_top = int(w * 0.056)
    bar_bottom = max(bar_top + 24, box[1] - 2)
    strip_top = min(h - 40, box[3] + int(w * 0.006))
    styles = load_json(STYLES)
    style = styles.get(str(n), "auto")
    if style == "auto":
        picks = load_json(PICKS)
        v = picks.get(str(n), 1)
        art = os.path.join(VAR_DIR, "%03d" % n, "%02d.jpg" % v)
        art = Image.open(art).convert("RGB") if os.path.exists(art) else brc.art_crop(card)
        style = brc.choose_style(card, art, box, h, styles)
    panel = brc.text_panel(orig, box)
    # where the washed foot strip begins: the page keeps this band opaque, so
    # the source line survives left of the text box instead of being cut away
    # with the live picture area
    foot_top = brc.bottom_band(orig)
    foot_top = max(int(h * 0.86), min(foot_top, int(h * 0.955)))
    band = load_json(FOOT).get(str(n))
    if band:
        foot_top = int(h * float(band))
    else:
        _, foot_top = brc.strip_profile(orig, foot_top)
    g = {"n": n, "w": w, "h": h, "box": list(box[:4]), "style": style,
         "bar_top": bar_top, "bar_bottom": bar_bottom, "strip_top": strip_top,
         "panel": list(panel), "foot_top": foot_top,
         "name": card["display_name"], "real": card["scryfall"]["name"]}
    GEOM[n] = g
    return g


def overlay(n):
    """The finished card with the art area cut out, so the page can put any
    picture behind the real frame, name bar and text box."""
    g = geometry(n)
    built = os.path.join(OUT, "%03d.png" % n)
    if not os.path.exists(built):
        rebuild(n)
    if not os.path.exists(built):
        base = Image.open(brc.official_png(card_of(n))).convert("RGBA")
    else:
        base = Image.open(built).convert("RGBA")
    w, h = base.size
    alpha = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(alpha)
    if g["style"] == "full":
        px0, py0, px1, py1 = g["panel"]
        foot = min(g["foot_top"], py1)
        d.rectangle([0, 0, w, max(0, g["bar_top"])], fill=0)
        # picture above the text box and around it, down to the foot strip
        d.rectangle([0, g["bar_bottom"], w, py0], fill=0)
        d.rectangle([0, py0, px0, foot], fill=0)
        d.rectangle([px1, py0, w, foot], fill=0)
        d.rectangle([px0, py0, px1, foot], fill=219)  # art peeks through the box
        # the foot strip stays as built: its source line runs the full width,
        # so cutting it with the picture left the first letters behind
    else:
        x0, y0, x1, y1 = g["box"]
        d.rectangle([x0, y0, x1, y1], fill=0)
    base.putalpha(alpha)
    # The picture shows through the art area, and the "based on" strip lives in
    # that area: it comes as its own layer, or the page loses it while the
    # printed card still carries it.
    if g["style"] == "full":
        ident = (g["box"][0], g["box"][1], g["box"][2],
                 g["panel"][1] - int(w * 0.004))
    else:
        ident = tuple(g["box"])
    base = Image.alpha_composite(base, brc.identity_plate((w, h), ident, g["real"]))
    stamp = "%.0f_%d" % (os.path.getmtime(built), g["foot_top"]) \
        if os.path.exists(built) else "0"
    path = os.path.join("/tmp", "overlay_%03d_%s.png" % (n, stamp))
    if not os.path.exists(path):
        base.save(path)
    return path


def rebuild(n):
    cmd = [sys.executable, os.path.join(HERE, "build_real_cards.py"),
           "--only", str(n), "--out", OUT]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


def current_frame(n, g):
    """Where the picture really sits on the printed card.

    If the card has no saved x/y, the builder centred it by energy, so work that
    out here too: the page must show what the build shows.
    """
    fr = load_json(FRAMING).get(str(n), {})
    zoom = float(fr.get("zoom", 1.0))
    if "x" in fr and "y" in fr:
        return float(fr["x"]), float(fr["y"]), zoom
    picks = load_json(PICKS)
    v = picks.get(str(n), 1)
    path = os.path.join(VAR_DIR, "%03d" % n, "%02d.jpg" % v)
    if not os.path.exists(path):
        return 0.5, 0.5, zoom
    img = Image.open(path).convert("RGB")
    iw, ih = img.size
    if g["style"] == "full":
        w, h = g["w"], g["h"]
    else:
        w, h = g["box"][2] - g["box"][0], g["box"][3] - g["box"][1]
    scale = max(w / float(iw), h / float(ih)) * zoom
    nw, nh = max(w, int(iw * scale + 0.5)), max(h, int(ih * scale + 0.5))
    big = img.resize((nw, nh), Image.LANCZOS)
    left, top = brc.energy_offset(big, w, h)
    x = left / float(nw - w) if nw > w else 0.5
    y = top / float(nh - h) if nh > h else 0.5
    return x, y, zoom


def thumb(n, width=190):
    """Small copy of the built card, for the deck grid."""
    src = os.path.join(OUT, "%03d.png" % n)
    if not os.path.exists(src):
        return None
    os.makedirs(THUMBS, exist_ok=True)
    path = os.path.join(THUMBS, "%03d_%d.jpg" % (n, width))
    if os.path.exists(path) and os.path.getmtime(path) >= os.path.getmtime(src):
        return path
    im = Image.open(src).convert("RGB")
    im = im.resize((width, int(width * im.size[1] / im.size[0])), Image.LANCZOS)
    im.save(path, "JPEG", quality=82)
    return path


def more_pictures(n):
    """Search for more pictures for one card."""
    cmd = [sys.executable, os.path.join(HERE, "fetch_variants.py"),
           "--only", str(n), "--count", "10", "--pages", "2"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>Card studio</title>
<style>
:root{--ink:#1b1916;--paper:#f6f4ee;--line:#d8d2c4;--gold:#c9a227}
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 -apple-system,"Helvetica Neue",Helvetica,sans-serif;
     background:var(--paper);color:var(--ink)}
header{position:sticky;top:0;z-index:9;background:#fffdf8;border-bottom:1px solid var(--line);
       padding:10px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
h1{font-size:15px;margin:0;font-weight:650}
select{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;max-width:300px}
.nav{display:flex;gap:6px;align-items:center;flex-wrap:wrap;max-width:100%}
.nav select{min-width:110px;flex:1 1 150px}
.nav button{white-space:nowrap}
button:disabled{color:#b3ada0;background:#f4f1e9;cursor:default}
button{font:inherit;padding:6px 11px;border:1px solid var(--line);background:#fff;border-radius:6px;cursor:pointer}
button:hover{background:#f1eee4}
button.on{background:#1b1916;color:#fff;border-color:#1b1916}
main{max-width:1240px;margin:0 auto;padding:16px;display:grid;grid-template-columns:430px 1fr;gap:24px;align-items:start}
#grid{max-width:1240px;margin:0 auto;padding:16px;display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:9px}
.gcell{position:relative;cursor:pointer;border-radius:5px;overflow:hidden;background:#ddd;box-shadow:0 2px 6px rgba(0,0,0,.15)}
.gcell img{display:block;width:100%}
.gcell span{position:absolute;left:0;bottom:0;right:0;font-size:10px;color:#fff;background:rgba(0,0,0,.55);padding:1px 4px}
.gcell.none{outline:2px solid #b03a2e}
.tab{background:#fff;color:#1b1916}
.tab.on{background:#1b1916;color:#fff;border-color:#1b1916}
textarea{width:100%;min-height:70px;font:inherit;padding:8px;border:1px solid var(--line);border-radius:6px;resize:vertical}
#stage{background:#cfcabe;border-radius:8px;overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,.22);cursor:grab}
#stage.drag{cursor:grabbing}
canvas{display:block;width:100%;height:auto}
h2{font-size:19px;margin:0 0 2px}
.sub{color:#6b665c;font-size:13px;margin:0 0 12px}
.pics{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:8px;margin:0 0 14px}
.pic{position:relative;border:2px solid transparent;border-radius:6px;overflow:hidden;cursor:pointer;background:#ddd}
.pic img{display:block;width:100%;height:74px;object-fit:cover}
.pic.sel{border-color:#1f7a3f;box-shadow:0 0 0 3px rgba(31,122,63,.18)}
.pic .num{position:absolute;left:3px;top:2px;font-size:11px;color:#fff;background:rgba(0,0,0,.55);
          padding:0 4px;border-radius:3px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 12px}
input[type=range]{width:210px}
.note{color:#8a8478;font-size:12px}
footer{position:sticky;bottom:0;background:#fffdf8;border-top:1px solid var(--line);padding:9px 16px;font-size:13px}
#msg{color:#1f7a3f}
</style></head><body>
<header>
  <h1>Card studio</h1>
  <button id="tabFix" class="tab on">Fix a card</button>
  <button id="tabAll" class="tab">All cards</button>
  <span class="nav">
    <button id="prev" title="Previous card">← Prev</button>
    <select id="jump"></select>
    <button id="next" title="Next card">Next →</button>
  </span>
  <button id="mFull">Full art</button>
  <button id="mWin">Art window</button>
</header>
<main id="fixview">
  <div>
    <div id="stage"><canvas id="cv" width="745" height="1040"></canvas></div>
    <p class="note" id="room">Drag the picture to move it. Scroll to scale.</p>
  </div>
  <div>
    <h2 id="name">…</h2>
    <p class="sub" id="sub"></p>

    <h3 style="font-size:14px;margin:0 0 6px">Pictures for this card</h3>
    <div class="pics" id="pics"></div>
    <div class="row">
      <button id="up">Upload your own picture</button>
      <input type="file" id="file" accept="image/*" hidden>
      <button id="more">Get more pictures</button>
    </div>

    <div class="row">
      <span class="note">Scale</span>
      <input type="range" id="zoom" min="1" max="3" step="0.01" value="1">
      <span class="note" id="zval">1.00</span>
      <button id="auto">Automatic</button>
    </div>
    <div class="row">
      <button id="left">←</button><button id="up2">↑</button>
      <button id="down2">↓</button><button id="right">→</button>
    </div>
    <div class="row"><button id="save" style="background:#1b1916;color:#fff;padding:9px 16px">Save and rebuild</button></div>
    <p class="note" id="hint"></p>

    <h3 style="font-size:14px;margin:14px 0 6px">Your notes on this card</h3>
    <textarea id="note" placeholder="What is wrong? It is saved when you click the button."></textarea>
    <div class="row" style="margin-top:8px"><button id="saveNote">Save note</button></div>
  </div>
</main>
<div id="grid" style="display:none"></div>
<footer><span id="msg">Click a picture, move it, then save.</span></footer>
<script>
const $ = (id) => document.getElementById(id);
const cv = $('cv'), ctx = cv.getContext('2d');
let cards = [], i = 0, geo = null, pic = null, ov = null;
let W = 745, H = 1040, box = [0,0,745,1040], full = true, variant = 1, Fh = 1040;
let f = {x:0.5, y:0.3, zoom:1};

const pad = (n) => String(n).padStart(3,'0');

async function load(){
  cards = (await (await fetch('/cards')).json()).cards;
  $('jump').innerHTML = cards.map((c,idx)=>
    `<option value="${idx}">${pad(c.index)} ${c.display_name}${c.picked?'':'  (no picture yet)'}</option>`).join('');
  $('jump').onchange = () => { i = +$('jump').value; showGrid(false); open(); };
  const first = cards.findIndex(c => c.next);
  i = first >= 0 ? first : 0;
  $('jump').value = i;
  nav();
  open();
}

function nav(){
  $('prev').disabled = i <= 0;
  $('next').disabled = i >= cards.length - 1;
  $('jump').value = i;
}

function go(step){
  const n = Math.min(cards.length - 1, Math.max(0, i + step));
  if(n === i) return;
  i = n;
  nav();
  showGrid(false);
  open();
}

async function open(){
  const c = cards[i];
  geo = await (await fetch('/geom?n=' + c.index)).json();
  W = geo.w; H = geo.h; box = geo.box; full = geo.style === 'full';
  Fh = geo.full_h || H;
  f = {x: geo.x, y: geo.y, zoom: geo.zoom};
  variant = geo.variant;
  cv.width = W; cv.height = H;
  $('name').textContent = pad(c.index) + '  ' + geo.name;
  $('sub').textContent = 'real card: ' + geo.real;
  $('hint').textContent = full ? 'Picture covers the whole card.'
    : 'Picture sits in the art window only.';
  modeButtons();
  $('zoom').value = f.zoom; $('zval').textContent = f.zoom.toFixed(2);
  thumbnails(c.index);
  await graphics(c.index);
  const nt = await (await fetch('/notes?n=' + c.index)).json();
  $('note').value = nt.text || '';
}

function modeButtons(){
  $('mFull').className = full ? 'on' : '';
  $('mWin').className = full ? '' : 'on';
}

async function graphics(n){
  const o = new Image();
  o.onload = draw;
  o.src = '/overlay?n=' + n + '&t=' + Date.now();
  ov = o;
  const p = new Image();
  p.onload = draw;
  p.src = '/pic?n=' + n + '&v=' + variant + '&t=' + Date.now();
  pic = p;
}

function thumbnails(n){
  const box = $('pics');
  box.innerHTML = '';
  for(let v = 1; v <= 30; v++){
    const el = document.createElement('div');
    el.className = 'pic' + (v === variant ? ' sel' : '');
    el.dataset.v = v;
    el.innerHTML = `<img src="/pic?n=${n}&v=${v}" loading="lazy" alt=""><span class="num">${v}</span>`;
    el.onclick = () => choose(v);
    el.querySelector('img').onerror = () => el.remove();
    box.appendChild(el);
  }
}

function choose(v){
  variant = v;
  document.querySelectorAll('.pic').forEach(e => e.classList.toggle('sel', +e.dataset.v === v));
  const p = new Image();
  p.onload = draw;
  p.src = '/pic?n=' + cards[i].index + '&v=' + v + '&t=' + Date.now();
  pic = p;
}

function target(){
  return full ? [0, 0, W, Fh] : box;
}

function draw(){
  ctx.clearRect(0,0,W,H);
  ctx.fillStyle = '#c9c6bf'; ctx.fillRect(0,0,W,H);
  const t = target(), tw = t[2]-t[0], th = t[3]-t[1];
  if(pic && pic.complete && pic.naturalWidth){
    const iw = pic.naturalWidth, ih = pic.naturalHeight;
    const s = Math.max(tw/iw, th/ih) * f.zoom;
    const nw = iw*s, nh = ih*s;
    const left = t[0] + (nw-tw)*f.x, top = t[1] + (nh-th)*f.y;
    ctx.save();
    ctx.beginPath(); ctx.rect(t[0], t[1], tw, th); ctx.clip();
    ctx.drawImage(pic, -left, -top, nw, nh);
    ctx.restore();
    showRoom(Math.round(nw-tw), Math.round(nh-th));
  }
  if(ov && ov.complete && ov.naturalWidth) ctx.drawImage(ov, 0, 0, W, H);
}

function showRoom(sx, sy){
  const parts = [];
  parts.push(sx > 4 ? sx + ' px to move sideways' : 'no room sideways');
  parts.push(sy > 4 ? sy + ' px to move up and down' : 'no room up or down');
  $('room').textContent = 'Room: ' + parts.join(', ') +
    (sy > 4 ? '.' : ' — zoom in to get room up and down.');
}

let drag = null;
cv.onpointerdown = (e) => { if(!pic || !pic.naturalWidth) return;
  drag = {x:e.clientX, y:e.clientY, f:{...f}}; cv.setPointerCapture(e.pointerId); };
cv.onpointermove = (e) => {
  if(!drag) return;
  const t = target(), tw = t[2]-t[0], th = t[3]-t[1];
  const iw = pic.naturalWidth, ih = pic.naturalHeight;
  const s = Math.max(tw/iw, th/ih) * drag.f.zoom;
  const slackX = Math.max(1, iw*s - tw), slackY = Math.max(1, ih*s - th);
  const k = cv.getBoundingClientRect().width / W;
  f.x = clamp(drag.f.x - (e.clientX-drag.x)*k/slackX);
  f.y = clamp(drag.f.y - (e.clientY-drag.y)*k/slackY);
  draw();
};
cv.onpointerup = () => { drag = null; };
cv.onwheel = (e) => { e.preventDefault(); setZoom(f.zoom * (e.deltaY < 0 ? 1.06 : 1/1.06)); };

const clamp = (v) => Math.min(1, Math.max(0, v));
function setZoom(z){ f.zoom = Math.min(3, Math.max(1, +z)); $('zoom').value = f.zoom;
  $('zval').textContent = f.zoom.toFixed(2); draw(); }
function nudge(dx, dy){ f.x = clamp(f.x+dx); f.y = clamp(f.y+dy); draw(); }

$('prev').onclick = () => go(-1);
$('next').onclick = () => go(1);

$('zoom').oninput = (e) => setZoom(e.target.value);
$('auto').onclick = async () => {
  $('msg').textContent = 'Putting it back automatically…';
  const r = await post('/auto', {n: cards[i].index});
  $('msg').textContent = r.ok ? 'Card rebuilt.' : ('Failed: ' + (r.error||''));
  if(r.ok) await open();
};
$('left').onclick = ()=>nudge(-0.04,0);
$('right').onclick = ()=>nudge(0.04,0);
$('up2').onclick = ()=>nudge(0,-0.04);
$('down2').onclick = ()=>nudge(0,0.04);

$('mFull').onclick = () => setMode('full');
$('mWin').onclick = () => setMode('window');

async function setMode(style){
  $('msg').textContent = 'Switching…';
  const r = await post('/style', {n: cards[i].index, style: style});
  $('msg').textContent = r.ok ? 'Card rebuilt.' : ('Failed: ' + (r.error||''));
  if(r.ok){ full = style === 'full'; modeButtons(); await graphics(cards[i].index); }
}

$('save').onclick = async () => {
  $('msg').textContent = 'Saving…';
  const c = cards[i];
  const r = await post('/save', {n: c.index, x: f.x, y: f.y, zoom: f.zoom, v: variant});
  $('msg').textContent = r.ok ? 'Saved and rebuilt.' : ('Failed: ' + (r.error||''));
  if(r.ok){
    const card = cards.find(k => k.index === c.index); if(card){ card.picked = true; card.next = false; }
    await graphics(c.index);
  }
};

$('up').onclick = () => $('file').click();
$('file').onchange = async () => {
  const file = $('file').files[0];
  if(!file) return;
  $('msg').textContent = 'Uploading…';
  const r = await (await fetch('/upload?n=' + cards[i].index, {method:'POST',
      headers:{'Content-Type':'application/octet-stream'}, body:file})).json();
  if(!r.ok){ $('msg').textContent = 'Upload failed: ' + (r.error||''); return; }
  variant = r.variant;
  thumbnails(cards[i].index);
  choose(variant);
  $('msg').textContent = 'Picture added and chosen. Scale and move it, then save.';
};

async function post(url, body){
  return (await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body)})).json();
}

$('saveNote').onclick = async () => {
  const r = await post('/note', {n: cards[i].index, text: $('note').value});
  $('msg').textContent = r.ok ? 'Note saved.' : 'Note failed.';
};

$('more').onclick = async () => {
  $('more').disabled = true; $('more').textContent = 'Searching…';
  $('msg').textContent = 'Looking for more pictures, this takes about 30 seconds.';
  const r = await post('/more', {n: cards[i].index});
  $('more').disabled = false; $('more').textContent = 'Get more pictures';
  $('msg').textContent = r.ok ? 'New pictures added.' : ('Search failed: ' + (r.error||''));
  if(r.ok) thumbnails(cards[i].index);
};

function showGrid(on){
  $('grid').style.display = on ? 'grid' : 'none';
  $('fixview').style.display = on ? 'none' : 'grid';
  $('tabAll').className = on ? 'tab on' : 'tab';
  $('tabFix').className = on ? 'tab' : 'tab on';
  if(on) drawGrid();
}

async function drawGrid(){
  const g = $('grid');
  g.innerHTML = '';
  for(const c of cards){
    const el = document.createElement('div');
    el.className = 'gcell' + (c.picked ? '' : ' none');
    el.innerHTML = `<img loading="lazy" src="/thumb?n=${c.index}" alt=""><span>${pad(c.index)} ${c.display_name}</span>`;
    el.onclick = () => {
      i = cards.findIndex(k => k.index === c.index);
      nav();
      showGrid(false);
      open();
    };
    g.appendChild(el);
  }
}

$('tabFix').onclick = () => showGrid(false);
$('tabAll').onclick = () => showGrid(true);

document.onkeydown = (e) => {
  const k = e.key;
  if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(k)){
    e.preventDefault();
    nudge(k==='ArrowLeft'?-0.02:k==='ArrowRight'?0.02:0,
          k==='ArrowUp'?-0.02:k==='ArrowDown'?0.02:0);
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

    def _bytes(self, data, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            self.send_error(404)
            return
        self._bytes(data, ctype)

    def do_GET(self):
        path = self.path.split("?")[0]
        q = {}
        for part in self.path.split("?")[1:]:
            for kv in part.split("&"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    q[k] = v
        try:
            n = int(q.get("n", "0"))
        except ValueError:
            n = 0

        if path in ("/", "/index.html"):
            self._bytes(PAGE.encode(), "text/html; charset=utf-8")
        elif path == "/cards":
            picks = load_json(PICKS)
            out = [{"index": c["index"], "display_name": c["display_name"],
                    "picked": str(c["index"]) in picks,
                    "next": str(c["index"]) not in picks} for c in cards_list()]
            self._json({"cards": out})
        elif path == "/geom":
            if not card_of(n):
                self._json({"error": "bad card"}, 400)
                return
            g = dict(geometry(n))
            x, y, zoom = current_frame(n, g)
            g["x"], g["y"], g["zoom"] = x, y, zoom
            g["variant"] = int(load_json(PICKS).get(str(n), 1))
            g["full_h"] = g["h"]
            self._json(g)
        elif path == "/overlay":
            self._file(overlay(n), "image/png")
        elif path == "/pic":
            v = int(q.get("v", "1"))
            self._file(os.path.join(VAR_DIR, "%03d" % n, "%02d.jpg" % v), "image/jpeg")
        elif path == "/thumb":
            p = thumb(n)
            if p:
                self._file(p, "image/jpeg")
            else:
                self.send_error(404)
        elif path == "/card":
            self._file(os.path.join(OUT, "%03d.png" % n), "image/png")
        elif path == "/notes":
            self._json({"text": load_json(NOTES).get(str(n), "")})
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
            n = int(payload.get("n", 0))
            with LOCK:
                fr = load_json(FRAMING)
                fr[str(n)] = {"x": round(float(payload.get("x", 0.5)), 3),
                              "y": round(float(payload.get("y", 0.3)), 3),
                              "zoom": round(float(payload.get("zoom", 1.0)), 3)}
                save_json(FRAMING, fr)
                if payload.get("v"):
                    picks = load_json(PICKS)
                    picks[str(n)] = int(payload["v"])
                    save_json(PICKS, picks)
                GEOM.pop(n, None)
                ok, err = rebuild(n)
            self._json({"ok": ok, "error": None if ok else err})
        elif self.path == "/pick":
            n = int(payload.get("n", 0))
            v = int(payload.get("v", 1))
            with LOCK:
                picks = load_json(PICKS)
                picks[str(n)] = v
                save_json(PICKS, picks)
                ok, err = rebuild(n)
            self._json({"ok": ok, "error": None if ok else err})
        elif self.path == "/style":
            n = int(payload.get("n", 0))
            style = payload.get("style", "full")
            if style not in ("full", "window"):
                self._json({"ok": False, "error": "bad style"}, 400)
                return
            with LOCK:
                styles = load_json(STYLES)
                styles[str(n)] = style
                save_json(STYLES, styles)
                GEOM.pop(n, None)
                ok, err = rebuild(n)
            self._json({"ok": ok, "error": None if ok else err})
        elif self.path == "/note":
            n = int(payload.get("n", 0))
            text = (payload.get("text") or "").strip()
            with LOCK:
                notes = load_json(NOTES)
                if text:
                    notes[str(n)] = text
                else:
                    notes.pop(str(n), None)
                save_json(NOTES, notes)
            self._json({"ok": True})
        elif self.path == "/auto":
            n = int(payload.get("n", 0))
            with LOCK:
                fr = load_json(FRAMING)
                fr.pop(str(n), None)
                save_json(FRAMING, fr)
                GEOM.pop(n, None)
                ok, err = rebuild(n)
            self._json({"ok": ok, "error": None if ok else err})
        elif self.path == "/more":
            n = int(payload.get("n", 0))
            with LOCK:
                ok, err = more_pictures(n)
            self._json({"ok": ok, "error": None if ok else err})
        elif self.path.startswith("/upload"):
            q = self.path.split("?", 1)[1] if "?" in self.path else ""
            m = re.search(r"n=(\d+)", q)
            n = int(m.group(1)) if m else 0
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
            num = (max(pictures(n)) + 1) if pictures(n) else 1
            path = os.path.join(folder, "%02d.jpg" % num)
            im.save(path, "JPEG", quality=95)
            with LOCK:
                data = load_json(VARIANTS)
                entry = data.get(str(n), {"query": "uploaded", "variants": []})
                entry.setdefault("variants", []).append({
                    "file": os.path.relpath(path, ROOT), "source_url": "your own upload",
                    "page": None, "width": im.size[0], "height": im.size[1],
                    "query": "uploaded"})
                data[str(n)] = entry
                save_json(VARIANTS, data)
                picks = load_json(PICKS)
                picks[str(n)] = num
                save_json(PICKS, picks)
                ok, err = rebuild(n)
            self._json({"ok": True, "variant": num, "rebuild": ok, "error": None if ok else err})
        else:
            self.send_error(404)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8803
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("adjust page on http://127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
