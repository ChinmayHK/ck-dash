import json, os, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

IST = timezone(timedelta(hours=5, minutes=30))
API = "https://api.football-data.org/v4/competitions/PL/"
FEED = "https://arseblog.news/feed/"
TABS = ["HOME", "RACE", "xG", "EUROPE", "PAST", "CLOSE"]
BOXES = []

def get(url, headers={}):
    req = urllib.request.Request(url, headers={"User-Agent": "ck-dash", **headers})
    with urllib.request.urlopen(req, timeout=30) as r: return r.read()

def api(path):
    return json.loads(get(API + path, {"X-Auth-Token": os.environ["FOOTBALL_DATA_TOKEN"]}))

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
        self.im = Image.new("L", (800, 600), 255); self.d = ImageDraw.Draw(self.im); self.tab = tab; self.boxes = []
        self.t(400, 8, title, True, "ma", 36); self.rule(56, 4)
    def t(self, x, y, s, bold=False, a="la", z=24, fill=0):
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono%s.ttf" % ("-Bold" if bold else ""), z)
        self.boxes.append((self.d.textbbox((x, y), s, font=f, anchor=a), s, z))
        self.d.text((x, y), s, font=f, fill=fill, anchor=a)
    def rule(self, y, h=2): self.d.rectangle([16, y, 783, y + h - 1], fill=0)
    def save(self, path, now):
        self.rule(458); self.t(16, 472, "Updated " + now.astimezone(IST).strftime("%a %d %b %H:%M IST"))
        for i, n in enumerate(TABS):
            x, on = 16 + i * 128, n == self.tab
            self.d.rectangle([x, 524, x + 128, 592], fill=0 if on else 255, outline=0, width=3)
            self.t(x + 64, 558, n, True, "mm", 24, 255 if on else 0)
        BOXES.append((self.tab, self.boxes))
        self.im.rotate(90, expand=True).save(path)

def home(table, ars, matches, heads, now):
    p = Page("HOME", "THE ARSENAL")
    cols = [("#",50,"ra"),("CLUB",66,"la"),("P",180,"ra"),("GD",262,"ra"),("PTS",346,"ra"),("GAP",428,"ra"),("LAST",466,"la")]
    for n, x, a in cols: p.t(x, 68, n, True, a)
    p.rule(100)
    rows = table[:5] if ars in table[:5] else table[:4] + [ars]
    for i, r in enumerate(rows):
        tid = r["team"]["id"]; played = [m for m in mine(matches, tid) if done(m)]
        last = "-"
        if played:
            res, a, b, opp, _ = result(played[-1], tid); last = f"{res} {a}-{b} {code(opp)}"
        gap = r["points"] - ars["points"]
        vals = [str(r["position"]), code(r["team"]), str(r["playedGames"]), f'{r["goalDifference"]:+d}',
                str(r["points"]), "--" if r is ars else f"{gap:+d}", last]
        for (_, x, a), v in zip(cols, vals): p.t(x, 108 + i * 36, v, r is ars, a)
    p.rule(298)
    aid = ars["team"]["id"]
    nxt = [m for m in mine(matches, aid) if m["status"] in ("IN_PLAY", "PAUSED") or
           (m["status"] in ("SCHEDULED", "TIMED") and when(m) > now - timedelta(hours=3))]
    p.t(16, 308, "NEXT", True)
    if nxt:
        m = nxt[0]; h = m["homeTeam"]["id"] == aid
        tag = ("v " if h else "@ ") + code(m["awayTeam" if h else "homeTeam"])
        p.t(120, 308, tag + ("   LIVE" if m["status"] in ("IN_PLAY", "PAUSED") else when(m).astimezone(IST).strftime("   %a %d %b   %H:%M IST")))
    p.rule(342); p.t(16, 352, "NEWS · Arseblog News", True)
    for i, h in enumerate(heads or ["Headlines unavailable"]):
        p.t(16, 386 + i * 32, "• " + (h if len(h) <= 50 else h[:49].rstrip() + "…"))
    return p

