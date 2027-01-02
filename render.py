import json, os, math, random, itertools, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

IST = timezone(timedelta(hours=5, minutes=30))
API = "https://api.football-data.org/v4/competitions/PL/"
FEED = "https://arseblog.news/feed/"
# Domestic cup ties are not in the free feed: add each one here (kick-off in UTC)
CUPS = [{"utcDate": "2027-01-08T19:45:00Z", "comp": "FA Cup", "home": False, "opp": "BRA"}]
TABS = ["HOME", "RACE", "xG", "EUROPE", "PAST", "CLOSE"]
BOXES = []

def get(url, headers={}):
    req = urllib.request.Request(url, headers={"User-Agent": "ck-dash", **headers})
    with urllib.request.urlopen(req, timeout=30) as r: return r.read()

def api(path):
    return json.loads(get(API + path, {"X-Auth-Token": os.environ["FOOTBALL_DATA_TOKEN"]}))

def european():
    try: return json.loads(get(API.replace("/PL/", "/CL/") + "matches", {"X-Auth-Token": os.environ["FOOTBALL_DATA_TOKEN"]}))["matches"]
    except Exception as e:
        print("Champions League fetch failed:", e); return []

def news():
    try: return [i.findtext("title").strip() for i in ET.fromstring(get(FEED)).iter("item")][:2]
    except Exception as e:
        print("news failed:", e); return []

def code(t): return t.get("tla") or t.get("shortName", "?")[:3].upper()
def when(m): return datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))
def done(m): return m["status"] in ("FINISHED", "AWARDED") and m["score"]["fullTime"]["home"] is not None

def result(m, tid):
    home = m["homeTeam"]["id"] == tid
    s = m["score"]["fullTime"]
    a, b = (s["home"], s["away"]) if home else (s["away"], s["home"])
    return "W" if a > b else "L" if a < b else "D", a, b, m["awayTeam" if home else "homeTeam"], home

def mine(matches, tid):
    return sorted([m for m in matches if tid in (m["homeTeam"]["id"], m["awayTeam"]["id"])], key=when)

class Page:
    def __init__(self, tab, title):
        self.im = Image.new("L", (800, 600), 255); self.d = ImageDraw.Draw(self.im); self.tab = tab; self.boxes = []; self.note = ""
        self.t(400, 8, title, True, "ma", 36); self.rule(56, 4)
    def t(self, x, y, s, bold=False, a="la", z=24, fill=0):
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono%s.ttf" % ("-Bold" if bold else ""), z)
        self.boxes.append((self.d.textbbox((x, y), s, font=f, anchor=a), s, z))
        self.d.text((x, y), s, font=f, fill=fill, anchor=a)
    def rule(self, y, h=2): self.d.rectangle([16, y, 783, y + h - 1], fill=0)
    def save(self, path, now):
        self.rule(458); self.t(16, 472, "Updated " + now.astimezone(IST).strftime("%a %d %b %H:%M IST") + self.note)
        for i, n in enumerate(TABS):
            x, on = 16 + i * 128, n == self.tab
            self.d.rectangle([x, 524, x + 128, 592], fill=0 if on else 255, outline=0, width=3)
            self.t(x + 64, 558, n, True, "mm", 24, 255 if on else 0)
        BOXES.append((self.tab, self.boxes))
        self.im.rotate(90, expand=True).save(path)

def upcoming(games, tid, now):
    return [m for m in mine(games, tid) if m["status"] in ("IN_PLAY", "PAUSED") or
            (m["status"] in ("SCHEDULED", "TIMED") and when(m) > now - timedelta(hours=3))]

def vs(m, tid):
    h = m["homeTeam"]["id"] == tid
    return f'{code(m["awayTeam" if h else "homeTeam"])} ({"H" if h else "A"})'

def form(matches, tid, home=None):
    """Points from the last five games as a percentage of the points on offer."""
    res = [result(m, tid) for m in mine(matches, tid) if done(m)]
    last = [r[0] for r in res if home is None or r[4] == home][-5:]
    if not last: return "-"
    return f'{100 * sum({"W": 3, "D": 1, "L": 0}[c] for c in last) / (3 * len(last)):.0f}'

