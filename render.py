import json, os, urllib.request
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

IST = timezone(timedelta(hours=5, minutes=30))
API = "https://api.football-data.org/v4/competitions/PL/"
W, H = 800, 600                      # landscape canvas, rotated on save
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono%s.ttf"

def fetch(path):
    req = urllib.request.Request(API + path,
          headers={"X-Auth-Token": os.environ["FOOTBALL_DATA_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def when(m):
    return datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))

def code(team):
    return team.get("tla") or team.get("shortName", "?")[:3].upper()

def side(m, tid):
    home = m["homeTeam"]["id"] == tid
    return home, m["awayTeam" if home else "homeTeam"]

def last(matches, tid):
    done = [m for m in matches if m["status"] in ("FINISHED", "AWARDED")
            and tid in (m["homeTeam"]["id"], m["awayTeam"]["id"])]
    if not done: return "-"
    m = max(done, key=when)
    home, opp = side(m, tid)
    s = m["score"]["fullTime"]
    a, b = (s["home"], s["away"]) if home else (s["away"], s["home"])
    if a is None or b is None: return "-"
    return f'{"W" if a > b else "L" if a < b else "D"} {a}-{b} {code(opp)}'

def upcoming(matches, tid, now):
    live = ("IN_PLAY", "PAUSED")
    out = [m for m in matches if tid in (m["homeTeam"]["id"], m["awayTeam"]["id"])
           and (m["status"] in live or
                (m["status"] in ("SCHEDULED", "TIMED") and when(m) > now - timedelta(hours=3)))]
    return sorted(out, key=when)

def fixture(m, tid, fmt):
    home, opp = side(m, tid)
    tag = ("v " if home else "@ ") + code(opp)
    if m["status"] in ("IN_PLAY", "PAUSED"): return tag + " LIVE"
    return tag + " " + when(m).astimezone(IST).strftime(fmt)

def render(standings, matches, now):
    table = next(s for s in standings["standings"] if s["type"] == "TOTAL")["table"]
    ars = next(r for r in table if r["team"].get("tla") == "ARS")
    rows = table[:6]
    if ars not in rows: rows = table[:5] + [ars]
    im = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(im)
    boxes = []
    def text(x, y, s, size=24, bold=False, anchor="la"):
        font = ImageFont.truetype(FONT % ("-Bold" if bold else ""), size)
        boxes.append((d.textbbox((x, y), s, font=font, anchor=anchor), s, size))
        d.text((x, y), s, font=font, fill=0, anchor=anchor)
    def rule(y, t=2): d.rectangle([16, y, W - 17, y + t - 1], fill=0)

    text(16, 14, "ARSENAL & TITLE RACE", 32, True)
    rule(58, 3)
    # header, x position, right aligned?
    cols = [("#", 46, True), ("CLUB", 60, False), ("P", 158, True), ("GD", 222, True),
            ("PTS", 288, True), ("GAP", 354, True), ("LAST", 378, False), ("NEXT (IST)", 544, False)]
    for name, x, right in cols:
        text(x, 72, name, 24, True, "ra" if right else "la")
    rule(106)
    for i, r in enumerate(rows):
        y, tid, me = 118 + i * 44, r["team"]["id"], r is ars
        nxt = upcoming(matches, tid, now)
        gap = r["points"] - ars["points"]
        vals = [str(r["position"]), code(r["team"]), str(r["playedGames"]),
                f'{r["goalDifference"]:+d}' if r["goalDifference"] else "0",
                str(r["points"]), "--" if me else (f"{gap:+d}" if gap else "0"),
                last(matches, tid), fixture(nxt[0], tid, "%a %H:%M") if nxt else "-"]
        for (_, x, right), v in zip(cols, vals):
            text(x, y, v, 24, me, "ra" if right else "la")
    rule(384)
    text(16, 398, "ARSENAL: NEXT 3", 24, True)
    for i, m in enumerate(upcoming(matches, ars["team"]["id"], now)[:3]):
        text(16, 436 + i * 36, fixture(m, ars["team"]["id"], "%a %d %b  %H:%M"))
    rule(548)
    text(16, 562, "Updated " + now.astimezone(IST).strftime("%a %d %b %H:%M IST"))
    d.rectangle([652, 554, 783, 594], outline=0, width=3)
    text(718, 574, "CLOSE", 24, True, "mm")
    return im, boxes

def save(im, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    im.rotate(90, expand=True).save(path)

if __name__ == "__main__":
    im, _ = render(fetch("standings"), fetch("matches")["matches"], datetime.now(timezone.utc))
    save(im, "public/dash.png")
