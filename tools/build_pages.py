"""Build the opponent and season pages, their hub pages, sitemap.xml and robots.txt.

Usage (from the repo root): python3 -I tools/build_pages.py
Reads data/allgames.json plus the season table (SCSV) and titles from tools/page-source.html,
data/stories.json and data/records.json, and writes vs/, seasons/, stories/, players/, trivia/, coaches/ (hub plus one page per
coach with 2+ seasons), bowls/, national-championships/, sec-championships/, on-this-day/, sitemap.xml and robots.txt.
It also makes games/ and records/ from the built index.html (same page, other sections shown), so run it
AFTER build_site.py has refreshed index.html. Run it after every weekly update.
"""
import json, re, os, shutil, html, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://thecrimsonledger.com"
games = json.load(open(os.path.join(ROOT, "data/allgames.json")))
src = open(os.path.join(ROOT, "tools/page-source.html")).read()

# ---------- data ----------
scsv = re.search(r"const SCSV=`(.*?)`", src, re.S).group(1).strip().splitlines()
SEASONS = {}
for r in scsv:
    c = r.split(",")
    SEASONS[int(c[0])] = dict(year=int(c[0]), coach=c[1], w=int(c[2]), l=int(c[3]), t=int(c[4]),
                              cw=c[5], cl=c[6], ct=c[7], post=c[8], ap=c[9], vac=bool(c[10].strip()) if len(c) > 10 else False)
SCHED = json.loads(re.search(r"const SCHED=(\[.*?\]);", src).group(1))
TITLES = {int(y) for y in re.findall(r"\[(\d{4}),\"[A-Za-z]+\"\]", re.search(r"const TITLES=\[(.*?)\];", src).group(1))}

G = [dict(d=g[0], s=g[1], opp=g[2], loc=g[3], res=g[4], a=g[5], o=g[6], conf=bool(g[7]), note=g[8], city=g[9], flag=g[10]) for g in games]
for g in G:
    g["coach"] = SEASONS.get(g["s"], {}).get("coach", "")
NICK = json.loads(re.search(r"const NICK=(\{.*?\});", src).group(1))

# ---------- postseason helpers: bowls, playoff rounds, title games, conference titles ----------
# Bowls that changed names count as one bowl (checked against each bowl's own history, Dec 2026).
BOWL_LINEAGE = {"Hall of Fame Bowl": "ReliaQuest Bowl", "Outback Bowl": "ReliaQuest Bowl", "Capital One Bowl": "Citrus Bowl"}
BOWL_FORMER = {"ReliaQuest Bowl": "Played in Tampa. It was called the Hall of Fame Bowl from 1986 to 1995 and the Outback Bowl from 1996 to 2022.",
               "Citrus Bowl": "Played in Orlando. It was called the Florida Citrus Bowl from 1983 to 2002 and the Capital One Bowl from 2003 to 2014."}
TITLE_GAMES = {"BCS Championship", "College Football Playoff Championship"}
def bowl_of(g): return BOWL_LINEAGE.get(g["note"], g["note"]) if g["note"].endswith(" Bowl") else None
def is_bowl_game(g): return bool(bowl_of(g)) or g["note"] in TITLE_GAMES   # campus playoff games are not bowls
ROUND = {}   # date -> playoff round, from the season table's postseason text, e.g. "W Cotton (CFP semi)"
for y_, S_ in SEASONS.items():
    for seg in S_["post"].split(";"):
        m = re.match(r"\s*[WLT] (.+?) \((CFP [^)]+)\)", seg)
        if m:
            for g in G:
                if g["s"] == y_ and g["note"] in (m.group(1) + " Bowl", m.group(1)):
                    ROUND[g["d"]] = {"CFP semi": "CFP semifinal", "CFP QF": "CFP quarterfinal"}.get(m.group(2), m.group(2))
for g in G:
    if g["note"] == "College Football Playoff": ROUND[g["d"]] = "CFP first round"
    if g["note"] == "College Football Playoff Championship": ROUND[g["d"]] = "CFP title game"
def is_cfp(g): return g["d"] in ROUND
TITLES |= {g["s"] for g in G if g["note"] in TITLE_GAMES and g["res"] == "W"}
# SEC titles before the title game began in 1992 (decided by standings); since then, a win in the SEC Championship Game.
SEC_TITLES_STANDINGS = [1933, 1934, 1937, 1945, 1953, 1961, 1964, 1965, 1966, 1971, 1972, 1973, 1974, 1975, 1977, 1978, 1979, 1981, 1989]
SEC_TITLES = sorted(set(SEC_TITLES_STANDINGS) | {g["s"] for g in G if g["note"] == "SEC Championship" and g["res"] == "W"})
_cseasons = {}
for y_, S_ in SEASONS.items():
    if any(g["s"] == y_ for g in G): _cseasons[S_["coach"]] = _cseasons.get(S_["coach"], 0) + 1
COACH_PAGES = {c for c, k in _cseasons.items() if k >= 2}   # one-season coaches are covered by their season page

def slug(o):
    o = o.lower().replace("&", "and")
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", o))

E = html.escape
MON = ["Jan.", "Feb.", "March", "April", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
def fdate(d):
    y, m, dd = d.split("-"); return f"{MON[int(m)-1]} {int(dd)}, {y}"
def rec(w, l, t): return f"{w}–{l}" + (f"–{t}" if t else "")
def site_txt(g):
    return {"H": "Home", "A": "Away"}.get(g["loc"], g["city"] or "Neutral")
def score(g): return f"{g['a']}–{g['o']}"
def wl(gs):
    w = sum(g["res"] == "W" for g in gs); l = sum(g["res"] == "L" for g in gs); return w, l, len(gs) - w - l

# ---------- site nav: one copy, kept in tools/page-source.html between the SITENAV markers ----------
NAV_HTML = re.search(r"<!--SITENAV:START-->\n(.*?)<!--SITENAV:END-->", src, re.S).group(1)
NAV_CSS = re.search(r"/\* SITENAV-CSS:START.*?\*/\n(.*?)/\* SITENAV-CSS:END \*/", src, re.S).group(1)
NAV_JS = '<script>document.addEventListener("click",e=>{document.querySelectorAll(".snm[open]").forEach(d=>{if(!d.contains(e.target))d.open=false})})</script>'
SECTIONS = ["/games/", "/stories/", "/players/", "/trivia/", "/vs/", "/seasons/", "/records/", "/coaches/", "/bowls/", "/national-championships/", "/on-this-day/"]
def nav_for(path):
    cur = next((x for x in SECTIONS if path.startswith(x)), None)
    h = NAV_HTML
    if cur: h = h.replace(f'href="{cur}"', f'href="{cur}" aria-current="page"')
    return h + NAV_JS
NL_HTML = re.search(r"<!--NEWSLETTER:START-->\n(.*?)<!--NEWSLETTER:END-->", src, re.S).group(1)
NL_CSS = re.search(r"/\* NEWSLETTER-CSS:START \*/\n(.*?)/\* NEWSLETTER-CSS:END \*/", src, re.S).group(1)
FOOT_NAV = re.search(r'(<nav class="sfl".*?</nav>)', src, re.S).group(1)

# ---------- page shell ----------
CSS = """:root{--bg:#EEF0EE;--surface:#fff;--fg:#1A1C1D;--muted:#5F6567;--line:#D0D5D6;--crim:#9E1B32;--board:#17191A;--boardfg:#F2F2F0;--gold:#E9B44C;
--display:"Big Shoulders Display","Arial Narrow",Impact,sans-serif;--body:"Source Serif 4",Georgia,serif;--mono:"IBM Plex Mono",ui-monospace,Menlo,monospace;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#111314;--surface:#1B1E1F;--fg:#E8EAEA;--muted:#9BA2A4;--line:#30353A;--crim:#EC6A80;--board:#08090A;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.55 var(--body)}
.wrap{max-width:1080px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.hero{background:var(--board);color:var(--boardfg);padding:36px 0 34px}
.crumbs{font:600 12px/1.4 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--gold)}.crumbs a{color:var(--gold);text-decoration:none}
h1{font:800 clamp(38px,7vw,72px)/.95 var(--display);text-transform:uppercase;margin:12px 0 14px}
.lede{max-width:62ch;color:#C9CDCD;margin:0;font-size:18px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:26px}
.tile{border-top:3px solid var(--gold);background:rgba(255,255,255,.05);padding:12px 14px}
.tile b{display:block;font:800 30px/1.1 var(--display);color:#fff}.tile span{font:600 11px/1.3 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:#A3A9AB}
main{padding:10px 0 40px}
h2{font:800 clamp(28px,4.5vw,40px)/1 var(--display);text-transform:uppercase;margin:44px 0 16px;padding-bottom:10px;border-bottom:3px solid var(--fg);position:relative}
.tbl{overflow-x:auto;background:var(--surface);border:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{font:600 11px/1.2 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);background:var(--surface);position:sticky;top:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}td.wrap-ok{white-space:normal;min-width:180px}
.W{color:#1F7A44;font-weight:600}.L{color:var(--crim);font-weight:600}.T{color:var(--muted);font-weight:600}
@media (prefers-color-scheme:dark){.W{color:#5CC98A}}
tr.title td{background:rgba(233,180,76,.12)}
a{color:inherit}td a{text-decoration-color:var(--line);text-underline-offset:3px}td a:hover{text-decoration-color:var(--crim)}
.note{color:var(--muted);font-size:14px;margin:12px 0 0}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.fact{background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--crim);padding:14px 16px}
.fact span{display:block;font:600 11px/1.3 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-bottom:4px}
.pn{display:flex;justify-content:space-between;gap:12px;margin-top:28px;font:600 13px/1 var(--mono);letter-spacing:.06em;text-transform:uppercase}
.pn a{text-decoration:none;padding:12px 0}.pn a:hover{color:var(--crim)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px}
.grid a{display:block;background:var(--surface);border:1px solid var(--line);padding:10px 12px;text-decoration:none}
.grid a:hover{border-color:var(--crim)}.grid small{display:block;color:var(--muted);font:12px/1.4 var(--mono)}
.cta{display:inline-block;margin-top:22px;font:600 13px/1 var(--mono);letter-spacing:.08em;text-transform:uppercase;text-decoration:none;padding:13px 18px;background:#9E1B32;color:#fff}
footer{color:var(--muted);font-size:14px;padding:36px 0 44px;border-top:1px solid var(--line)}
@media (max-width:560px){h1{margin-top:8px}}
"""
CSS += """
.story{max-width:68ch;margin:0 auto}.story p{margin:0 0 1.1em;font-size:19px;line-height:1.65}
.story h2{font-size:clamp(24px,4vw,32px);margin:38px 0 14px}
.story p:first-of-type::first-letter{float:left;font:900 74px/.8 var(--display);color:var(--crim);margin:6px 10px 0 0}
.kicker{font:600 12px/1.4 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:30px 0 0}
.src{max-width:68ch;margin:36px auto 0;font-size:14px;color:var(--muted)}.src ol{padding-left:20px}.src a{text-underline-offset:3px}
.more{max-width:68ch;margin:28px auto 0}
.pf{display:flex;flex-wrap:wrap;gap:10px;margin:28px 0 12px}.pf input,.pf select{font:15px var(--mono);padding:10px 12px;border:1px solid var(--line);background:var(--surface);color:var(--fg);border-radius:2px;min-width:0}
.pf input{flex:1 1 200px}.chips{display:flex;flex-wrap:wrap;gap:8px}
.chips button{font:600 12px/1 var(--mono);letter-spacing:.08em;text-transform:uppercase;padding:9px 12px;border:1px solid var(--line);background:var(--surface);color:var(--fg);border-radius:2px;cursor:pointer}
.chips button[aria-pressed="true"]{background:var(--fg);color:var(--bg);border-color:var(--fg)}
[hidden]{display:none!important}
"""
CSS += NAV_CSS + NL_CSS + """
.nlwrap{margin-top:48px}.nl .label{font:600 12px/1.3 var(--mono);letter-spacing:.12em;text-transform:uppercase}.nl h2{border:0;padding:0;margin:6px 0 10px}
.chart{background:var(--surface);border:1px solid var(--line);padding:16px;margin-top:28px}.chartbox{overflow-x:auto}.chartbox svg{display:block;width:100%;height:auto}
.legend{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;font:13px var(--mono);margin-bottom:10px}.legend .lg{color:var(--muted);font-size:12px}
.sw{display:inline-block;width:10px;height:10px;margin-right:6px;vertical-align:-1px}.sw.t{background:var(--gold)}.sw.r{background:var(--crim)}
.ax{fill:var(--muted);font:11px var(--mono)}.gl{stroke:var(--line);stroke-width:1}.bar{fill:var(--crim);opacity:.75}.bar.t{fill:var(--gold);opacity:1}.chart a:hover .bar{opacity:1;stroke:var(--fg);stroke-width:1}
@media (max-width:560px){.ax{font-size:28px}.ay{display:none}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.tile:last-child:nth-child(odd){grid-column:1/-1}}
.ibnext{display:grid;gap:4px;margin-top:28px;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--gold);padding:16px 18px}
.ibnext>span{font:600 11px/1.3 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}.ibnext b{font:800 30px/1.1 var(--display);text-transform:uppercase}.ibnext small{font:13px/1.4 var(--mono);color:var(--muted)}
.story.ib{max-width:68ch;margin:0}.story.ib p:first-of-type::first-letter{float:none;font:inherit;color:inherit;margin:0}
.lms-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.lm{background:var(--surface);border:1px solid var(--line);padding:16px 18px;display:grid;gap:8px;align-content:start}
.lmh{display:flex;align-items:baseline;gap:12px}.lmh span{font:600 13px/1 var(--mono);color:var(--crim)}.lmh b{font:800 24px/1.05 var(--display);text-transform:uppercase}
.lms{font:600 12px/1.4 var(--mono)}.lm p{margin:0;font-size:16px;line-height:1.55}.lm a{font:600 12px/1 var(--mono);letter-spacing:.06em;text-transform:uppercase;text-decoration:none;color:var(--crim);padding-top:4px}
.dec{background:var(--surface);border:1px solid var(--line);padding:16px 18px}.dec .legend{margin-bottom:12px}.sw.w{background:#1F7A44}.sw.l{background:var(--line)}
.dr{display:grid;grid-template-columns:56px 1fr 72px;gap:12px;align-items:center;padding:5px 0;font:13px var(--mono)}
.db{display:flex;height:14px;background:var(--bg)}.db i{display:block}.db .w{background:#1F7A44}.db .l{background:var(--line)}.db .t{background:var(--gold)}
.dn{text-align:right;font-variant-numeric:tabular-nums}
@media (prefers-color-scheme:dark){.db .w,.sw.w{background:#5CC98A}}
.h2n{font:600 12px/1 var(--mono);letter-spacing:.08em;color:var(--muted);margin-left:10px;vertical-align:middle}
.upd{font:12px/1.4 var(--mono);color:var(--muted);margin:10px 0 0}
.sub{display:block;font:12px/1.4 var(--mono);color:var(--muted);margin-top:2px}.ctbl td{vertical-align:top}
footer.sf{border-top:1px solid var(--line);margin-top:40px}
"""

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@800;900'
         '&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=IBM+Plex+Mono:wght@600&display=swap">')