def home(table, ars, matches, heads, now, europe=(), eu_table=()):
    p = Page("HOME", "THE ARSENAL")
    aid = ars["team"]["id"]
    cups = [{"utcDate": c["utcDate"], "status": "TIMED",
             "homeTeam": {"id": aid if c["home"] else 0, "tla": "ARS" if c["home"] else c["opp"]},
             "awayTeam": {"id": 0 if c["home"] else aid, "tla": c["opp"] if c["home"] else "ARS"}} for c in CUPS]
    games = matches + list(europe) + cups
    cols = [("#",36,"ra"),("CLUB",52,"la"),("P",174,"ra"),("GD",250,"ra"),("PTS",326,"ra")]
    for n, x, a in cols: p.t(x, 80, n, True, a)
    fx = (420, 516, 612)
    p.t(516, 64, "FORM %", True, "ma"); p.d.rectangle([386, 91, 646, 92], fill=0)
    for x, n in zip(fx, ("OVR", "HOME", "AWAY")): p.t(x, 96, n, True, "ma")
    p.t(668, 80, "NEXT", True); p.rule(128)
    rows = table[:5] if ars in table[:5] else table[:4] + [ars]
    for i, r in enumerate(rows):
        tid = r["team"]["id"]; y = 136 + i * 32; me = r is ars
        vals = [str(r["position"]), code(r["team"]), str(r["playedGames"]), f'{r["goalDifference"]:+d}', str(r["points"])]
        for (_, x, a), v in zip(cols, vals): p.t(x, y, v, me, a)
        for x, want in zip(fx, (None, True, False)): p.t(x, y, form(matches, tid, want), me, "ma")
        nxt = upcoming(games, tid, now)
        p.t(668, y, vs(nxt[0], tid) if nxt else "-", me)
    p.rule(298)
    res = [result(m, aid)[0] for m in mine(matches, aid) if done(m)]
    p.t(16, 308, "PL", True); p.t(60, 308, f'P{len(res)} W{res.count("W")} D{res.count("D")} L{res.count("L")}')
    p.d.rectangle([314, 308, 315, 334], fill=0); p.t(332, 308, "UCL", True)
    eu = upcoming(list(europe), aid, now)
    pos = next((r["position"] for r in eu_table if r["team"]["id"] == aid), None)
    stage = eu[0].get("stage", "LEAGUE_STAGE") if eu else "LEAGUE_STAGE"
    if stage != "LEAGUE_STAGE":
        where = {"PLAYOFFS": "play-off", "LAST_16": "last 16", "QUARTER_FINALS": "quarters",
                 "SEMI_FINALS": "semis", "FINAL": "final"}.get(stage, "knockout")
    elif pos:
        where = f'{pos}{"th" if 10 <= pos % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(pos % 10, "th")}'
    else:
        where = "n/a"
    p.t(388, 308, where + (f" · next {vs(eu[0], aid)}" if eu else ""))
    p.t(16, 340, "KICK-OFF", True)
    nxt = upcoming(games, aid, now)
    if nxt:
        m = nxt[0]
        when_ = "LIVE" if m["status"] in ("IN_PLAY", "PAUSED") else when(m).astimezone(IST).strftime("%a %d %b %H:%M IST")
        p.t(150, 340, f"{vs(m, aid)}  {when_}")
    p.rule(370); p.t(16, 374, "NEWS · Arseblog News", True)
    for i, h in enumerate(heads or ["Headlines unavailable"]):
        p.t(16, 402 + i * 27, "• " + (h if len(h) <= 50 else h[:49].rstrip() + "…"))
    return p