def standings(matches):
    T = {}
    for m in matches:
        s = m["score"]["fullTime"]
        for side, f, g in (("homeTeam", s["home"], s["away"]), ("awayTeam", s["away"], s["home"])):
            r = T.setdefault(m[side]["id"], [0, 0, 0]); r[0] += 3 if f > g else f == g; r[1] += f - g; r[2] += f
    return sorted(T, key=lambda k: T[k], reverse=True)

def race(table, ars, matches):
    p = Page("RACE", "TITLE RACE")
    rows = table[:4] if ars in table[:4] else table[:3] + [ars]
    fin = [m for m in matches if done(m)]
    weeks = sorted({m["matchday"] for m in fin})
    order = [standings([m for m in fin if m["matchday"] <= w]) for w in weeks]
    hist = {r["team"]["id"]: [o.index(r["team"]["id"]) + 1 if r["team"]["id"] in o else len(o) + 1 for o in order] for r in rows}
    if weeks:
        mx = max(4, max(max(v) for v in hist.values()))
        X = lambda i: 70 + i * 580 / max(len(weeks) - 1, 1)
        Y = lambda n: 86 + (n - 1) * 168 / (mx - 1)
        p.t(44, Y(1), "1", a="rm"); p.t(44, Y(mx), str(mx), a="rm")
        others = [r for r in rows if r is not ars]
        for r in others + [ars]:
            tid = r["team"]["id"]; pts = [(X(i), Y(n)) for i, n in enumerate(hist[tid])]
            on = 8 if r is ars else [20, 12, 6][others.index(r)]
            run = 0
            for a, b in zip(pts, pts[1:]):
                if r is ars: p.d.line([a, b], fill=0, width=7); continue
                L = max(1, ((b[0]-a[0])**2 + (b[1]-a[1])**2) ** .5)
                for j in range(int(L)):
                    if (run + j) % (on + 7) < on:
                        p.d.point([(a[0]+(b[0]-a[0])*j/L, a[1]+(b[1]-a[1])*j/L + k) for k in (-1, 0, 1)], fill=0)
                run += int(L)
        ends = sorted(rows, key=lambda r: hist[r["team"]["id"]][-1])
        ly = 0
        for r in ends:
            x, y = X(len(weeks) - 1), Y(hist[r["team"]["id"]][-1]); ly = max(y, ly + 28, 86)
            p.d.ellipse([x-7, y-7, x+7, y+7], fill=0); p.d.line([(x, y), (x+26, ly)], fill=0)
            p.t(x + 32, ly, code(r["team"]), r is ars, "lm")
    p.rule(276)
    p.t(16, 284, "CLUB", True); p.t(190, 284, "PTS", True, "ra"); p.t(240, 284, "LAST 5", True); p.rule(316)
    for i, r in enumerate(rows):
        tid = r["team"]["id"]; y = 324 + i * 32
        form = [result(m, tid)[0] for m in mine(matches, tid) if done(m)][-5:]
        p.t(16, y, code(r["team"]), r is ars); p.t(190, y, str(r["points"]), r is ars, "ra"); p.t(240, y, " ".join(form), r is ars)
    return p

def build(st, matches, heads, now, out="public"):
    table = next(s for s in st["standings"] if s["type"] == "TOTAL")["table"]
    ars = next(r for r in table if r["team"].get("tla") == "ARS")
    os.makedirs(out, exist_ok=True)
    home(table, ars, matches, heads, now).save(f"{out}/home.png", now)
    race(table, ars, matches).save(f"{out}/race.png", now)
    for tab, f, title in (("xG","xg","ARSENAL xG"), ("EUROPE","europe","CHAMPIONS LEAGUE"), ("PAST","past","PAST SEASONS")):
        p = Page(tab, title); p.t(400, 250, "Coming in the next build", a="ma"); p.save(f"{out}/{f}.png", now)
    Image.open(f"{out}/home.png").save(f"{out}/dash.png")

if __name__ == "__main__":
    build(api("standings"), api("matches")["matches"], news(), datetime.now(timezone.utc))
