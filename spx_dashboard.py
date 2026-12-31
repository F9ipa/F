# لوحة عقود SPX ببيانات CBOE المتأخرة ~15 دقيقة (للاستخدام الشخصي والتعليمي)
# التشغيل:  python spx_dashboard.py   ثم افتح  http://localhost:8000
import json, re, time, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = "https://cdn.cboe.com/api/global/delayed_quotes/"
cache = {"t": 0, "d": None}

def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["data"]

def ema(v, n):
    e, k = v[0], 2 / (n + 1)
    for x in v[1:]:
        e += k * (x - e)
    return e

def rsi(v, n=14):
    d = [b - a for a, b in zip(v, v[1:])][-n:]
    up, dn = sum(x for x in d if x > 0), -sum(x for x in d if x < 0)
    return 100 * up / (up + dn) if up + dn else 50

def frames():
    try:
        rows = get("charts/intraday/_SPX.json")
        closes = [float(r["price"]["close"]) for r in rows if r["price"]["close"]]
    except Exception:
        closes = []
    out = {}
    for m in (1, 5, 15, 30):
        c = closes[::-1][::m][::-1]
        if len(c) < 10:
            out[f"M{m}"] = {"side": "انتظار", "rsi": None}
            continue
        up, r = ema(c, 9) > ema(c, 21), rsi(c)
        side = "CALL" if up and r > 50 else "PUT" if not up and r < 50 else "انتظار"
        out[f"M{m}"] = {"side": side, "rsi": round(r)}
    return out

def analyze():
    d = get("options/_SPX.json")
    spot = float(d["current_price"])
    today = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%y%m%d")
    opts = []
    for o in d["options"]:
        m = re.match(r"[A-Z]+(\d{6})([CP])(\d{8})$", o["option"])
        if m and m[1] >= today:
            opts.append((m[1], m[2], int(m[3]) / 1000, o))
    exp = min(x[0] for x in opts)
    ks, vol = {}, {"C": 0, "P": 0}
    for e, cp, k, o in opts:
        if e != exp:
            continue
        s = ks.setdefault(k, {"k": k, "c": 0, "p": 0, "cm": 0, "pm": 0})
        g = (o["gamma"] or 0) * (o["open_interest"] or 0) * 100 * spot * spot * 0.01
        side = cp.lower()
        s[side] += g if cp == "C" else -g
        s[side + "m"] = ((o["bid"] or 0) + (o["ask"] or 0)) / 2
        vol[cp] += o["volume"] or 0
    all_k = sorted(ks.values(), key=lambda s: s["k"])
    call_wall = max(all_k, key=lambda s: s["c"])["k"]
    put_wall = min(all_k, key=lambda s: s["p"])["k"]
    run, flips, prev = 0, [], 0
    for s in all_k:
        run += s["c"] + s["p"]
        if prev and run * prev < 0:
            flips.append(s["k"])
        prev = run or prev
    flip = min(flips, key=lambda k: abs(k - spot)) if flips else None
    atm = min(all_k, key=lambda s: abs(s["k"] - spot))
    move = atm["cm"] + atm["pm"]
    tf = frames()
    n = {x: sum(f["side"] == x for f in tf.values()) for x in ("CALL", "PUT")}
    signal, target, stop = "انتظار", None, None
    above = [k for k in (call_wall, spot + move) if k > spot]
    below = [k for k in (put_wall, spot - move) if k < spot]
    step = atm["k"] // 5 * 5
    if n["CALL"] >= 3 and (flip is None or spot > flip):
        signal, target, stop = "CALL", min(above, default=None), step - 5
    elif n["PUT"] >= 3 and (flip is None or spot < flip):
        signal, target, stop = "PUT", max(below, default=None), step + 10
    near = sorted(sorted(all_k, key=lambda s: abs(s["k"] - spot))[:30], key=lambda s: -s["k"])
    total = vol["C"] + vol["P"] or 1
    return {"spot": spot, "exp": f"20{exp[:2]}-{exp[2:4]}-{exp[4:]}", "signal": signal,
            "target": target and round(target, 1), "stop": stop, "tf": tf,
            "callWall": call_wall, "putWall": put_wall, "flip": flip,
            "high": round(spot + move, 1), "low": round(spot - move, 1),
            "callPct": round(100 * vol["C"] / total), "strikes": near,
            "time": d.get("last_trade_time", "")}

PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>SPX</title>
<style>
body{margin:0 auto;max-width:520px;padding:12px;background:#071a20;color:#e8f3f2;font-family:Tahoma,sans-serif}
.box{border:1px solid #2b6b6d;border-radius:10px;padding:10px;margin:8px 0}
.row{display:flex;justify-content:space-between;gap:6px;margin:3px 0}
.CALL{color:#3fe0a8}.PUT{color:#ff6b85}
h1{margin:0;font-size:30px}
.s{display:grid;grid-template-columns:52px 1fr 70px;gap:8px;font-size:13px;direction:ltr;margin:2px 0}
.bar{height:14px;border-radius:3px}.atm{background:#ffffff22}
</style><div id="a">جاري التحميل…</div><script>
const f=x=>x??'—';
const row=(a,b,c='')=>`<div class="row"><span>${a}</span><b class="${c}">${f(b)}</b></div>`;
async function load(){
 try{
  const d=await (await fetch('/data')).json(); if(d.error) throw d.error;
  const max=Math.max(...d.strikes.map(s=>Math.abs(s.c+s.p)),1);
  const atm=d.strikes.reduce((a,b)=>Math.abs(b.k-d.spot)<Math.abs(a.k-d.spot)?b:a).k;
  a.innerHTML=`<div class="row"><h1>${d.spot}</h1><h1 class="${d.signal}">${d.signal}</h1></div>
  <small>متأخر ~15 دقيقة · ${d.time} · انتهاء ${d.exp}</small>
  <div class="box">${row('الهدف',d.target)}${row('الإلغاء',d.stop)}</div>
  <div class="box">${Object.entries(d.tf).map(([k,v])=>row(k+' (RSI '+f(v.rsi)+')',v.side,v.side)).join('')}</div>
  <div class="box">${row('حائط الكول',d.callWall,'CALL')}${row('حائط البوت',d.putWall,'PUT')}
  ${row('نقطة انقلاب القاما (تقريبية)',d.flip)}${row('أعلى المتوقع',d.high)}${row('أدنى المتوقع',d.low)}
  ${row('حجم الكول / البوت',d.callPct+'% / '+(100-d.callPct)+'%')}</div>
  <div class="box">${d.strikes.map(s=>{const n=s.c+s.p;return `<div class="s ${s.k==atm?'atm':''}"><b>${s.k}</b>
  <div><div class="bar" style="width:${Math.abs(n)/max*100}%;background:${n>0?'#1fae82':'#d9486a'}"></div></div>
  <span>${(n/1e6).toFixed(0)}M</span></div>`}).join('')}</div>`;
 }catch(e){a.textContent='تعذر جلب البيانات: '+e}
}
load();setInterval(load,60000);
</script></html>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        kind, body = "text/html", PAGE
        if self.path == "/data":
            kind = "application/json"
            try:
                if time.time() - cache["t"] > 55:
                    cache.update(d=analyze(), t=time.time())
                body = json.dumps(cache["d"])
            except Exception as e:
                body = json.dumps({"error": str(e)})
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    print("افتح http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