# Match model ported from github.com/Mintahandrews/football-predictor (MIT, Copyright (c) 2026 mintahandrews):
# Dixon-Coles fit with 365-day half-life, draw adjustment 0.15, and a 0.2 weight on last-6 form.
#
# MIT License
#
# Copyright (c) 2026 mintahandrews
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
def fit(games, now, iters=4000):
    ids = sorted({t for g in games for t in (g[1], g[2])}, key=str); ix = {t: i for i, t in enumerate(ids)}; n = len(ids)
    rows = [(ix[h], ix[a], x, y, 0.5 ** ((now - d).total_seconds() / 86400 / 365)) for d, h, a, x, y in games]
    W = sum(r[4] for r in rows)
    mh = sum(r[4] * r[2] for r in rows) / W; ma = sum(r[4] * r[3] for r in rows) / W
    p = [math.log((mh + ma) / 2), math.log(mh / ma)] + [0.0] * (2 * n)
    M = [0.0] * len(p); V = [0.0] * len(p); exp = math.exp
    for t in range(1, iters + 1):
        c, adv = p[0], p[1]; g = [0.0] * len(p)
        for h, a, x, y, w in rows:
            dh = w * (x - exp(c + p[2 + h] - p[2 + n + a] + adv)); da = w * (y - exp(c + p[2 + a] - p[2 + n + h]))
            g[0] += dh + da; g[1] += dh
            g[2 + h] += dh; g[2 + a] += da; g[2 + n + a] -= dh; g[2 + n + h] -= da
        step = 0.02 * (1 - 0.9 * (t - 1) / iters); b1 = 1 - 0.9 ** t; b2 = 1 - 0.999 ** t
        for i, gi in enumerate(g):
            M[i] = 0.9 * M[i] + 0.1 * gi; V[i] = 0.999 * V[i] + 0.001 * gi * gi
            p[i] += step * (M[i] / b1) / (math.sqrt(V[i] / b2) + 1e-8)
        for lo in (2, 2 + n):
            mean = sum(p[lo:lo + n]) / n
            p[lo:lo + n] = [v - mean for v in p[lo:lo + n]]
    return p[0], p[1], {t: p[2 + i] for t, i in ix.items()}, {t: p[2 + n + i] for t, i in ix.items()}

def title_odds(matches, history=(), sims=10000):
    """Fit the match model, then play out the unplayed league fixtures many times."""
    fin = [m for m in matches if done(m)]
    if not fin: return {}
    left = [m for m in matches if not done(m) and m["status"] != "CANCELLED"]
    now = max(when(m) for m in fin)
    key = {m[s]["id"]: m[s].get("name", m[s]["id"]) for m in matches for s in ("homeTeam", "awayTeam")}
    cur = [(when(m), key[m["homeTeam"]["id"]], key[m["awayTeam"]["id"]], m["score"]["fullTime"]["home"],
            m["score"]["fullTime"]["away"]) for m in fin]
    c, adv, att, dfn = fit([g for g in history if g[0] <= now] + cur, now)
    avg = sum(g[3] + g[4] for g in cur) / (2 * len(cur))
    def recent(t):
        last = sorted([g for g in cur if t in (g[1], g[2])], key=lambda g: g[0])[-6:]
        if not last: return 1, 1
        f = sum(g[3] if g[1] == t else g[4] for g in last) / len(last)
        a = sum(g[4] if g[1] == t else g[3] for g in last) / len(last)
        return tuple(min(2.0, max(0.4, v / avg)) for v in (f, a))
    F = {i: recent(k) for i, k in key.items()}
    pts = {i: [0] * sims for i in key}
    for m, g in zip(fin, cur):
        x, y = g[3], g[4]
        for i, f, a in ((m["homeTeam"]["id"], x, y), (m["awayTeam"]["id"], y, x)):
            v = (3 if f > a else int(f == a)) * 1000000 + (f - a) * 1000 + f
            pts[i] = [s + v for s in pts[i]]
    rng = random.Random(len(fin)); cells = [(i, j) for i in range(11) for j in range(11)]
    tau = {(0, 0): 1.15, (0, 1): 0.85, (1, 0): 0.85, (1, 1): 1.15}
    for m in left:
        h, a = m["homeTeam"]["id"], m["awayTeam"]["id"]
        lh = math.exp(c + att.get(key[h], 0) - dfn.get(key[a], 0) + adv) * (0.8 + 0.2 * math.sqrt(F[h][0] * F[a][1]))
        la = math.exp(c + att.get(key[a], 0) - dfn.get(key[h], 0)) * (0.8 + 0.2 * math.sqrt(F[a][0] * F[h][1]))
        ph = [math.exp(-lh) * lh ** i / math.factorial(i) for i in range(11)]
        pa = [math.exp(-la) * la ** i / math.factorial(i) for i in range(11)]
        cum = list(itertools.accumulate(ph[i] * pa[j] * tau.get((i, j), 1) for i, j in cells))
        for k, (i, j) in enumerate(rng.choices(cells, cum_weights=cum, k=sims)):
            pts[h][k] += (3 if i > j else int(i == j)) * 1000000 + (i - j) * 1000 + i
            pts[a][k] += (3 if j > i else int(i == j)) * 1000000 + (j - i) * 1000 + j
    wins = dict.fromkeys(key, 0.0)
    for k in range(sims):
        best = max(pts[i][k] for i in key); top = [i for i in key if pts[i][k] == best]
        for i in top: wins[i] += 1 / len(top)
    return {i: w / sims for i, w in wins.items()}