def page(path, title, desc, crumbs, h1, lede, tiles, body):
    url = SITE + path
    crumb_html = " · ".join(f'<a href="{u}">{E(n)}</a>' for n, u in crumbs)
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + u} for i, (n, u) in enumerate(crumbs + [(h1, path)])]}
    tiles_html = ('<div class="tiles">' + "".join(f"<div class=\"tile\"><b>{E(str(v))}</b><span>{E(k)}</span></div>" for k, v in tiles) + "</div>") if tiles else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/icons/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/png" sizes="32x32" href="/icons/favicon-32.png?v=3">
<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png?v=3">
<meta name="theme-color" content="#17191A">
{FONTS}
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
{nav_for(path)}
<section class="hero"><div class="wrap">
<div class="crumbs">{crumb_html}</div>
<h1>{E(h1)}</h1>
<p class="lede">{lede}</p>
{tiles_html}
</div></section>
<main class="wrap">
{body}
<div class="nlwrap">{NL_HTML}</div>
</main>
<footer class="wrap sf">{FOOT_NAV}
<p>An independent fan history project. Not affiliated with the University of Alabama or the SEC.
Game results from James Howell's college football scores archive (1902 on) and Wikipedia season pages (1892–1901).
Records are on-field results; Alabama's official record excludes wins later vacated or forfeited (1993, 2005–2007).</p></footer>
</body>
</html>
"""

# Sitemap <lastmod> is the day each page's content last changed, tracked by a content hash in data/page_dates.json.
# (It used to be the date of the page's last game, e.g. 1902 for early opponents, which told Google those pages never change.)
import hashlib
DATES_FILE = os.path.join(ROOT, "data/page_dates.json")
PAGE_DATES = json.load(open(DATES_FILE)) if os.path.exists(DATES_FILE) else {}
TODAY = datetime.date.today().isoformat()
def touch(path, text):
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    if PAGE_DATES.get(path, [None])[0] != h:
        PAGE_DATES[path] = [h, TODAY]

def write(path, text):
    full = os.path.join(ROOT, path.strip("/"), "index.html")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w").write(text)
    touch(path, text)

FLAG = {1: " †", 2: " ‡"}
FLAG_NOTE = '<p class="note">† Result disputed between sources. ‡ Result not independently verified.</p>'

def story_link(g):
    st = STORY_BY_GAME.get(g["d"])
    return f'{" · " if g["note"] or g["conf"] else ""}<a href="/stories/{st["slug"]}/">Read the story</a>' if st else ""

def coach_url(c): return f"/coaches/{slug(c)}/"
def coach_link(c): return f'<a href="{coach_url(c)}">{E(c)}</a>' if c in COACH_PAGES else E(c)
BOWL_PAGE_MIN = 2   # a bowl gets its own page once Alabama has played in it this many times
BOWL_N = {}
for g in G:
    if bowl_of(g): BOWL_N[bowl_of(g)] = BOWL_N.get(bowl_of(g), 0) + 1
def bowl_url(b): return f"/bowls/{slug(b)}/" if BOWL_N.get(b, 0) >= BOWL_PAGE_MIN else None
def note_html(g):
    n = g["note"]
    if not n: return ""
    b = bowl_of(g)
    u = bowl_url(b) if b else ("/national-championships/" if n in TITLE_GAMES else "/sec-championships/" if n == "SEC Championship" else
                               "/bowls/#playoff" if n == "College Football Playoff" else None)
    h = f'<a href="{u}">{E(n)}</a>' if u else E(n)
    if g["d"] in ROUND and ROUND[g["d"]] not in ("CFP title game", "CFP first round"): h += f" ({E(ROUND[g['d']])})"
    elif g["d"] in ROUND and n == "College Football Playoff": h += " (first round)"
    return h

def game_table(gs, show_opp, show_season=False, show_coach=False):
    head = "<tr><th>Date</th>" + ("<th>Opponent</th>" if show_opp else "") + "<th>Site</th><th>Result</th><th class=\"num\">Score</th>" + \
           ("<th>Coach</th>" if show_coach else "") + "<th>Notes</th></tr>"
    rows = []
    for g in gs:
        opp = f'<td><a href="/vs/{slug(g["opp"])}/">{E(g["opp"])}</a></td>' if show_opp else ""
        date = f'<a href="/seasons/{g["s"]}/">{fdate(g["d"])}</a>' if show_season else fdate(g["d"])
        notes = note_html(g) or ("Conference game" if g["conf"] else "")
        coach = f"<td>{coach_link(g['coach'])}</td>" if show_coach else ""
        rows.append(f'<tr><td>{date}</td>{opp}<td>{E(site_txt(g))}</td><td class="{g["res"]}">{g["res"]}</td>'
                    f'<td class="num">{score(g)}{FLAG.get(g["flag"], "")}</td>{coach}<td class="wrap-ok">{notes}{story_link(g)}</td></tr>')
    note = FLAG_NOTE if any(g["flag"] for g in gs) else ""
    return f'<div class="tbl"><table><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div>{note}'

urls = []

# ---------- story links (each story attaches to its game's season and opponent, plus any extra seasons/opponents it lists) ----------
STORIES = json.load(open(os.path.join(ROOT, "data/stories.json")))
GBD = {g["d"]: g for g in G}
STORY_BY_SEASON, STORY_BY_OPP, STORY_BY_GAME = {}, {}, {}
for st in STORIES:
    g = GBD.get(st.get("date") or "")
    seasons = st.get("seasons") if "seasons" in st else ([g["s"]] if g else [])
    opps = st.get("opponents") if "opponents" in st else ([g["opp"]] if g else [])
    for y in seasons: STORY_BY_SEASON.setdefault(int(y), []).append(st)
    for o in opps: STORY_BY_OPP.setdefault(o, []).append(st)
    if g and st.get("game_link", True): STORY_BY_GAME[g["d"]] = st
def story_cards(sts):
    if not sts: return ""
    return ('<h2>Stories</h2><div class="grid">' + "".join(
        f'<a href="/stories/{st["slug"]}/">{E(st["title"])}<small>{E(st["dek"])}</small></a>' for st in sts) + "</div>")

# ---------- opponent pages ----------
OPP = {}
for g in G: OPP.setdefault(g["opp"], []).append(g)
for gs_ in OPP.values(): gs_.sort(key=lambda g: g["d"])
BY_SEASON = {}
for g in G: BY_SEASON.setdefault(g["s"], []).append(g)
for gs_ in BY_SEASON.values(): gs_.sort(key=lambda g: g["d"])
FIRST_YEAR = {o: gs_[0]["s"] for o, gs_ in OPP.items()}
def coach_years(c):
    ys = sorted(y for y, S_ in SEASONS.items() if S_["coach"] == c and y in BY_SEASON)
    runs, start = [], None
    for i, y in enumerate(ys):
        if start is None: start = y
        if i + 1 == len(ys) or ys[i + 1] != y + 1:
            runs.append(str(start) if start == y else f"{start}–{y}"); start = None
    return ys, ", ".join(runs)
def season_line(y):
    S_ = SEASONS[y]
    return (f'<a href="/seasons/{y}/">{y}</a>: Alabama went {rec(S_["w"], S_["l"], S_["t"])} under {E(S_["coach"])}' +
            (" and claimed the national championship" if y in TITLES else "") + ".")
for opp, gs in OPP.items():
    gs.sort(key=lambda g: g["d"])
    w, l, t = wl(gs); n = len(gs)
    first, last = gs[0], gs[-1]
    # streaks
    cur = 1
    while cur < n and gs[-1 - cur]["res"] == last["res"]: cur += 1
    best = run = 0
    for g in gs:
        run = run + 1 if g["res"] == "W" else 0; best = max(best, run)
    wins = [g for g in gs if g["res"] == "W"]; losses = [g for g in gs if g["res"] == "L"]
    bigw = max(wins, key=lambda g: (g["a"] - g["o"], g["d"])) if wins else None
    bigl = max(losses, key=lambda g: (g["o"] - g["a"], g["d"])) if losses else None
    pf = sum(g["a"] for g in gs); pa = sum(g["o"] for g in gs)
    if w > l: lead = f"Alabama leads the all-time series {rec(w, l, t)}"
    elif w < l: lead = f"{E(opp)} leads the all-time series {rec(l, w, t)}"
    else: lead = f"The all-time series is tied {rec(w, l, t)}"
    times = "once" if n == 1 else f"{n} times"
    lede = (f"Alabama and {E(opp)} have met {times}" + (f", first in {first['y'] if 'y' in first else first['d'][:4]}" if n > 1 else f", in {first['d'][:4]}") +
            f". {lead}. " + ("The most recent meeting was" if n > 1 else "That game was") +
            f" a {score(last)} {'win' if last['res']=='W' else 'loss' if last['res']=='L' else 'tie'} for Alabama on {fdate(last['d'])}.")
    res_word = {"W": "Alabama won", "L": f"{opp} won", "T": "tied"}
    tiles = [("All-time record", rec(w, l, t)), ("Games played", n), ("First meeting", first["d"][:4]),
             ("Current streak", f"{res_word[last['res']]} {cur}" if last["res"] != "T" else f"Tie, last game")]
    facts = []
    if bigw: facts.append(("Biggest Alabama win", f"{score(bigw)} on {fdate(bigw['d'])}"))
    if bigl: facts.append((f"Biggest {opp} win", f"{bigl['o']}–{bigl['a']} on {fdate(bigl['d'])}"))
    if best > 1: facts.append(("Longest Alabama win streak", f"{best} straight"))
    facts.append(("Points scored", f"Alabama {pf:,}, {opp} {pa:,}"))
    for code, name in (("H", "In Alabama home games"), ("A", f"At {opp}"), ("N", "At neutral sites")):
        sub = [g for g in gs if g["loc"] == code]
        if sub: facts.append((name, rec(*wl(sub))))
    pc = {}
    for g in gs:
        if g["coach"]: pc.setdefault(g["coach"], []).append(g)
    coach_rows = "".join(f"<tr><td>{coach_link(c)}</td><td class=\"num\">{len(v)}</td><td class=\"num\">{rec(*wl(v))}</td></tr>"
                         for c, v in sorted(pc.items(), key=lambda kv: kv[1][0]["d"]))
    body = ('<h2>Series at a glance</h2><div class="facts">' +
            "".join(f'<div class="fact"><span>{E(k)}</span>{E(v)}</div>' for k, v in facts) + "</div>")
    if len(pc) > 1:
        body += f'<h2>By Alabama coach</h2><div class="tbl"><table><thead><tr><th>Coach</th><th class="num">Games</th><th class="num">Record</th></tr></thead><tbody>{coach_rows}</tbody></table></div>'
    if opp == "Auburn":
        body = '<a class="cta" href="/iron-bowl/">The Iron Bowl: history and greatest games</a>' + body
    body += story_cards(STORY_BY_OPP.get(opp, []))
    body += f"<h2>Every game</h2>" + game_table(list(reversed(gs)), False, show_season=True, show_coach=True)
    if n <= 3:
        ctx = []
        for y in sorted({g["s"] for g in gs}):
            others = [o for o in dict.fromkeys(g["opp"] for g in BY_SEASON[y]) if o != opp]
            ctx.append(f"<p>{season_line(y)}" + (" Other opponents that season: " + ", ".join(
                f'<a href="/vs/{slug(o)}/">{E(o)}</a>' for o in others) + "." if others else "") + "</p>")
        body += f"<h2>{'The season' if len(ctx) == 1 else 'The seasons'} around {'this game' if n == 1 else 'these games'}</h2>" + "".join(ctx)
    if n <= 5:
        dec = FIRST_YEAR[opp] // 10 * 10
        mates = sorted((o for o in OPP if o != opp and FIRST_YEAR[o] // 10 * 10 == dec), key=lambda o: (-len(OPP[o]), o))[:15]
        if mates:
            body += (f"<h2>Other opponents Alabama first played in the {dec}s</h2><div class=\"grid\">" + "".join(
                f'<a href="/vs/{slug(o)}/">{E(o)}<small>{rec(*wl(OPP[o]))} · {len(OPP[o])} game{"s" if len(OPP[o]) > 1 else ""}</small></a>'
                for o in mates) + "</div>")
    body += '<a class="cta" href="/vs/">All Alabama opponents</a>'
    path = f"/vs/{slug(opp)}/"
    title = f"Alabama vs. {opp} All-Time Series Record ({rec(w, l, t)}) | The Crimson Ledger"
    desc = re.sub("<[^>]+>", "", html.unescape(lede)) + f" Every result since {first['d'][:4]}."
    write(path, page(path, title, desc, [("Home", "/"), ("Opponents", "/vs/")], f"Alabama vs. {opp}", lede, tiles, body))
    urls.append((path, last["d"]))

# ---------- the Iron Bowl ----------
# Hand-written text here was checked against the sources listed at the bottom of the page (Nov. 2026).
# House rule: the page celebrates Alabama's side of the rivalry; it does not feature Auburn's famous moments.
IB = OPP["Auburn"]
ibw, ibl, ibt = wl(IB)
modern = [g for g in IB if g["s"] >= 1948]
ib_last = IB[-1]
cur = 1
while cur < len(IB) and IB[-1 - cur]["res"] == ib_last["res"]: cur += 1
best, best_end, run = 0, None, 0
for g in IB:
    run = run + 1 if g["res"] == "W" else 0
    if run > best: best, best_end = run, g
best_start = IB[IB.index(best_end) - best + 1]
bigw = max((g for g in IB if g["res"] == "W"), key=lambda g: (g["a"] - g["o"], -int(g["d"][:4])))
shut = sum(1 for g in IB if g["res"] == "W" and g["o"] == 0)
close = [g for g in IB if abs(g["a"] - g["o"]) <= 8]
ib_next = next(((d, loc) for d, o, loc in SCHED if o == "Auburn" and d > ib_last["d"]), None)
def ib_where(g):
    if g["loc"] == "H": return "Tuscaloosa"
    if g["loc"] == "A": return "Auburn"
    return g["city"].split(",")[0] if g["city"] else "Neutral site"
venues = {}
for g in IB: venues.setdefault(ib_where(g), []).append(g)
ib_tiles = [("All-time series", rec(ibw, ibl, ibt)), ("Meetings", len(IB)),
            ("Current streak", f"Alabama {cur}" if ib_last["res"] == "W" else f"Last: {ib_last['d'][:4]}")]
if ib_next:
    ib_tiles.append(("Next meeting", fdate(ib_next[0]).rsplit(",", 1)[0]))
ib_lede = (f"Alabama vs. Auburn, every year since 1948 and {len(IB)} times since 1893. "
           f"Alabama leads the series {rec(ibw, ibl, ibt)}, including {rec(*wl(modern))} since the rivalry resumed in 1948.")

body = ""
if ib_next:
    nd, nloc = ib_next
    where = "Bryant-Denny Stadium, Tuscaloosa" if nloc == "H" else "Jordan-Hare Stadium, Auburn"
    body += (f'<div class="ibnext" data-d="{nd}"><span>Next Iron Bowl</span><b>{fdate(nd)}</b><small>{where}'
             f'<span id="ibdays"></span></small></div>'
             '<script>(()=>{const e=document.querySelector(".ibnext"),d=new Date(e.dataset.d+"T12:00:00"),t=new Date();t.setHours(12,0,0,0);'
             'const n=Math.round((d-t)/864e5);if(n<0){e.hidden=true;return}'
             'document.getElementById("ibdays").textContent=n===0?" · Today":n===1?" · Tomorrow":` · ${n} days away`})();</script>')

body += """<h2>How it started</h2><div class="story ib">
<p>Alabama and Auburn first played on Feb. 22, 1893, in Birmingham. Auburn won that one 32–22, and Alabama's records count it as the last game of its 1892 season.</p>
<p>The two schools met most years until 1907, when they played to a 6–6 tie in the mud, still the only tie in the series. That game is where Alabama's "Thin Red Line" picked up a new name: the Crimson Tide. Then the schools stopped playing each other for 41 years.</p>
<p>The state legislature finally pushed them back together. On Dec. 4, 1948, at Legion Field in Birmingham, Alabama won 55–0. It's still the most lopsided game in the series. That was also the first year of the Iron Bowl's trophy, the Omicron Delta Kappa Cup.</p>
<p>Birmingham hosted the game every year from 1948 through 1988, and the city gave the rivalry its name. Auburn coach Shug Jordan is credited with it: asked in 1964 about missing out on a bowl trip, he said his team already had a bowl game every year, the Iron Bowl in Birmingham. The steel city's nickname stuck. Auburn began hosting at Jordan-Hare Stadium in 1989, and in 2000 the game came to Tuscaloosa for the first time since 1901.</p>
</div>"""

facts = [("Biggest win", f"{score(bigw)} in {bigw['d'][:4]}"),
         ("Longest win streak", f"{best} straight, {best_start['d'][:4]}–{best_end['d'][:4]}"),
         ("Alabama shutouts", f"{shut} games"),
         ("Decided by 8 or fewer", f"{len(close)} games · Alabama {rec(*wl(close))}"),
         ("Points scored", f"Alabama {sum(g['a'] for g in IB):,}, Auburn {sum(g['o'] for g in IB):,}"),
         ("Since 1948", f"Alabama {rec(*wl(modern))}")]
body += '<h2>By the numbers</h2><div class="facts">' + "".join(f'<div class="fact"><span>{E(k)}</span>{E(v)}</div>' for k, v in facts) + "</div>"

LANDMARKS = [
 ("1948-12-04", "The series returns", "After 41 years apart, the rivals met again at Legion Field, and Alabama won by the biggest margin the series has ever seen."),
 ("1964-11-26", "The first one on TV", "Joe Namath led Alabama to a 21–14 win in the first televised Iron Bowl, on the way to a national championship."),
 ("1967-12-02", "The Run in the Mud", "In the first Iron Bowl played at night, on a rain-soaked field, Ken Stabler kept the ball on an option and ran 47 yards in the fourth quarter for the game's only touchdown."),
 ("1981-11-28", "Bryant's 315th", "Bear Bryant passed Amos Alonzo Stagg as the winningest coach in major college football, against his former assistant Pat Dye."),
 ("1985-11-30", "The Kick", "The lead changed hands four times in the fourth quarter. Van Tiffin's fourth field goal of the day, from 52 yards as time expired, beat No. 7 Auburn."),
 ("2021-11-27", "Four overtimes", "Down 10–3 with 1:35 left, Bryce Young drove Alabama 97 yards and hit Ja'Corey Brooks for a 28-yard touchdown with 24 seconds left. It was the first Iron Bowl to go to overtime, and Young found John Metchie III for the winning two-point conversion in the fourth extra period."),
 ("2023-11-25", "4th and 31", "Facing fourth-and-goal from the Auburn 31 with 43 seconds left and trailing 24–20, Jalen Milroe found Isaiah Bond in the corner of the end zone. Alabama won 27–24."),
]
GBD_IB = {g["d"]: g for g in IB}
STORY_SLUG = {st["date"]: st["slug"] for st in STORIES if st.get("date")}
cards = ""
for d, h, ptxt in LANDMARKS:
    g = GBD_IB[d]
    assert g["res"] == "W", d
    more = f'<a href="/stories/{STORY_SLUG[d]}/">Read the story →</a>' if d in STORY_SLUG else f'<a href="/seasons/{g["s"]}/">The {g["s"]} season →</a>'
    cards += (f'<div class="lm"><div class="lmh"><span>{g["d"][:4]}</span><b>{E(h)}</b></div>'
              f'<div class="lms W">W {score(g)} · {fdate(d)} · {E(ib_where(g))}</div><p>{E(ptxt)}</p>{more}</div>')
body += '<h2>Iron Bowls to remember</h2><div class="lms-grid">' + cards + "</div>"

# by decade: one bar per decade, split into wins / losses / ties
dec = {}
for g in IB: dec.setdefault(int(g["d"][:4]) // 10 * 10, []).append(g)
rows = ""
for dcd, gs_ in sorted(dec.items()):
    w_, l_, t_ = wl(gs_); n_ = len(gs_)
    rows += (f'<div class="dr"><span class="dy">{dcd}s</span><span class="db" role="img" aria-label="{w_} wins, {l_} losses{", " + str(t_) + " tie" if t_ else ""}">'
             f'<i class="w" style="flex:{w_}"></i><i class="t" style="flex:{t_}"></i><i class="l" style="flex:{l_}"></i></span><span class="dn">{rec(w_, l_, t_)}</span></div>')
body += ('<h2>Decade by decade</h2><div class="dec"><div class="legend"><span><i class="sw w"></i>Alabama wins</span><span><i class="sw l"></i>Auburn wins</span><span><i class="sw t"></i>Tie</span></div>'
         + rows + '<p class="note">No games were played from 1908 through 1947. The 1893 game in February is counted in its calendar year here.</p></div>')

# by coach
pc = {}
for g in IB: pc.setdefault(g["coach"], []).append(g)
crow = "".join(f'<tr><td>{E(c)}</td><td class="num">{len(v)}</td><td class="num">{rec(*wl(v))}</td></tr>'
               for c, v in sorted(pc.items(), key=lambda kv: -len(kv[1])) if len(v) >= 3)
body += ('<h2>Alabama coaches in the Iron Bowl</h2><div class="tbl"><table><thead><tr><th>Coach</th><th class="num">Iron Bowls</th><th class="num">Record</th></tr></thead>'
         f'<tbody>{crow}</tbody></table></div><p class="note">Coaches with at least three Iron Bowls.</p>')

# where it's been played
vrow = "".join(f'<tr><td>{E(v)}</td><td class="num">{len(gs_)}</td><td class="num">{rec(*wl(gs_))}</td><td class="num">{min(g["d"][:4] for g in gs_)}–{max(g["d"][:4] for g in gs_)}</td></tr>'
               for v, gs_ in sorted(venues.items(), key=lambda kv: -len(kv[1])))
body += ('<h2>Where it\'s been played</h2><div class="tbl"><table><thead><tr><th>City</th><th class="num">Games</th><th class="num">Alabama</th><th class="num">Years</th></tr></thead>'
         f'<tbody>{vrow}</tbody></table></div>')

body += story_cards(STORY_BY_OPP.get("Auburn", []))
body += '<a class="cta" href="/vs/auburn/">Every Iron Bowl result</a>'
IB_SOURCES = [
 ("Iron Bowl (Encyclopedia of Alabama)", "https://encyclopediaofalabama.org/article/iron-bowl/"),
 ("Iron Bowl history (University of Alabama news archive)", "https://archive.news.ua.edu/?p=100226"),
 ("Iron Bowl (Bhamwiki)", "https://www.bhamwiki.com/w/Iron_Bowl"),
 ("Alabama, Auburn played the 1st Iron Bowl on Feb. 22, 1893 (NCAA.com)", "https://www.ncaa.com/news/football/article/2022-02-22/alabama-auburn-football-teams-played-1st-iron-bowl-feb-22-1893"),
 ("Ken Stabler's Run in the Mud (Encyclopedia of Alabama)", "https://encyclopediaofalabama.org/?p=5407"),
 ("1985 Alabama Crimson Tide football team (Wikipedia)", "https://en.wikipedia.org/wiki/1985_Alabama_Crimson_Tide_football_team"),
 ("No. 3 Alabama rallies late, survives four overtimes to beat Auburn (AP via NBC Sports)", "https://www.nbcsports.com/college-football/news/no-3-alabama-rallies-late-survives-four-overtimes-to-beat-auburn"),
 ("Milroe's TD pass to Bond on fourth-and-31 rescues No. 8 Alabama (AP via Fox Sports)", "https://www.foxsports.com/stories/college-football/jalen-milroes-td-pass-on-fourth-and-31-rescues-no-8-alabama-vs-auburn"),
]
body += ('<div class="src"><b>Sources</b><ol>' + "".join(f'<li><a href="{E(u)}" rel="nofollow">{E(n)}</a></li>' for n, u in IB_SOURCES)
         + f'</ol><p class="upd">Results and records come from the Game Book. History fact-checked {fdate("2026-11-20")}.</p></div>')
write("/iron-bowl/", page("/iron-bowl/", "The Iron Bowl: Alabama vs. Auburn History, Records and Greatest Games | The Crimson Ledger",
      f"The Iron Bowl from Alabama's side: how the rivalry started, the {rec(ibw, ibl, ibt)} series, the longest streaks, the Run in the Mud, The Kick, four overtimes and 4th and 31.",
      [("Home", "/"), ("Opponents", "/vs/")], "The Iron Bowl", ib_lede, ib_tiles, body))
urls.append(("/iron-bowl/", ib_last["d"]))
print(f"iron bowl {rec(ibw, ibl, ibt)} in {len(IB)} games")

# ---------- season pages ----------
years = sorted(y for y in SEASONS if any(g["s"] == y for g in G))
for i, y in enumerate(years):
    s = SEASONS[y]; gs = sorted([g for g in G if g["s"] == y], key=lambda g: g["d"])
    title_yr = y in TITLES
    conf = f"{s['cw']}–{s['cl']}" + (f"–{s['ct']}" if s['ct'] not in ("", "0") else "") if s["cw"] != "" else ""
    pf = sum(g["a"] for g in gs); pa = sum(g["o"] for g in gs)
    overall = rec(s["w"], s["l"], s["t"])
    live = y == datetime.date.today().year and s["post"] in ("", "In progress")
    lede = (f"The {y} Alabama Crimson Tide {'is' if live else 'went'} {overall}" + (f" ({conf} in conference)" if conf else "") +
            f" under {E(s['coach'])}" + ("" if not title_yr else " and claimed the national championship") + ". " +
            (f"Final AP ranking: No. {s['ap']}." if s["ap"] else "") +
            ("The season is in progress and this page updates weekly." if live else ""))
    lede = lede.strip()
    if s["vac"]: lede += " Some wins from this season were later vacated or forfeited; the record shown is on-field."
    tiles = [("Overall", overall)] + ([("Conference", conf)] if conf else []) + [("Coach", s["coach"].split()[-1])] + \
            ([("Final AP", f"No. {s['ap']}")] if s["ap"] else []) + [("Points for–against", f"{pf}–{pa}")]
    if title_yr: tiles.insert(0, ("National title", "★ " + str(y)))
    body = ""
    post_games = [g for g in gs if re.search(r"Bowl|Playoff|BCS|Championship", g["note"])]
    if post_games:
        word = {"W": "Won", "L": "Lost", "T": "Tied"}
        body += '<h2>Postseason</h2><div class="facts">' + "".join(
            f'<div class="fact"><span>{E(g["note"])}</span>{word[g["res"]]} {score(g)} vs. <a href="/vs/{slug(g["opp"])}/">{E(g["opp"])}</a> · {fdate(g["d"])}</div>'
            for g in post_games) + "</div>"
    body += story_cards(STORY_BY_SEASON.get(y, []))
    body += "<h2>Schedule and results</h2>" + game_table(gs, True)
    sopps = list(dict.fromkeys(g["opp"] for g in gs))
    body += ("<h2>All-time series with this season's opponents</h2><div class=\"tbl\"><table><thead><tr><th>Opponent</th>"
             "<th class=\"num\">Games</th><th class=\"num\">Record</th><th class=\"num\">Since</th></tr></thead><tbody>" + "".join(
             f'<tr><td><a href="/vs/{slug(o)}/">{E(o)}</a></td><td class="num">{len(OPP[o])}</td><td class="num">{rec(*wl(OPP[o]))}</td><td class="num">{FIRST_YEAR[o]}</td></tr>'
             for o in sopps) + "</tbody></table></div>")
    dec = y // 10 * 10
    dys = [x for x in years if x // 10 * 10 == dec]
    dgs = [g for x in dys for g in BY_SEASON[x]]
    cys, cspan_ = coach_years(s["coach"])
    cw_ = sum(SEASONS[x]["w"] for x in cys); cl_ = sum(SEASONS[x]["l"] for x in cys); ct_ = sum(SEASONS[x]["t"] for x in cys)
    body += (f"<h2>The {dec}s and the coach</h2><p>Across the {dec}s, Alabama went {rec(*wl(dgs))} on the field in {len(dys)} season{'s' if len(dys) > 1 else ''}: " +
             ", ".join(f'<a href="/seasons/{x}/">{x}</a>' + (" ★" if x in TITLES else "") for x in dys) + ".</p>" +
             f'<p>{coach_link(s["coach"])} coached Alabama in {cspan_}' + (f", going {rec(cw_, cl_, ct_)} across {len(cys)} seasons" if len(cys) > 1 else "") +
             '. <a href="/coaches/">Every Alabama head coach</a>.</p>')
    if live:
        played = {g["d"] for g in gs}
        up = [x for x in SCHED if x[0] not in played and x[0] > gs[-1]["d"]]
        if up:
            body += "<h2>Still to play</h2><div class=\"tbl\"><table><thead><tr><th>Date</th><th>Opponent</th><th>Site</th></tr></thead><tbody>" + "".join(
                f'<tr><td>{fdate(d)}</td><td><a href="/vs/{slug(o)}/">{E(o)}</a></td><td>{ {"H": "Home", "A": "Away"}.get(loc, "Neutral") }</td></tr>' for d, o, loc in up) + "</tbody></table></div>"
    prev_ = f'<a href="/seasons/{years[i-1]}/">← {years[i-1]}</a>' if i else "<span></span>"
    next_ = f'<a href="/seasons/{years[i+1]}/">{years[i+1]} →</a>' if i + 1 < len(years) else "<span></span>"
    body += f'<nav class="pn" aria-label="Other seasons">{prev_}<a href="/seasons/">All seasons</a>{next_}</nav>'
    path = f"/seasons/{y}/"
    h1 = f"{y} Alabama Football"
    title = f"{y} Alabama Football: {overall} Record, Schedule and Results | The Crimson Ledger"
    desc = re.sub("<[^>]+>", "", html.unescape(lede)).strip() + " Every game, score and result."
    write(path, page(path, title, desc, [("Home", "/"), ("Seasons", "/seasons/")], h1, lede, tiles, body))
    urls.append((path, gs[-1]["d"]))

# ---------- hubs ----------
opp_sorted = sorted(OPP.items(), key=lambda kv: (-len(kv[1]), kv[0]))
cards = "".join(f'<a href="/vs/{slug(o)}/" data-n="{E(o.lower())}" data-g="{len(gs)}">{E(o)}<small>{rec(*wl(gs))} · {len(gs)} game{"s" if len(gs) > 1 else ""}</small></a>'
                for o, gs in opp_sorted)
tw, tl, tt = wl(G)
VSJS = """<script>(()=>{const q=document.getElementById("vq"),m=document.getElementById("vm");
function run(){const t=q.value.trim().toLowerCase(),n=+m.value;let k=0;document.querySelectorAll("#vgrid a").forEach(a=>{const ok=(!t||a.dataset.n.includes(t))&&+a.dataset.g>=n;a.hidden=!ok;if(ok)k++});
document.getElementById("vnone").hidden=!!k;document.getElementById("vcount").textContent=k+" of "+document.querySelectorAll("#vgrid a").length}
q.addEventListener("input",run);m.addEventListener("input",run);run()})();</script>"""
vbody = ('<div class="pf"><input id="vq" type="search" placeholder="Find an opponent…" aria-label="Find an opponent">'
         '<select id="vm" aria-label="Minimum meetings"><option value="1">All opponents</option><option value="5">5+ meetings</option><option value="20">20+ meetings</option></select></div>'
         '<h2>Head-to-head records <small class="h2n" id="vcount"></small></h2>'
         f'<div class="grid" id="vgrid">{cards}</div><p class="note" id="vnone" hidden>No opponents match.</p>' + VSJS)
write("/vs/", page("/vs/", "Alabama Football All-Time Record vs. Every Opponent | The Crimson Ledger",
      f"Alabama's all-time head-to-head record against all {len(OPP)} opponents it has played since 1892, from Auburn and Tennessee to one-time meetings.",
      [("Home", "/")], "Every Opponent",
      f"Alabama has played {len(OPP)} different opponents since 1892, with an on-field record of {rec(tw, tl, tt)}. Sorted by how often they've met.",
      [("Opponents", len(OPP)), ("Games", f"{len(G):,}"), ("On-field record", rec(tw, tl, tt))],
      vbody))
urls.append(("/vs/", G[-1]["d"]))

def pct(w, l, t): return (w + t / 2) / ((w + l + t) or 1)
def pf(x): return f"{x:.3f}".lstrip("0") if x < 1 else "1.000"
x0, x1, y0, y1 = 48, 992, 150, 12
bw = (x1 - x0) / (years[-1] - years[0] + 1)
X = lambda y: x0 + (y - years[0]) * bw
Y = lambda p: y0 - (y0 - y1) * p
svg = "".join(f'<line class="gl" x1="{x0}" x2="{x1}" y1="{Y(q):.1f}" y2="{Y(q):.1f}"/><text class="ax ay" x="{x0-6}" y="{Y(q)+4:.1f}" text-anchor="end">{"0" if q == 0 else "1.000" if q == 1 else ".500"}</text>' for q in (0, .5, 1))
svg += "".join(f'<text class="ax" x="{X(d)+bw/2:.1f}" y="{y0+18}" text-anchor="middle">{d}</text>' for d in range(1900, years[-1] + 1, 20))
for y in years:
    S_ = SEASONS[y]; q = pct(S_["w"], S_["l"], S_["t"])
    svg += (f'<a href="/seasons/{y}/"><rect class="bar{" t" if y in TITLES else ""}" x="{X(y)+.6:.1f}" width="{max(bw-1.2,1):.2f}" y="{Y(q):.1f}" height="{max(y0-Y(q),1):.1f}">'
            f'<title>{y}: {rec(S_["w"], S_["l"], S_["t"])} ({pf(q)}) · {E(S_["coach"])}{" · National title" if y in TITLES else ""}</title></rect></a>')
chart = ('<div class="chart"><div class="legend"><span><i class="sw t"></i>National title</span><span><i class="sw r"></i>Other seasons</span>'
         '<span class="lg">Bar height is winning percentage · tap a bar for that season</span></div>'
         f'<div class="chartbox"><svg viewBox="0 0 1000 190" role="img" aria-label="Alabama winning percentage by season, {years[0]} to {years[-1]}">{svg}</svg></div></div>')
decades = {}
for y in years: decades.setdefault(y // 10 * 10, []).append(y)
def post_txt(y):
    p = SEASONS[y]["post"].strip()
    return f" · {E(p)}" if p and p != "In progress" else ""
body = chart
for dcd, ys in sorted(decades.items(), reverse=True):
    body += f"<h2>{dcd}s</h2><div class=\"grid\">" + "".join(
        f'<a href="/seasons/{y}/">{y}{" ★" if y in TITLES else ""}<small>{rec(SEASONS[y]["w"], SEASONS[y]["l"], SEASONS[y]["t"])} · {E(SEASONS[y]["coach"])}{post_txt(y)}</small></a>'
        for y in reversed(ys)) + "</div>"
write("/seasons/", page("/seasons/", "Alabama Football Season-by-Season Records | The Crimson Ledger",
      f"Every Alabama football season from {years[0]} to {years[-1]}: record, coach and full schedule with results. ★ marks a claimed national championship.",
      [("Home", "/")], "Every Season",
      f"{len(years)} seasons of Alabama football, {years[0]} to {years[-1]}. No team played in 1898, 1918 or 1943. ★ marks a national championship Alabama claims.",
      [("Seasons", len(years)), ("National titles", len(TITLES))], body))
urls.append(("/seasons/", G[-1]["d"]))

# ---------- coaches ----------
CO = {}
for y in years:
    S_ = SEASONS[y]; c = CO.setdefault(S_["coach"], dict(n=S_["coach"], a=y, b=y, k=0, w=0, l=0, t=0, ti=0))
    c["b"] = y; c["k"] += 1; c["w"] += S_["w"]; c["l"] += S_["l"]; c["t"] += S_["t"]; c["ti"] += y in TITLES
def cspan(c): return str(c["a"]) if c["a"] == c["b"] else f"{c['a']}–{c['b']}"
def coach_href(c): return coach_url(c["n"]) if c["n"] in COACH_PAGES else f"/seasons/{c['a']}/"
crow = "".join(
    f'<tr><td class="num">{i}</td><td class="wrap-ok"><a href="{coach_href(c)}">{E(c["n"])}</a><small class="sub">{cspan(c)} · {c["k"]} season{"s" if c["k"] > 1 else ""}</small></td>'
    f'<td class="num">{rec(c["w"], c["l"], c["t"])}</td><td class="num">{pf(pct(c["w"], c["l"], c["t"]))}</td><td class="num">{c["ti"] or "—"}</td></tr>'
    for i, c in enumerate(sorted(CO.values(), key=lambda c: (-c["w"], c["a"])), 1))
cbody = ('<h2>Every head coach, by wins</h2><div class="tbl ctbl"><table><thead><tr><th class="num">#</th><th>Coach</th><th class="num">Record</th><th class="num">Pct</th><th class="num">Titles</th></tr></thead>'
         f'<tbody>{crow}</tbody></table></div>'
         '<p class="note">Computed from the season-by-season records on this site (on-field results). Names link to each coach\'s page; one-season coaches link to that season. '
         'Eli Abbott coached two separate stints (1893–1895 and 1902).</p>')
write("/coaches/", page("/coaches/", "Every Alabama Football Head Coach: Records and Titles | The Crimson Ledger",
      f"All {len(CO)} Alabama football head coaches since 1892, with years, seasons, record, winning percentage and national titles.",
      [("Home", "/")], "The Coaches",
      f"{len(CO)} head coaches since 1892, from E. B. Beaumont to {E(SEASONS[years[-1]]['coach'])}. Sorted by wins.",
      [("Head coaches", len(CO)), ("National titles", len(TITLES))], cbody))
urls.append(("/coaches/", G[-1]["d"]))
print(f"coaches {len(CO)}")

# ---------- stories ----------
def para(t):
    return f"<h2>{E(t[3:])}</h2>" if t.startswith("## ") else f"<p>{E(t)}</p>"
if os.path.isdir(os.path.join(ROOT, "stories")): shutil.rmtree(os.path.join(ROOT, "stories"))
for st in STORIES:
    path = f"/stories/{st['slug']}/"
    g = GBD.get(st.get("date") or "")
    links = ""
    if g:
        links = (f'<div class="more facts"><div class="fact"><span>In the Game Book</span>{"Won" if g["res"]=="W" else "Lost" if g["res"]=="L" else "Tied"} {score(g)} '
                 f'{"at" if g["loc"]=="A" else "vs."} <a href="/vs/{slug(g["opp"])}/">{E(g["opp"])}</a> · <a href="/seasons/{g["s"]}/">The {g["s"]} season</a></div></div>')
    srcs = "".join(f'<li><a href="{E(u)}" rel="nofollow">{E(n)}</a></li>' for n, u in st.get("sources", []))
    body = (f'<p class="kicker story">{E(st["era"])}</p><article class="story">' + "".join(para(t) for t in st["body"]) + "</article>"
            + links + (f'<div class="src"><b>Sources</b><ol>{srcs}</ol>'
                       + (f'<p class="upd">Fact-checked and updated {fdate(st["updated"])}.</p>' if st.get("updated") else "") + '</div>' if srcs else "")
            + '<div class="more"><a class="cta" href="/stories/">More stories</a></div>')
    title = f"{st['title']}: {fdate(st['date']) if st.get('date') else st['era']} | The Crimson Ledger"
    write(path, page(path, title, st["dek"], [("Home", "/"), ("Stories", "/stories/")], st["title"], E(st["dek"]), st.get("tiles", []), body))
    urls.append((path, st.get("updated", datetime.date.today().isoformat())))
if STORIES:
    eras = {}
    for st in STORIES: eras.setdefault(st["era"], []).append(st)
    cards = "".join(f'<h2>{E(era)}</h2><div class="grid">' + "".join(
        f'<a href="/stories/{st["slug"]}/">{E(st["title"])}<small>{E(st["dek"])}</small></a>' for st in sts) + "</div>" for era, sts in eras.items())
    write("/stories/", page("/stories/", "Alabama Football Stories | The Crimson Ledger",
          "The stories behind Alabama football's biggest moments, told from the record.",
          [("Home", "/")], "The Story Vault", "The stories behind Alabama football's biggest moments, told from the record.",
          [("Stories", len(STORIES))], cards))
    urls.append(("/stories/", max(st.get("updated", "") for st in STORIES) or datetime.date.today().isoformat()))
print(f"stories {len(STORIES)}")


# ---------- player pages (from the Record Book in data/records.json) ----------
REC = json.load(open(os.path.join(ROOT, "data/records.json")))
HEIS = {n: int(y) for n, y in re.findall(r'\["([^"]+)",(\d{4})\]', re.search(r"const HEISMAN=\[(.*?)\];", src).group(1))}
SPAN_NAME = {"career": "Career", "season": "Season", "game": "Single game"}
def name_variants(n):
    v = {n}
    base = re.sub(r",? (Jr\.|Sr\.|II|III|IV)$", "", n); v.add(base)
    for x in list(v): v.add(re.sub(r"\b([A-Z])\. ([A-Z])\. ", r"\1\2 ", x))
    return v
def yrs(t):
    m = re.match(r"(\d{4})(?:[–-](\d{2,4}))?$", t.strip())
    if not m: return []
    a = int(m.group(1)); b = m.group(2)
    if not b: return [a]
    b = int(b) if len(b) == 4 else int(str(a)[:2] + b)
    return list(range(a, b + 1))
PLAYERS = {}
for cat in REC:
    for span, rows in cat["v"].items():
        rank = ""
        for row in rows:
            rank = row[0] or rank
            PLAYERS.setdefault(row[1], []).append(dict(g=cat["g"], s=cat["s"], span=span, rank=int(rank) if rank.isdigit() else 99,
                                                        val=row[2], yr=row[3], opp=row[4]))
OPP_SLUGS = {slug(o) for o in OPP}
def opp_link(t):
    o = re.sub(r"\s*\(.*\)$", "", t).strip()
    return f'<a href="/vs/{slug(o)}/">{E(t)}</a>' if slug(o) in OPP_SLUGS else E(t)
def yr_link(t):
    y = yrs(t)
    return f'<a href="/seasons/{y[0]}/">{E(t)}</a>' if len(y) == 1 and y[0] in SEASONS else E(t)
if os.path.isdir(os.path.join(ROOT, "players")): shutil.rmtree(os.path.join(ROOT, "players"))
through = re.search(r"Individual leaders · through ([^<]+)<", src)
through = through.group(1).strip() if through else ""
pinfo = []
for name, ents in PLAYERS.items():
    ents.sort(key=lambda e: (e["rank"], ["career", "season", "game"].index(e["span"])))
    allyrs = sorted({y for e in ents for y in yrs(e["yr"])})
    span_txt = (f"{allyrs[0]}–{allyrs[-1]}" if allyrs[0] != allyrs[-1] else str(allyrs[0])) if allyrs else ""
    recs = [e for e in ents if e["rank"] == 1]
    heis = next((y for hn, y in HEIS.items() if hn in name_variants(name) or name in name_variants(hn)), None)
    vs = name_variants(name)
    sts = [st for st in STORIES if any(v in " ".join(st["body"]) + st["dek"] for v in vs)]
    p_slug = slug(name); path = f"/players/{p_slug}/"
    n = len(ents)
    lede = (f"{E(name)} appears {n} time{'s' if n != 1 else ''} among Alabama's statistical leaders" +
            (f", including {len(recs)} school record{'s' if len(recs) != 1 else ''}" if recs else "") + "." +
            (f" He won the Heisman Trophy in {heis}." if heis else "") +
            (f" Record Book through {E(through)}." if through else ""))
    tiles = ([("Heisman Trophy", heis)] if heis else []) + [("Record Book spots", n), ("School records", len(recs))] + ([("Seasons", span_txt)] if span_txt else [])
    body = ""
    if recs:
        body += '<h2>School records</h2><div class="facts">' + "".join(
            f'<div class="fact"><span>{E(SPAN_NAME[e["span"]])} {E(e["s"].lower())}</span>{E(e["val"])} · {yr_link(e["yr"])}' +
            (f' vs. {opp_link(e["opp"])}' if e["opp"] else "") + "</div>" for e in recs) + "</div>"
    body += ('<h2>In the Record Book</h2><div class="tbl"><table><thead><tr><th class="num">Rank</th><th>Stat</th><th>Type</th>'
             '<th class="num">Total</th><th>Year</th><th>Opponent</th></tr></thead><tbody>' + "".join(
        f'<tr><td class="num">{e["rank"] if e["rank"] < 99 else "—"}</td><td>{E(e["s"])}</td><td>{SPAN_NAME[e["span"]]}</td>'
        f'<td class="num">{E(e["val"])}</td><td>{yr_link(e["yr"])}</td><td class="wrap-ok">{opp_link(e["opp"]) if e["opp"] else ""}</td></tr>' for e in ents) +
        "</tbody></table></div>")
    body += story_cards(sts)
    seas = [y for y in allyrs if y in SEASONS]
    if seas:
        body += '<h2>His seasons</h2><div class="grid">' + "".join(
            f'<a href="/seasons/{y}/">{y}<small>{rec(SEASONS[y]["w"], SEASONS[y]["l"], SEASONS[y]["t"])} · {E(SEASONS[y]["coach"])}</small></a>' for y in seas) + "</div>"
    body += ('<p class="note">Ranks are top-10 Alabama marks from Wikipedia\'s Alabama statistical leaders tables, refreshed weekly. '
             'That page carries a disputed-accuracy notice, so treat lower-ranked entries as unverified until checked against Alabama\'s official record book.</p>'
             '<a class="cta" href="/players/">All players</a>')
    title = f"{name}: Alabama Football Records and Stats | The Crimson Ledger"
    desc = re.sub("<[^>]+>", "", html.unescape(lede))
    write(path, page(path, title, desc, [("Home", "/"), ("Players", "/players/")], name, lede, tiles, body))
    urls.append((path, datetime.date.today().isoformat()))
    pinfo.append((name, p_slug, n, len(recs), heis, span_txt))
GROUP_ORDER = ["Passing", "Rushing", "Receiving", "Defense", "Kicking"]
GROUP_LABEL = {"Passing": "Passing", "Rushing": "Rushing", "Receiving": "Receiving", "Defense": "Defense", "Kicking": "Kicking"}
def primary_group(name):
    cnt = {}
    for e in PLAYERS[name]:
        if e["g"] in GROUP_ORDER: cnt[e["g"]] = cnt.get(e["g"], 0) + 1
    if not cnt: return "Passing"
    if cnt.get("Passing", 0) >= 2: return "Passing"  # quarterbacks who also ran a lot stay with the passers
    return max(cnt, key=lambda g: (cnt[g], -GROUP_ORDER.index(g)))
def first_year(sp): return int(sp[:4]) if sp[:4].isdigit() else 0
def pcard(nm, ps, n, r, hz, sp):
    dec = first_year(sp) // 10 * 10
    return (f'<a href="/players/{ps}/" data-n="{E(nm.lower())}" data-d="{dec}">{E(nm)}{" ★" if hz else ""}<small>{sp} · {n} spot{"s" if n != 1 else ""}' +
            (f" · {r} record{'s' if r != 1 else ''}" if r else "") + "</small></a>")
pkey = lambda x: (-x[3], -x[2], x[0])
heis_p = sorted([x for x in pinfo if x[4]], key=lambda x: x[4])
pgroups = {g: sorted([x for x in pinfo if primary_group(x[0]) == g], key=pkey) for g in GROUP_ORDER}
pdecs = sorted({first_year(x[5]) // 10 * 10 for x in pinfo if first_year(x[5])})
pchips = '<button type="button" data-g="" aria-pressed="true">All</button>' + "".join(
    f'<button type="button" data-g="{g}" aria-pressed="false">{GROUP_LABEL[g]}</button>' for g in GROUP_ORDER if pgroups[g])
PSCRIPT = """<script>(()=>{const q=document.getElementById("pq"),d=document.getElementById("pd"),gb=document.getElementById("pg");let g="";
function run(){const t=q.value.trim().toLowerCase();let any=0;document.querySelectorAll("section[data-sec]").forEach(s=>{
const showSec=!g||s.dataset.sec===g;let n=0;s.querySelectorAll(".grid a").forEach(a=>{const ok=showSec&&(!t||a.dataset.n.includes(t))&&(!d.value||a.dataset.d===d.value);a.hidden=!ok;if(ok)n++});
s.hidden=!n;any+=n});document.getElementById("pnone").hidden=!!any}
q.addEventListener("input",run);d.addEventListener("input",run);
gb.addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;g=b.dataset.g;gb.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));run()});})();</script>"""
pbody = ('<div class="pf"><input id="pq" type="search" placeholder="Find a player…" aria-label="Find a player">'
         '<select id="pd" aria-label="Filter by era"><option value="">All eras</option>' +
         "".join(f'<option value="{d}">{d}s</option>' for d in reversed(pdecs)) + '</select></div>'
         f'<div class="chips" id="pg" role="group" aria-label="Filter by category">{pchips}</div>'
         f'<section data-sec="heis"><h2>Heisman Trophy Winners</h2><div class="grid">{"".join(pcard(*x) for x in heis_p)}</div></section>' +
         "".join(f'<section data-sec="{g}"><h2>{GROUP_LABEL[g]}</h2><div class="grid">{"".join(pcard(*x) for x in pgroups[g])}</div></section>'
                 for g in GROUP_ORDER if pgroups[g]) +
         '<p class="note" id="pnone" hidden>No players match.</p>'
         '<p class="note">Each player is listed under the category where most of his Record Book spots come from. Within each category, school records come first, then total top-10 spots. Eras go by first season.</p>' + PSCRIPT)
write("/players/", page("/players/", "Alabama Football Players and Records | The Crimson Ledger",
      "Every player in Alabama football's statistical Record Book, by passing, rushing, receiving, defense and kicking, with school records and Heisman winners.",
      [("Home", "/")], "The Players", f"{len(pinfo)} players appear among Alabama's top-10 statistical leaders. Search by name, or filter by category and era. ★ marks a Heisman Trophy winner.",
      [("Players", len(pinfo)), ("Heisman winners", len(HEIS))], pbody))
urls.append(("/players/", datetime.date.today().isoformat()))
print(f"players {len(pinfo)}")


# ---------- trivia (curated questions from data/trivia.json + questions generated from the game data and Record Book) ----------
import random
CURATED = json.load(open(os.path.join(ROOT, "data/trivia.json")))
STORY_TITLE = {st["slug"]: st["title"] for st in STORIES}
TQ = []
def addq(cat, q, a, wrong, x, link, link_text, key):
    wrong = [w for w in dict.fromkeys(wrong) if w != a]
    if len(wrong) < 3: return
    rnd = random.Random(key)
    TQ.append(dict(c=cat, q=q, a=a, w=rnd.sample(wrong, 3), x=x, l=link, lt=link_text))
for i, t in enumerate(CURATED):
    addq("Stories", t["q"], t["a"], t["w"], t["x"], f"/stories/{t['story']}/", f"Read: {STORY_TITLE.get(t['story'], 'the story')}", f"c{i}")

# Record Book: who holds each school record (skipped when the record is shared)
UNIT_WORD = {"Yards": "yards", "TDs": "touchdowns", "Rec": "catches", "Ints": "interceptions", "Tackles": "tackles", "Sacks": "sacks", "FGs": "field goals"}
SPAN_Q = {"career": "career", "season": "single-season", "game": "single-game"}
for cat in REC:
    for span, rows in cat["v"].items():
        if len(rows) < 4 or rows[1][0] in ("", "1"): continue
        if cat["s"] in ("Total yards", "Field goal %"): continue  # repeat the passing records / awkward to ask
        top = rows[0]
        names = [r[1] for r in rows[1:] if r[1] != top[1]]
        if len(set(names)) < 3: continue
        opp_txt = re.sub(r"\s*\(([^)]*)\)", r", \1", top[4])  # "Florida (SEC Championship Game)" -> "Florida, SEC Championship Game"
        when = f"{top[3]}" + (f" vs. {opp_txt}" if top[4] else "")
        qtext = ("Who kicked the longest field goal in Alabama history?" if cat["s"] == "Longest field goal"
                 else f"Who holds Alabama's {SPAN_Q[span]} record for {cat['s'].lower()}?")
        unit = UNIT_WORD.get(cat["unit"], "")
        addq("Record Book", qtext, top[1], names,
             f"{top[1]}: {top[2]}{' ' + unit if unit and not top[2].endswith('%') else ''} ({when}).", f"/players/{slug(top[1])}/", f"{top[1]}'s records", f"r{cat['s']}{span}")

# National title seasons that ended with a bowl or playoff win
TITLE_COACH = {int(y): c for y, c in re.findall(r'\[(\d{4}),"([A-Za-z]+)"\]', re.search(r"const TITLES=\[(.*?)\];", src).group(1))}
TITLE_GAME_NAME = {"BCS Championship": "BCS National Championship Game", "College Football Playoff Championship": "College Football Playoff National Championship"}
bowl_wins = [g for g in G if g["note"] and g["res"] == "W" and re.search(r"Bowl|Playoff|BCS", g["note"])]
post_all = [g for g in G if g["note"] and re.search(r"Bowl|Playoff|BCS|Championship", g["note"]) and "SEC" not in g["note"]]
for y in sorted(TITLES):
    gs = sorted([g for g in G if g["s"] == y], key=lambda g: g["d"])
    if not gs: continue
    last = gs[-1]
    if last["note"] and last["res"] == "W" and re.search(r"Bowl|Playoff|BCS|Championship", last["note"]):
        # Name the game by the date it was played: the 1979 season's Sugar Bowl was played on Jan. 1, 1980,
        # and "the 1979 Sugar Bowl" means the Penn State game a year earlier.
        bowl = TITLE_GAME_NAME.get(last["note"], last["note"])
        near = {g["opp"] for g in post_all if abs(g["s"] - y) <= 1}  # never offer a neighboring title game's opponent
        addq("Championships", f"Alabama's {y} national championship season ended with a win in the {bowl} on {fdate(last['d'])}. Who did Alabama beat?",
             last["opp"], next(w for w in ([g["opp"] for g in post_all if g["opp"] != last["opp"] and g["opp"] not in near and abs(g["s"] - y) <= span]
                                           for span in (12, 25, 99)) if len(set(w)) >= 3),
             f"Alabama won {score(last)} in the {last['d'][:4]} {bowl}.",
             f"/seasons/{y}/", f"The {y} season", f"t{y}")
coaches = sorted(set(TITLE_COACH.values()))
FULL = {"Wade": "Wallace Wade", "Thomas": "Frank Thomas", "Bryant": "Bear Bryant", "Stallings": "Gene Stallings", "Saban": "Nick Saban"}
for y, c in TITLE_COACH.items():
    if c in FULL and y < 1950:  # later title coaches are too easy to be worth asking
        era_coaches = sorted({v["coach"] for k, v in SEASONS.items() if abs(k - y) <= 30 and v["coach"] != FULL[c]
                              and sum(1 for z in SEASONS.values() if z["coach"] == v["coach"]) >= 3})
        addq("Championships", f"Who coached Alabama's {y} national championship team?", FULL[c], era_coaches,
             f"{y}: {rec(SEASONS[y]['w'], SEASONS[y]['l'], SEASONS[y]['t'])} under {FULL[c]}.", f"/seasons/{y}/", f"The {y} season", f"k{y}")

# Perfect seasons
perfect = [y for y in years if SEASONS[y]["l"] == 0 and SEASONS[y]["t"] == 0 and SEASONS[y]["w"] >= 9]
close = [y for y in years if SEASONS[y]["w"] >= 9 and SEASONS[y]["l"] == 1]
rp = random.Random("perfect")
for y in perfect:
    addq("Seasons", "Which of these Alabama teams finished with a perfect record?", str(y), [str(z) for z in rp.sample(close, min(8, len(close)))],
         f"The {y} team went {SEASONS[y]['w']}–0. The others each lost a game.", f"/seasons/{y}/", f"The {y} season", f"p{y}")

# Series records: never lost to (8+ meetings), and the most-played opponent
recent = lambda gs: max(g["s"] for g in gs) >= 1960
never = [o for o, gs in OPP.items() if len(gs) >= 8 and recent(gs) and not any(g["res"] == "L" for g in gs)]
lost_to = [o for o, gs in OPP.items() if len(gs) >= 8 and recent(gs) and any(g["res"] == "L" for g in gs)]
for o in never:
    w, l, t = wl(OPP[o])
    addq("Rivalries", "Alabama has played each of these teams at least eight times. Which one has never beaten Alabama?", o, lost_to,
         f"Alabama is {rec(w, l, t)} all-time against {o}.", f"/vs/{slug(o)}/", f"Alabama vs. {o}", f"n{o}")
most = sorted(OPP.items(), key=lambda kv: -len(kv[1]))
if len(most[0][1]) > len(most[1][1]):
    addq("Rivalries", "Which opponent has Alabama played more times than any other?", most[0][0], [o for o, _ in most[1:6]],
         f"{len(most[0][1])} meetings, more than any other team.", f"/vs/{slug(most[0][0])}/", f"Alabama vs. {most[0][0]}", "most")
big = max(G, key=lambda g: (g["a"] - g["o"], g["d"]))
others = sorted([g for g in G if g is not big and g["res"] == "W"], key=lambda g: -(g["a"] - g["o"]))[:8]
addq("Rivalries", "What is the most lopsided win in Alabama history?", f"{score(big)} vs. {big['opp']}, {big['d'][:4]}",
     [f"{score(g)} vs. {g['opp']}, {g['d'][:4]}" for g in others], f"Alabama beat {big['opp']} {score(big)} on {fdate(big['d'])}.",
     f"/seasons/{big['s']}/", f"The {big['s']} season", "big")

cats = {}
for q in TQ: cats[q["c"]] = cats.get(q["c"], 0) + 1
TCSS = """<style>
.label{font:600 12px/1.3 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.tq{max-width:640px;margin:28px auto 0}.tq .meta{display:flex;justify-content:space-between;font:600 12px/1.3 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.tq .bar{height:4px;background:var(--line);margin:10px 0 22px}.tq .bar i{display:block;height:100%;background:var(--crim);width:0;transition:width .3s}
.tq h2{border:0;padding:0;margin:0 0 18px;font-size:clamp(24px,5vw,32px);line-height:1.1;text-transform:none}
.opts{display:grid;gap:10px}.opts button{font:17px/1.35 var(--body);text-align:left;padding:14px 16px;border:1px solid var(--line);background:var(--surface);color:var(--fg);border-radius:2px;cursor:pointer}
.opts button:hover:not(:disabled){border-color:var(--fg)}.opts button:disabled{cursor:default}
.opts button.ok{border-color:#1F7A44;background:rgba(31,122,68,.12)}.opts button.no{border-color:var(--crim);background:rgba(158,27,50,.1)}
.why{margin-top:16px;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--crim);padding:14px 16px}.why b{font:600 12px/1 var(--mono);letter-spacing:.1em;text-transform:uppercase}
.why p{margin:6px 0 8px}.why a{font:600 13px/1 var(--mono);text-underline-offset:3px}
.tbtn{font:600 13px/1 var(--mono);letter-spacing:.08em;text-transform:uppercase;padding:13px 18px;border:0;background:#9E1B32;color:#fff;border-radius:2px;cursor:pointer;margin-top:18px}
.tbtn.alt{background:transparent;color:var(--fg);border:1px solid var(--fg)}
.done{text-align:center}.done .big{font:900 clamp(72px,18vw,120px)/1 var(--display);color:var(--crim)}.done .sq{font-size:22px;letter-spacing:2px;margin:6px 0 4px}
.tmode{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:8px}.tmode .tbtn{margin-top:10px}
@media (prefers-color-scheme:dark){.opts button.ok{border-color:#5CC98A}}
</style>"""
TJS = """<script>
const Q=__Q__;
(()=>{const $=id=>document.getElementById(id),box=$("tq");
const today=new Date(),ds=`${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,"0")}-${String(today.getDate()).padStart(2,"0")}`;
function rng(seed){let h=1779033703^seed.length;for(let i=0;i<seed.length;i++){h=Math.imul(h^seed.charCodeAt(i),3432918353);h=h<<13|h>>>19}
 return()=>{h=Math.imul(h^h>>>16,2246822507);h=Math.imul(h^h>>>13,3266489909);return((h^=h>>>16)>>>0)/4294967296}}
function shuffle(a,r){a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.floor(r()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a}
function pick(seed){const r=rng(seed),by={};Q.forEach((q,i)=>(by[q.c]=by[q.c]||[]).push(i));
 const plan={"Stories":4,"Record Book":3,"Championships":1,"Seasons":1,"Rivalries":1},out=[];
 Object.entries(plan).forEach(([c,n])=>out.push(...shuffle(by[c]||[],r).slice(0,n)));
 const rest=shuffle(Q.map((_,i)=>i).filter(i=>!out.includes(i)),r);while(out.length<10&&rest.length)out.push(rest.pop());
 return shuffle(out,r).map(i=>{const q=Q[i];return{...q,o:shuffle([q.a,...q.w],r)}})}
let set,n,score,marks,daily;
function start(isDaily){daily=isDaily;set=pick(isDaily?"daily-"+ds:"r"+Math.random());n=0;score=0;marks=[];show()}
function esc(s){return s.replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function show(){const q=set[n];box.innerHTML=`<div class="meta"><span>${daily?"Daily 10 · "+ds:"Practice round"}</span><span>${n+1} of ${set.length} · ${score} right</span></div>
 <div class="bar"><i style="width:${n/set.length*100}%"></i></div><div class="label">${esc(q.c)}</div><h2>${esc(q.q)}</h2>
 <div class="opts">${q.o.map((o,i)=>`<button type="button" data-i="${i}">${esc(o)}</button>`).join("")}</div><div id="why"></div>`;
 box.querySelectorAll(".opts button").forEach(b=>b.addEventListener("click",()=>answer(b)))}
function answer(b){const q=set[n],pickd=q.o[+b.dataset.i],ok=pickd===q.a;if(ok)score++;marks.push(ok);
 box.querySelectorAll(".opts button").forEach(x=>{x.disabled=true;if(q.o[+x.dataset.i]===q.a)x.classList.add("ok");else if(x===b)x.classList.add("no")});
 $("why").innerHTML=`<div class="why"><b>${ok?"Correct":"The answer: "+esc(q.a)}</b><p>${esc(q.x)}</p><a href="${q.l}">${esc(q.lt)} →</a></div>
 <button type="button" class="tbtn" id="next">${n+1<set.length?"Next question":"See your score"}</button>`;
 $("next").addEventListener("click",()=>{n++;n<set.length?show():finish()});$("next").focus({preventScroll:true})}
function finish(){const sq=marks.map(m=>m?"🟥":"⬜").join("");let best="";
 if(daily){try{localStorage.setItem("cl-trivia-"+ds,String(score))}catch(e){}}
 const line=score>=9?"Hall of Famer.":score>=7?"All-SEC.":score>=5?"Starter.":"Back to the film room.";
 box.innerHTML=`<div class="done"><div class="label">${daily?"Daily 10 · "+ds:"Practice round"}</div><div class="big">${score}/${set.length}</div>
 <div class="sq">${sq}</div><p>${line}</p>
 <div class="tmode"><button type="button" class="tbtn" id="share">Share your score</button><button type="button" class="tbtn alt" id="again">Practice round</button></div>
 <p class="note" id="sharemsg"></p><p class="note">${daily?"A new Daily 10 comes out every day at midnight.":"Practice rounds are random. The Daily 10 is the same for everyone each day."}</p></div>`;
 $("again").addEventListener("click",()=>start(false));
 $("share").addEventListener("click",async()=>{const t=`The Crimson Ledger ${daily?"Daily 10 · "+ds:"trivia"}: ${score}/${set.length}\\n${sq}\\nthecrimsonledger.com/trivia/`;
  try{if(navigator.share){await navigator.share({text:t});return}await navigator.clipboard.writeText(t);$("sharemsg").textContent="Copied. Paste it anywhere."}
  catch(e){$("sharemsg").textContent=t}})}
let prev=null;try{prev=localStorage.getItem("cl-trivia-"+ds)}catch(e){}
box.innerHTML=`<div class="done"><div class="label">Daily 10 · ${ds}</div><h2 style="text-align:center">Ten questions on Alabama football history</h2>
 <p>Everyone gets the same ten today. Every answer comes from the games, the Record Book or our stories.</p>
 ${prev!==null?`<p class="note">You scored ${prev}/10 on today's set.</p>`:""}
 <div class="tmode"><button type="button" class="tbtn" id="go">${prev!==null?"Play today's again":"Start the Daily 10"}</button><button type="button" class="tbtn alt" id="prac">Practice round</button></div></div>`;
$("go").addEventListener("click",()=>start(true));$("prac").addEventListener("click",()=>start(false));
})();
</script>"""
tbody = (TCSS + '<div class="tq" id="tq" aria-live="polite"></div>' +
         f'<p class="note" style="max-width:640px;margin:28px auto 0">{len(TQ)} questions in the bank: ' +
         ", ".join(f"{v} {k.lower()}" for k, v in cats.items()) +
         ". Record Book questions use the same Wikipedia leader tables as the Record Book, and update with it each week.</p>" +
         TJS.replace("__Q__", json.dumps(TQ, ensure_ascii=False).replace("</", "<\\/")))
write("/trivia/", page("/trivia/", "Alabama Football Trivia: The Daily 10 | The Crimson Ledger",
      "Ten Alabama football history questions every day, from the Rocky Block to the Record Book. Every answer is checked against the games and the stories.",
      [("Home", "/")], "Alabama Trivia", "A new set of ten questions every day, from the Rose Bowl in 1926 to last season's Record Book. Every answer comes with the story behind it.",
      [], tbody))
urls.append(("/trivia/", datetime.date.today().isoformat()))
print(f"trivia {len(TQ)} questions: {cats}")

# ---------- shared bits for the bowl, championship, coach and on-this-day pages ----------
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
RES_WORD = {"W": "win", "L": "loss", "T": "tie"}
def plural(n, word, pl=None): return f"{n} {word if n == 1 else (pl or word + 's')}"
def opp_a(o): return f'<a href="/vs/{slug(o)}/">{E(o)}</a>'
def game_line(g):   # "a 14–7 win over Penn State"
    return f'a {score(g)} {RES_WORD[g["res"]]} {({"W": "over", "L": "to", "T": "with"})[g["res"]]} {opp_a(g["opp"])}'
def story_a(g):
    st = STORY_BY_GAME.get(g["d"])
    return f'<a href="/stories/{st["slug"]}/">Read the story</a>' if st else ""
def extras(g, with_note=False):   # playoff round, landmark nickname, story link
    parts = ([note_html(g)] if with_note and g["note"] else []) + \
            ([E(ROUND[g["d"]])] if g["d"] in ROUND and not with_note else []) + \
            ([f"<i>{E(NICK[g['d']])}</i>"] if g["d"] in NICK else []) + ([story_a(g)] if story_a(g) else [])
    return " · ".join(p for p in parts if p)
def biggest_win(gs):
    ws = [g for g in gs if g["res"] == "W"]
    return max(ws, key=lambda g: (g["a"] - g["o"], g["d"])) if ws else None
def biggest_loss(gs):
    ls = [g for g in gs if g["res"] == "L"]
    return max(ls, key=lambda g: (g["o"] - g["a"], g["d"])) if ls else None
def fact_html(facts): return '<div class="facts">' + "".join(f'<div class="fact"><span>{E(k)}</span>{v}</div>' for k, v in facts) + "</div>" if facts else ""
def tbl(head, rows):   # a header starting with "#" is a number column
    th = "".join(f'<th class="num">{h[1:]}</th>' if h.startswith("#") else f"<th>{h}</th>" for h in head)
    return f'<div class="tbl"><table><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
def yr_cell(g):   # game year linked to its season page; January games note the season they belong to
    y = g["d"][:4]
    return f'<a href="/seasons/{g["s"]}/">{y}</a>' + (f'<small class="sub">{g["s"]} season</small>' if int(y) != g["s"] else "")
def conf_rec(y):
    S_ = SEASONS[y]
    try: return rec(int(S_["cw"]), int(S_["cl"]), int(S_["ct"] or 0))
    except ValueError: return "—"

# ---------- bowls ----------
BG = sorted([g for g in G if is_bowl_game(g)], key=lambda g: g["d"])
PO = sorted([g for g in G if is_cfp(g)], key=lambda g: g["d"])
TGS = sorted([g for g in G if g["note"] in TITLE_GAMES], key=lambda g: g["d"])
BY_BOWL = {}
for g in BG: BY_BOWL.setdefault(bowl_of(g) or "National title games", []).append(g)
BOWL_ORDER = sorted(BY_BOWL.items(), key=lambda kv: (-len(kv[1]), kv[0]))
REAL_BOWLS = [b for b, _ in BOWL_ORDER if b != "National title games"]
if BG:
    bw, bl, bt = wl(BG)
    def bowl_name_link(b):
        u = bowl_url(b) or ("/national-championships/" if b == "National title games" else None)
        return f'<a href="{u}">{E(b)}</a>' if u else E(b)
    body = "<h2>By bowl</h2>" + tbl(["Bowl", "#Games", "#Record", "#First", "#Latest"], [
        f'<tr><td>{bowl_name_link(b)}</td><td class="num">{len(gs)}</td><td class="num">{rec(*wl(gs))}</td><td class="num">{gs[0]["d"][:4]}</td><td class="num">{gs[-1]["d"][:4]}</td></tr>'
        for b, gs in BOWL_ORDER])
    body += ('<p class="note">Years are when each game was played. Renamed bowls count as one: the Hall of Fame and Outback Bowls are the ReliaQuest Bowl, '
             'and the Capital One Bowl is the Citrus Bowl. National title games are the BCS and College Football Playoff championship games.</p>')
    bc = {}
    for g in BG: bc.setdefault(g["coach"], []).append(g)
    body += "<h2>By coach</h2>" + tbl(["Coach", "#Bowl games", "#Record"], [
        f'<tr><td>{coach_link(c)}</td><td class="num">{len(v)}</td><td class="num">{rec(*wl(v))}</td></tr>'
        for c, v in sorted(bc.items(), key=lambda kv: (-len(kv[1]), kv[1][0]["d"]))])
    if PO:
        body += (f'<h2 id="playoff">College Football Playoff</h2><p>Alabama is {rec(*wl(PO))} in College Football Playoff games, which began with the 2014 season. '
                 'Semifinals and quarterfinals are played in the major bowls; first-round games are played on campus and are not counted as bowl games.</p>' +
                 game_table(list(reversed(PO)), True, show_season=True))
    bo = {}
    for g in BG: bo.setdefault(g["opp"], []).append(g)
    freq = sorted(((o, v) for o, v in bo.items() if len(v) >= 3), key=lambda kv: (-len(kv[1]), kv[0]))
    if freq:
        body += ("<h2>Most frequent bowl opponents</h2><div class=\"grid\">" + "".join(
            f'<a href="/vs/{slug(o)}/">{E(o)}<small>{rec(*wl(v))} · {len(v)} bowl games</small></a>' for o, v in freq) + "</div>")
    body += "<h2>Every bowl game</h2>" + game_table(list(reversed(BG)), True, show_season=True, show_coach=True)
    body += '<p class="note">Includes the BCS and College Football Playoff national title games. Records are on-field results.</p>'
    lede = (f"Alabama has played in {len(BG)} bowl games, an NCAA record, and is {rec(bw, bl, bt)} in them. The first was the {E(BG[0]['note'])} "
            f"on {fdate(BG[0]['d'])}, and the most recent was the {E(BG[-1]['note'])} on {fdate(BG[-1]['d'])}.")
    write("/bowls/", page("/bowls/", "Alabama Bowl History: Every Bowl Game and Record | The Crimson Ledger",
          f"Alabama's record in all {len(BG)} of its bowl games since the 1926 Rose Bowl, by bowl, coach and opponent, plus every College Football Playoff game.",
          [("Home", "/")], "Alabama Bowl History", lede,
          [("Bowl games", len(BG)), ("Record", rec(bw, bl, bt)), ("Bowl wins", bw), ("Different bowls", len(REAL_BOWLS))], body))
    urls.append(("/bowls/", BG[-1]["d"]))

    for b, gs in BY_BOWL.items():
        u = bowl_url(b)
        if not u: continue
        n = len(gs); last = gs[-1]
        cities = {}
        for g in gs: cities[g["city"]] = cities.get(g["city"], 0) + 1
        home_city = max(cities, key=cities.get)
        def where(g): return f"Played in {E(g['city'])}" if g["city"] and g["city"] != home_city else ""
        rows = [f'<tr><td><a href="/seasons/{g["s"]}/">{g["d"][:4]} {E(g["note"])}</a></td><td>{opp_a(g["opp"])}</td>'
                f'<td class="{g["res"]}">{g["res"]}</td><td class="num">{score(g)}</td><td>{coach_link(g["coach"])}</td>'
                f'<td class="wrap-ok">{" · ".join(x for x in [extras(g), where(g)] if x)}</td></tr>' for g in reversed(gs)]
        body = "<h2>Every appearance</h2>" + tbl(["Game", "Opponent", "Result", "#Score", "Coach", "Notes"], rows)
        if home_city: body += f'<p class="note">Played in {E(home_city)} unless noted.</p>'
        facts = []
        bw_, bl_ = biggest_win(gs), biggest_loss(gs)
        if bw_: facts.append(("Biggest win", f'{score(bw_)} over {opp_a(bw_["opp"])}, {bw_["d"][:4]}'))
        if bl_: facts.append(("Biggest loss", f'{score(bl_)} to {opp_a(bl_["opp"])}, {bl_["d"][:4]}'))
        facts.append(("Points scored", f'Alabama {sum(g["a"] for g in gs)}, opponents {sum(g["o"] for g in gs)}'))
        oc = {}
        for g in gs: oc.setdefault(g["opp"], []).append(g)
        rep_ = [(o, v) for o, v in oc.items() if len(v) > 1]
        if rep_: facts.append(("Repeat opponents", "; ".join(f'{opp_a(o)} {plural(len(v), "time")} ({rec(*wl(v))})' for o, v in sorted(rep_, key=lambda kv: -len(kv[1])))))
        cc = {}
        for g in gs: cc.setdefault(g["coach"], []).append(g)
        if len(cc) > 1: facts.append(("By coach", "; ".join(f'{coach_link(c)} {rec(*wl(v))}' for c, v in sorted(cc.items(), key=lambda kv: (-len(kv[1]), kv[1][0]["d"])))))
        body = "<h2>At a glance</h2>" + fact_html(facts) + body
        others = [x for x in REAL_BOWLS if x != b and bowl_url(x)]
        body += ("<h2>Alabama's other bowls</h2><div class=\"grid\">" + "".join(
            f'<a href="{bowl_url(x)}">{E(x)}<small>{rec(*wl(BY_BOWL[x]))} · {len(BY_BOWL[x])} games</small></a>' for x in others) + "</div>")
        body += '<a class="cta" href="/bowls/">Alabama bowl history</a>'
        most = " It is the bowl Alabama has played in most." if REAL_BOWLS and b == REAL_BOWLS[0] else ""
        lede = (f"Alabama has played in the {E(b)} {plural(n, 'time')} and has a {rec(*wl(gs))} record in it.{most} "
                f"The most recent appearance was {game_line(last)} on {fdate(last['d'])}." + (f" {E(BOWL_FORMER[b])}" if b in BOWL_FORMER else ""))
        write(u, page(u, f"Alabama {b} History: Every Appearance and Result | The Crimson Ledger",
              f"Alabama is {rec(*wl(gs))} in {n} {b} appearances. Every game, score, opponent and coach from {gs[0]['d'][:4]} to {last['d'][:4]}.",
              [("Home", "/"), ("Bowls", "/bowls/")], f"Alabama in the {b}", lede,
              [("Appearances", n), ("Record", rec(*wl(gs))), ("First", gs[0]["d"][:4]), ("Latest", last["d"][:4])], body))
        urls.append((u, last["d"]))
    print(f"bowls {len(BG)} games, {sum(1 for b in BY_BOWL if bowl_url(b))} bowl pages, playoff {rec(*wl(PO))}")

# ---------- national championships ----------
TY = sorted(y for y in TITLES if y in SEASONS)
def post_summary(y):
    ps = [g for g in BY_SEASON.get(y, []) if g["note"] and g["note"] != "Kick-off Classic"]
    return "; ".join(f'{RES_WORD[g["res"]].capitalize()} {score(g)} vs. {opp_a(g["opp"])}, {note_html(g)}' for g in ps) or "—"
if TY:
    tc = {}
    for y in TY: tc.setdefault(SEASONS[y]["coach"], []).append(y)
    tco = sorted(tc.items(), key=lambda kv: (-len(kv[1]), kv[1][0]))
    rows = [f'<tr><td><a href="/seasons/{y}/">{y}</a></td><td>{coach_link(SEASONS[y]["coach"])}</td><td class="num">{rec(SEASONS[y]["w"], SEASONS[y]["l"], SEASONS[y]["t"])}</td>'
            f'<td class="num">{SEASONS[y]["ap"] or "—"}</td><td class="wrap-ok">{post_summary(y)}</td></tr>' for y in reversed(TY)]
    body = "<h2>Every title season</h2>" + tbl(["Season", "Coach", "#Record", "#Final AP", "Postseason"], rows)
    if {1925, 1926, 1930, 1934, 1941} <= set(TY):
        body += ('<p class="note">Five titles (1925, 1926, 1930, 1934 and 1941) come from NCAA-recognized selectors rather than the AP or coaches\' poll. '
                 'The 1964 title (AP and UPI polls) and the 1973 title (UPI coaches\' poll) were voted before the bowl games, which Alabama lost. '
                 'The AP poll began in 1936.</p>')
    body += ("<h2>By coach</h2><div class=\"grid\">" + "".join(
        f'<a href="{coach_url(c) if c in COACH_PAGES else "/seasons/" + str(ys_[0]) + "/"}">{E(c)}<small>{plural(len(ys_), "title")} · {", ".join(map(str, ys_))}</small></a>'
        for c, ys_ in tco) + "</div>")
    if TGS:
        body += (f"<h2>National title games</h2><p>Alabama is {rec(*wl(TGS))} in BCS and College Football Playoff national championship games.</p>" +
                 game_table(list(reversed(TGS)), True, show_season=True, show_coach=True))
    body += '<a class="cta" href="/sec-championships/">Alabama\'s SEC championships</a>'
    if len(tco) > 1 and len(tco[0][1]) == len(tco[1][1]):
        top = f"{E(tco[0][0])} and {E(tco[1][0])} won {len(tco[0][1])} each."
    else:
        top = f"{E(tco[0][0])} won the most, {len(tco[0][1])}."
    lede = (f"Alabama claims {len(TY)} national championships, from {E(SEASONS[TY[0]]['coach'])}'s {TY[0]} team to "
            f"{E(SEASONS[TY[-1]]['coach'])}'s {TY[-1]} team. {top}")
    unbeaten = sum(1 for y in TY if SEASONS[y]["l"] == 0)
    write("/national-championships/", page("/national-championships/", f"Alabama National Championships: All {len(TY)} Title Seasons | The Crimson Ledger",
          f"Alabama claims {len(TY)} national championships ({TY[0]}–{TY[-1]}). Every title season's coach, record, final AP ranking and bowl result, plus every national title game.",
          [("Home", "/")], "Alabama National Championships", lede,
          [("National titles", len(TY)), ("Unbeaten title teams", unbeaten), ("Title-game record", rec(*wl(TGS))), ("Coaches", len(tc))], body))
    urls.append(("/national-championships/", G[-1]["d"]))

# ---------- SEC championships ----------
SCG = sorted([g for g in G if g["note"] == "SEC Championship"], key=lambda g: g["d"])
STY = [y for y in SEC_TITLES if y in SEASONS]
if STY:
    sc = {}
    for y in STY: sc.setdefault(SEASONS[y]["coach"], []).append(y)
    sco = sorted(sc.items(), key=lambda kv: (-len(kv[1]), kv[1][0]))
    def scg_cell(y):
        gg = [g for g in SCG if g["s"] == y]
        return f'{RES_WORD[gg[0]["res"]].capitalize()} {score(gg[0])} vs. {opp_a(gg[0]["opp"])}' if gg else "Standings"
    rows = [f'<tr><td><a href="/seasons/{y}/">{y}</a>{" ★" if y in TITLES else ""}</td><td>{coach_link(SEASONS[y]["coach"])}</td>'
            f'<td class="num">{rec(SEASONS[y]["w"], SEASONS[y]["l"], SEASONS[y]["t"])}</td><td class="num">{conf_rec(y)}</td><td>{scg_cell(y)}</td></tr>' for y in reversed(STY)]
    body = ("<h2>Every SEC title</h2>" + tbl(["Season", "Coach", "#Overall", "#SEC", "Decided by"], rows) +
            '<p class="note">★ Also a national championship season. SEC records are regular-season conference games. From 1933 to 1991 the champion was decided '
            'by the conference standings, and some titles were shared; since 1992 the SEC Championship Game has decided it.</p>')
    body += ("<h2>By coach</h2><div class=\"grid\">" + "".join(
        f'<a href="{coach_url(c) if c in COACH_PAGES else "/seasons/" + str(ys_[0]) + "/"}">{E(c)}<small>{plural(len(ys_), "title")} · {", ".join(map(str, ys_))}</small></a>'
        for c, ys_ in sco) + "</div>")
    if SCG:
        body += (f"<h2>SEC Championship Game</h2><p>Alabama has played in the SEC Championship Game {plural(len(SCG), 'time')} and is {rec(*wl(SCG))} in it.</p>" +
                 game_table(list(reversed(SCG)), True, show_season=True, show_coach=True))
    body += '<a class="cta" href="/national-championships/">Alabama\'s national championships</a>'
    lede = (f"Alabama has won {len(STY)} SEC championships, more than any other school, beginning with the conference's first season in 1933. "
            f"The most recent came in {STY[-1]}. {E(sco[0][0])} won {len(sco[0][1])} of them.")
    write("/sec-championships/", page("/sec-championships/", f"Alabama SEC Championships: All {len(STY)} Titles | The Crimson Ledger",
          f"Alabama has won {len(STY)} SEC football championships, the most of any school, from 1933 to {STY[-1]}. Every title season, plus Alabama's SEC Championship Game record.",
          [("Home", "/")], "Alabama SEC Championships", lede,
          [("SEC titles", len(STY)), ("Since 1992", sum(1 for y in STY if y >= 1992)), ("Title game record", rec(*wl(SCG)) if SCG else "—"), ("Coaches", len(sc))], body))
    urls.append(("/sec-championships/", SCG[-1]["d"] if SCG else G[-1]["d"]))
    print(f"titles: national {len(TY)}, SEC {len(STY)}")

# ---------- coach pages (coaches with two or more seasons) ----------
COACH_ORDER = sorted(CO.values(), key=lambda c: c["a"])
WIN_RANK = {c["n"]: i for i, c in enumerate(sorted(CO.values(), key=lambda c: (-c["w"], c["a"])), 1)}
CUR_COACH = SEASONS[years[-1]]["coach"]
paged = [c for c in COACH_ORDER if c["n"] in COACH_PAGES]
for i, c in enumerate(paged):
    name = c["n"]
    gs = sorted([g for g in G if g["coach"] == name], key=lambda g: g["d"])
    ys, span = coach_years(name)
    w_, l_, t_ = c["w"], c["l"], c["t"]
    nt = sum(1 for y in ys if y in TITLES); ns = sum(1 for y in ys if y in SEC_TITLES)
    bowls = [g for g in gs if is_bowl_game(g)]
    won = [x for x in [plural(nt, "national championship") if nt else "", plural(ns, "SEC title") if ns else ""] if x]
    lede = (f"{E(name)} coached Alabama for {len(ys)} seasons ({span}) and went {rec(w_, l_, t_)} on the field." +
            (f" His teams won {' and '.join(won)}." if won else "") +
            f" His {w_} wins rank No. {WIN_RANK[name]} among Alabama's {len(CO)} head coaches.")
    tiles = [("Record", rec(w_, l_, t_)), ("Win pct", pf(pct(w_, l_, t_))), ("Seasons", len(ys))]
    if nt: tiles.append(("National titles", nt))
    if ns: tiles.append(("SEC titles", ns))
    if bowls: tiles.append(("Bowl record", rec(*wl(bowls))))
    srows = [f'<tr><td><a href="/seasons/{y}/">{y}</a></td><td class="num">{rec(SEASONS[y]["w"], SEASONS[y]["l"], SEASONS[y]["t"])}</td>'
             f'<td class="num">{conf_rec(y)}</td><td class="wrap-ok">{E(SEASONS[y]["post"]) or "—"}</td><td class="num">{SEASONS[y]["ap"] or "—"}</td>'
             f'<td>{", ".join(x for x in ["National" if y in TITLES else "", "SEC" if y in SEC_TITLES else ""] if x)}</td></tr>' for y in ys]
    body = "<h2>Season by season</h2>" + tbl(["Season", "#Record", "#Conf.", "Postseason", "#Final AP", "Titles"], srows)
    facts = []
    for code, lab in (("H", "Home"), ("A", "Away"), ("N", "Neutral sites")):
        sub = [g for g in gs if g["loc"] == code]
        if sub: facts.append((lab, rec(*wl(sub))))
    run = best = 0
    for g in gs:
        run = run + 1 if g["res"] == "W" else 0; best = max(best, run)
    if best > 1: facts.append(("Longest win streak", f"{best} games"))
    bw_ = biggest_win(gs)
    if bw_: facts.append(("Biggest win", f'{score(bw_)} over {opp_a(bw_["opp"])}, {fdate(bw_["d"])}'))
    au = [g for g in gs if g["opp"] == "Auburn"]
    if au: facts.append(("Iron Bowl", f'<a href="/iron-bowl/">{rec(*wl(au))}</a> against Auburn'))
    facts.append(("First game", f'{fdate(gs[0]["d"])}: {game_line(gs[0])}'))
    facts.append(("Latest game" if name == CUR_COACH else "Last game", f'{fdate(gs[-1]["d"])}: {game_line(gs[-1])}'))
    body += "<h2>At a glance</h2>" + fact_html(facts)
    lm = [g for g in gs if g["d"] in NICK]
    if lm:
        body += ("<h2>Landmark games</h2><div class=\"facts\">" + "".join(
            f'<div class="fact"><span>{fdate(g["d"])}</span><b>{E(NICK[g["d"]])}</b><br>{game_line(g)[0].upper() + game_line(g)[1:]}'
            f'{(" in the " + note_html(g)) if g["note"] else ""}.{(" " + story_a(g)) if story_a(g) else ""}</div>' for g in lm) + "</div>")
    post = [g for g in gs if g["note"] and g["note"] != "Kick-off Classic"]
    if post: body += "<h2>Postseason games</h2>" + game_table(list(reversed(post)), True, show_season=True)
    po = {}
    for g in gs: po.setdefault(g["opp"], []).append(g)
    body += (f"<h2>Against every opponent</h2><p>{E(name)} faced {plural(len(po), 'opponent')} at Alabama.</p>" +
             tbl(["Opponent", "#Games", "#Record"], [f'<tr><td>{opp_a(o)}</td><td class="num">{len(v)}</td><td class="num">{rec(*wl(v))}</td></tr>'
                                                    for o, v in sorted(po.items(), key=lambda kv: (-len(kv[1]), kv[0]))]))
    sts = list({st["slug"]: st for y in ys for st in STORY_BY_SEASON.get(y, [])}.values())
    if sts:
        body += ("<h2>Stories from his era</h2><div class=\"grid\">" + "".join(
            f'<a href="/stories/{st["slug"]}/">{E(st["title"])}</a>' for st in sts) + "</div>")
    prev_ = f'<a href="{coach_url(paged[i-1]["n"])}">← {E(paged[i-1]["n"])}</a>' if i else "<span></span>"
    next_ = f'<a href="{coach_url(paged[i+1]["n"])}">{E(paged[i+1]["n"])} →</a>' if i + 1 < len(paged) else "<span></span>"
    body += f'<nav class="pn" aria-label="Other coaches">{prev_}<a href="/coaches/">All coaches</a>{next_}</nav>'
    path = coach_url(name)
    write(path, page(path, f"{name} at Alabama: Record, Seasons and Titles | The Crimson Ledger",
          f"{name} went {rec(w_, l_, t_)} as Alabama's head coach ({span}). Season-by-season records, bowl games, titles and his record against every opponent.",
          [("Home", "/"), ("Coaches", "/coaches/")], name, lede, tiles, body))
    urls.append((path, gs[-1]["d"]))
print(f"coach pages {len(paged)}")

# ---------- on this day: one page per calendar date with at least one game ----------
OTD = {}
for g in G: OTD.setdefault(g["d"][5:], []).append(g)
def otd_label(k): m, d = k.split("-"); return f"{MONTHS[int(m) - 1]} {int(d)}"
def otd_url(k): m, d = k.split("-"); return f"/on-this-day/{MONTHS[int(m) - 1].lower()}-{int(d)}/"
SEASON_ORDER = lambda k: ((int(k[:2]) - 8) % 12, k)   # August first, as the season runs
OTD_KEYS = sorted(OTD, key=SEASON_ORDER)
for i, k in enumerate(OTD_KEYS):
    gs = sorted(OTD[k], key=lambda g: g["d"], reverse=True)
    lab = otd_label(k); n = len(gs); w_, l_, t_ = wl(gs)
    if n == 1:
        lede = f"Alabama has played once on {lab}: {game_line(gs[0])} in {gs[0]['d'][:4]}."
    else:
        lede = (f"Alabama has played {n} games on {lab} and is {rec(w_, l_, t_)} on this date. "
                f"The first was in {gs[-1]['d'][:4]} and the most recent in {gs[0]['d'][:4]}.")
    facts = []
    if n > 1:
        bw_ = biggest_win(gs)
        if bw_: facts.append(("Biggest win", f'{score(bw_)} over {opp_a(bw_["opp"])}, {bw_["d"][:4]}'))
        ps = [g for g in gs if g["note"] and g["note"] != "Kick-off Classic"]
        if ps: facts.append(("Postseason games", f"{len(ps)} ({rec(*wl(ps))})"))
        oc = {}
        for g in gs: oc.setdefault(g["opp"], []).append(g)
        mo = max(oc.items(), key=lambda kv: (len(kv[1]), kv[1][0]["d"]))
        if len(mo[1]) > 1: facts.append(("Most common opponent", f'{opp_a(mo[0])}, {plural(len(mo[1]), "time")} ({rec(*wl(mo[1]))})'))
        facts.append(("Points scored", f'Alabama {sum(g["a"] for g in gs)}, opponents {sum(g["o"] for g in gs)}'))
    lm = [g for g in gs if g["d"] in NICK]
    for g in lm: facts.insert(0, ("Landmark game", f'{g["d"][:4]}: <b>{E(NICK[g["d"]])}</b>, {game_line(g)}'))
    body = ("<h2>At a glance</h2>" + fact_html(facts) if facts else "")
    rows = [f'<tr><td>{yr_cell(g)}</td><td>{opp_a(g["opp"])}</td><td class="{g["res"]}">{g["res"]}</td><td class="num">{score(g)}</td>'
            f'<td>{E(site_txt(g))}</td><td>{coach_link(g["coach"])}</td><td class="wrap-ok">{extras(g, with_note=True)}</td></tr>' for g in gs]
    body += f"<h2>Every game on {lab}</h2>" + tbl(["Year", "Opponent", "Result", "#Score", "Site", "Coach", "Notes"], rows)
    if n <= 2:
        body += f"<h2>{'The season' if n == 1 else 'The seasons'}</h2>" + "".join(f"<p>{season_line(g['s'])}</p>" for g in reversed(gs))
    sts = [st for st in STORIES if (st.get("date") or "")[5:] == k]
    if sts:
        body += "<h2>Stories from this date</h2><div class=\"grid\">" + "".join(f'<a href="/stories/{st["slug"]}/">{E(st["title"])}</a>' for st in sts) + "</div>"
    pk, nk = OTD_KEYS[i - 1], OTD_KEYS[(i + 1) % len(OTD_KEYS)]
    body += (f'<nav class="pn" aria-label="Other dates"><a href="{otd_url(pk)}">← {otd_label(pk)}</a><a href="/on-this-day/">All dates</a>'
             f'<a href="{otd_url(nk)}">{otd_label(nk)} →</a></nav>')
    path = otd_url(k)
    write(path, page(path, f"Alabama Football On This Day: {lab} | The Crimson Ledger",
          f"Every Alabama football game played on {lab}: " + (f"{n} games since {gs[-1]['d'][:4]}, a {rec(w_, l_, t_)} record" if n > 1 else f"the {gs[0]['d'][:4]} game against {gs[0]['opp']}") +
          ", with scores, opponents and coaches.",
          [("Home", "/"), ("On This Day", "/on-this-day/")], f"Alabama on {lab}", lede,
          [("Game" if n == 1 else "Games", n), ("Record", rec(w_, l_, t_))] + ([("Year", gs[0]["d"][:4])] if n == 1 else [("First", gs[-1]["d"][:4]), ("Latest", gs[0]["d"][:4])]), body))
    urls.append((path, gs[0]["d"]))
months_ = []
for k in OTD_KEYS:
    if not months_ or months_[-1][0] != k[:2]: months_.append((k[:2], []))
    months_[-1][1].append(k)
body = "".join(f"<h2>{MONTHS[int(m) - 1]}</h2><div class=\"grid\">" + "".join(
    f'<a href="{otd_url(k)}">{otd_label(k)}<small>{plural(len(OTD[k]), "game")} · {rec(*wl(OTD[k]))}</small></a>' for k in ks) + "</div>" for m, ks in months_)
write("/on-this-day/", page("/on-this-day/", "Alabama Football On This Day: Every Game by Date | The Crimson Ledger",
      f"Every Alabama football game since 1892, sorted by calendar date. Pick any of {len(OTD)} dates to see every game Alabama played on it.",
      [("Home", "/")], "Alabama On This Day",
      f"Alabama has played on {len(OTD)} different calendar dates since 1892, from {otd_label(OTD_KEYS[0])} to {otd_label(OTD_KEYS[-1])}. Pick a date to see every game played on it.",
      [("Dates", len(OTD)), ("Games", len(G))], body))
urls.append(("/on-this-day/", G[-1]["d"]))
print(f"on this day {len(OTD)} dates")


# ---------- /games/ and /records/: the built home page with a different set of sections shown ----------
home = open(os.path.join(ROOT, "index.html")).read()
assert '<body data-view="home">' in home, "rebuild index.html with tools/build_site.py first"
VIEWS = [("games", "/games/", "The Game Book: Every Alabama Football Game Since 1892 | The Crimson Ledger",
          f"Search all {len(G):,} Alabama football games since 1892 by year, opponent, bowl or nickname, and filter by result, site and decade."),
         ("records", "/records/", "Alabama Football Record Book: Career, Season and Game Leaders | The Crimson Ledger",
          "Alabama football's individual statistical leaders: career, single-season and single-game top 10s in passing, rushing, receiving, defense and kicking.")]
DEFAULT_DESC = re.search(r'<meta name="description" content="([^"]*)">', home).group(1)
for view, path, title, desc in VIEWS:
    h = home.replace('<body data-view="home">', f'<body data-view="{view}">', 1)
    h = h.replace("<title>The Crimson Ledger</title>", f"<title>{E(title)}</title>", 1)
    h = h.replace('<meta property="og:title" content="The Crimson Ledger">', f'<meta property="og:title" content="{E(title)}">', 1)
    h = h.replace(f'content="{DEFAULT_DESC}"', f'content="{E(desc)}"')
    h = h.replace(f'<link rel="canonical" href="{SITE}/">', f'<link rel="canonical" href="{SITE}{path}">', 1)
    h = h.replace(f'<meta property="og:url" content="{SITE}/">', f'<meta property="og:url" content="{SITE}{path}">', 1)
    h = h.replace(f'<a href="{path}">', f'<a href="{path}" aria-current="page">', 1)
    h = h.replace(f'<a class="m" href="{path}">', f'<a class="m" href="{path}" aria-current="page">', 1)
    write(path, h)
    urls.append((path, G[-1]["d"]))
print("views games, records")

# ---------- sitemap + robots ----------
today = datetime.date.today().isoformat()
touch("/", open(os.path.join(ROOT, "index.html")).read())
sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
      f"<url><loc>{SITE}/</loc><lastmod>{PAGE_DATES['/'][1]}</lastmod></url>"]
sm += [f"<url><loc>{SITE}{p}</loc><lastmod>{PAGE_DATES.get(p, [None, d])[1]}</lastmod></url>" for p, d in urls]
live = {"/"} | {p for p, _ in urls}
json.dump({k: v for k, v in sorted(PAGE_DATES.items()) if k in live}, open(DATES_FILE, "w"), indent=0)
sm.append("</urlset>")
open(os.path.join(ROOT, "sitemap.xml"), "w").write("\n".join(sm) + "\n")
open(os.path.join(ROOT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
print(f"opponents {len(OPP)}, seasons {len(years)}, sitemap urls {len(urls) + 1}")
