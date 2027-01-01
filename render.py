import json, os, math, random, itertools, urllib.request, xml.etree.ElementTree as ET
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

def title_odds(matches, sims=10000):
    """Play out the unplayed fixtures many times. Each club's attack and defence come from
    this season's goals, pulled towards the league average while games are few."""
    fin = [m for m in matches if done(m)]
    left = [m for m in matches if not done(m) and m["status"] != "CANCELLED"]
    ids = sorted({m[k]["id"] for m in matches for k in ("homeTeam", "awayTeam")})
    n, gf, ga, pts, hg, ag = ({i: 0 for i in ids} for _ in range(6))
    for m in fin:
        h, a = m["homeTeam"]["id"], m["awayTeam"]["id"]; x, y = m["score"]["fullTime"]["home"], m["score"]["fullTime"]["away"]
        for t, f, c in ((h, x, y), (a, y, x)):
            n[t] += 1; gf[t] += f; ga[t] += c; pts[t] += 3 if f > c else int(f == c)
    home_avg = (sum(m["score"]["fullTime"]["home"] for m in fin) + 1.5 * 40) / (len(fin) + 40)
    away_avg = (sum(m["score"]["fullTime"]["away"] for m in fin) + 1.2 * 40) / (len(fin) + 40)
    avg, k = (home_avg + away_avg) / 2, 8
    att = {t: (gf[t] + k * avg) / (n[t] + k) / avg for t in ids}
    dfn = {t: (ga[t] + k * avg) / (n[t] + k) / avg for t in ids}
    rng = random.Random(len(fin))
    def draw(lam):
        w = [math.exp(-lam) * lam ** g / math.factorial(g) for g in range(11)]
        return rng.choices(range(11), cum_weights=list(itertools.accumulate(w)), k=sims)
    score = {t: [pts[t] * 1000000 + (gf[t] - ga[t]) * 1000 + gf[t]] * sims for t in ids}
    for m in left:
        h, a = m["homeTeam"]["id"], m["awayTeam"]["id"]
        for i, (x, y) in enumerate(zip(draw(home_avg * att[h] * dfn[a]), draw(away_avg * att[a] * dfn[h]))):
            score[h][i] += (3000000 if x > y else 1000000 if x == y else 0) + (x - y) * 1000 + x
            score[a][i] += (3000000 if y > x else 1000000 if x == y else 0) + (y - x) * 1000 + y
    wins = {t: 0.0 for t in ids}
    for i in range(sims):
        best = max(score[t][i] for t in ids); top = [t for t in ids if score[t][i] == best]
        for t in top: wins[t] += 1 / len(top)
    return {t: wins[t] / sims for t in ids}, bool(left)

def pct(p, open_season):
    v = p * 100
    if open_season and v > 99: return ">99%"
    if open_season and v < 1: return "<1%"
    return f"{v:.0f}%"

def race(table, ars, matches):
    p = Page("RACE", "TITLE RACE · POINTS")
    rows = table[:4] if ars in table[:4] else table[:3] + [ars]
    hist = {}
    for r in rows:
        tid = r["team"]["id"]; tot = [0]
        for m in mine(matches, tid):
            if done(m): tot.append(tot[-1] + {"W": 3, "D": 1, "L": 0}[result(m, tid)[0]])
        hist[tid] = tot
    games = max(1, max(len(h) for h in hist.values()) - 1)
    top = max(h[-1] for h in hist.values())
    step = 5 if top <= 30 else 10 if top <= 60 else 20
    mx = max(step, -(-top // step) * step)
    X = lambda g: 70 + g * 486 / games
    Y = lambda v: 420 - v * 336 / mx
    for v in range(0, mx + 1, step):
        p.d.line([(70, Y(v)), (556, Y(v))], fill=170, width=1)
        p.t(60, Y(v), str(v), a="rm")
    every = 1 if games <= 8 else 5
    for g in sorted({1, games, *range(every, games - 2, every)}):
        p.t(X(g), 428, str(g), a="ma")
    p.t(574, 428, "GAMES")
    others = [r for r in rows if r is not ars]
    for r in others + [ars]:
        tid = r["team"]["id"]; pts = [(X(g), Y(v)) for g, v in enumerate(hist[tid])]
        run = 0
        for a, b in zip(pts, pts[1:]):
            if r is ars: p.d.line([a, b], fill=0, width=7); continue
            on = [22, 11, 4][others.index(r)]
            L = max(1, ((b[0]-a[0])**2 + (b[1]-a[1])**2) ** .5)
            for j in range(int(L)):
                if (run + j) % (on + 7) < on:
                    p.d.ellipse([a[0]+(b[0]-a[0])*j/L-1.5, a[1]+(b[1]-a[1])*j/L-1.5, a[0]+(b[0]-a[0])*j/L+1.5, a[1]+(b[1]-a[1])*j/L+1.5], fill=0)
            run += int(L)
    ends = sorted(rows, key=lambda r: (-hist[r["team"]["id"]][-1], r is not ars))
    ys = []
    for r in ends:
        ys.append(max(Y(hist[r["team"]["id"]][-1]), (ys[-1] + 30) if ys else 106))
    odds, still_open = title_odds(matches)
    p.t(686, 68, "PTS", True); p.t(786, 68, "WIN", True, "ra")
    for r, ly in zip(ends, ys):
        h = hist[r["team"]["id"]]; x, y = X(len(h) - 1), Y(h[-1])
        p.d.ellipse([x-6, y-6, x+6, y+6], fill=0)
        # a short piece of the club's line style leads into its label
        gap = 99 if r is ars else [22, 11, 4][others.index(r)]
        p.d.line([(x, y), (586, ly)], fill=120, width=1)
        for j in range(0, 30):
            if j % (gap + 7) < gap: p.d.rectangle([586+j, ly-(3 if r is ars else 1), 587+j, ly+(3 if r is ars else 1)], fill=0)
        b = r is ars
        p.t(624, ly, code(r["team"]), b, "lm"); p.t(727, ly, str(h[-1]), b, "rm")
        p.t(786, ly, pct(odds[r["team"]["id"]], still_open), b, "rm")
    p.note = " · WIN: our model"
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