def past_games():
    """Last two seasons' results, so the model does not start each season blind."""
    y = (datetime.now(timezone.utc) - timedelta(days=200)).year
    out = []
    for s in (y - 2, y - 1):
        try:
            data = json.loads(get(f"https://raw.githubusercontent.com/openfootball/football.json/master/{s}-{str(s + 1)[2:]}/en.1.json"))
            for m in data["matches"]:
                sc = m.get("score"); ft = sc.get("ft") if isinstance(sc, dict) else sc
                if ft:
                    out.append((datetime.fromisoformat(m["date"] + "T15:00:00+00:00"), m["team1"], m["team2"], ft[0], ft[1]))
        except Exception as e:
            print("history fetch failed:", s, e)
    return out

def standings(matches):
    T = {}
    for m in matches:
        s = m["score"]["fullTime"]
        for side, f, g in (("homeTeam", s["home"], s["away"]), ("awayTeam", s["away"], s["home"])):
            r = T.setdefault(m[side]["id"], [0, 0, 0]); r[0] += 3 if f > g else f == g; r[1] += f - g; r[2] += f
    return sorted(T, key=lambda k: T[k], reverse=True)

def race(table, ars, matches, history=()):
    p = Page("RACE", "TITLE RACE · LAST 9")
    rows = table[:4] if ars in table[:4] else table[:3] + [ars]
    fin = [m for m in matches if done(m)]
    gw = max([m["matchday"] for m in fin], default=1); g0 = max(0, gw - 9); g1 = max(gw, g0 + 1)
    hist = {}
    for r in rows:
        tid = r["team"]["id"]; res = [(m["matchday"], result(m, tid)[0]) for m in mine(fin, tid)]
        hist[tid] = [(w, sum({"W": 3, "D": 1, "L": 0}[c] for d, c in res if d <= w)) for w in range(g0, g1 + 1)]
    vals = [v for h in hist.values() for _, v in h]
    lo = min(vals) // 5 * 5; hi = max(lo + 10, -(-max(vals) // 5) * 5)
    step = 5 if hi - lo <= 35 else 10
    hi = lo + -(-(hi - lo) // step) * step
    X = lambda g: 112 + (g - g0) * 518 / (g1 - g0); Y = lambda v: 394 - (v - lo) * 310 / (hi - lo)
    label = Image.new("L", (110, 32), 255)
    ImageDraw.Draw(label).text((55, 16), "POINTS", font=ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24), fill=0, anchor="mm")
    p.im.paste(label.rotate(90, expand=True), (16, 184))
    for v in range(lo, hi + 1, step):
        p.d.line([(112, Y(v)), (630, Y(v))], fill=170, width=1); p.t(100, Y(v), str(v), a="rm")
    for g in range(g1, g0, -(2 if g1 - g0 > 5 else 1)): p.t(X(g), 402, str(g), a="ma")
    p.t(371, 430, "GAMEWEEK", True, "ma")
    styles = {}
    others = [r for r in rows if r is not ars]
    for r, dash in zip(others, (22, 11, 4)): styles[r["team"]["id"]] = dash
    for r in others + [ars]:
        tid = r["team"]["id"]; pts = [(X(g), Y(v)) for g, v in hist[tid]]; run = 0
        for a, b in zip(pts, pts[1:]):
            if r is ars: p.d.line([a, b], fill=0, width=7); continue
            on = styles[tid]; L = max(1, ((b[0]-a[0])**2 + (b[1]-a[1])**2) ** .5)
            for j in range(int(L)):
                if (run + j) % (on + 7) < on:
                    cx, cy = a[0] + (b[0]-a[0])*j/L, a[1] + (b[1]-a[1])*j/L
                    p.d.ellipse([cx-1.5, cy-1.5, cx+1.5, cy+1.5], fill=0)
            run += int(L)
    ends = sorted(rows, key=lambda r: (-hist[r["team"]["id"]][-1][1], r is not ars))
    ys = []
    for r in ends: ys.append(max(Y(hist[r["team"]["id"]][-1][1]), ys[-1] + 30 if ys else 84))
    for r, ly in zip(ends, ys):
        tid = r["team"]["id"]; b = r is ars; x, y = X(g1), Y(hist[tid][-1][1])
        p.d.ellipse([x-6, y-6, x+6, y+6], fill=0); p.d.line([(x, y), (646, ly)], fill=120)
        dash = 99 if b else styles[tid]
        for j in range(30):
            if j % (dash + 7) < dash: p.d.rectangle([646+j, ly-(3 if b else 1), 647+j, ly+(3 if b else 1)], fill=0)
        p.t(684, ly, code(r["team"]), b, "lm"); p.t(786, ly, str(hist[tid][-1][1]), b, "rm")
    # a few games make promoted clubs look unbeatable, so wait until gameweek 6
    odds = title_odds(matches, history) if gw >= 6 else {}
    lead = table[0]["team"]
    if odds.get(lead["id"]) is not None:
        v = odds[lead["id"]] * 100; still = any(not done(m) for m in matches)
        shown = ">99%" if still and v > 99 else "<1%" if still and v < 1 else f"{v:.0f}%"
        p.d.rectangle([126, 88, 440, 160], fill=255, outline=0, width=2)
        p.t(140, 96, f"{code(lead)} TO WIN LEAGUE"); p.t(140, 126, f"{shown} · our model", True)
    return p

def build(st, matches, heads, now, out="public", europe=(), eu_table=(), history=()):
    table = next(s for s in st["standings"] if s["type"] == "TOTAL")["table"]
    ars = next(r for r in table if r["team"].get("tla") == "ARS")
    os.makedirs(out, exist_ok=True)
    home(table, ars, matches, heads, now, europe, eu_table).save(f"{out}/home.png", now)
    race(table, ars, matches, history).save(f"{out}/race.png", now)
    for tab, f, title in (("xG","xg","ARSENAL xG"), ("EUROPE","europe","CHAMPIONS LEAGUE"), ("PAST","past","PAST SEASONS")):
        p = Page(tab, title); p.t(400, 250, "Coming in the next build", a="ma"); p.save(f"{out}/{f}.png", now)
    Image.open(f"{out}/home.png").save(f"{out}/dash.png")

def european_table():
    try:
        d = json.loads(get(API.replace("/PL/", "/CL/") + "standings", {"X-Auth-Token": os.environ["FOOTBALL_DATA_TOKEN"]}))
        return next(s for s in d["standings"] if s["type"] == "TOTAL")["table"]
    except Exception as e:
        print("Champions League table failed:", e); return []

if __name__ == "__main__":
    build(api("standings"), api("matches")["matches"], news(), datetime.now(timezone.utc),
          europe=european(), eu_table=european_table(), history=past_games())
