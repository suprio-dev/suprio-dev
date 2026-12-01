#!/usr/bin/env python3
"""
Generates ONE animated SVG for a GitHub profile README (stats-city.svg):
  a 3D isometric 'contribution city' that merges streak + heatmap + runner + radar + languages.

Legacy generators below (streak/overview/heatmap/runner) are kept but no longer written.
  stats-streak.svg    total contributions + current / longest streak
  stats-overview.svg  profile numbers + top languages
  stats-heatmap.svg   animated contribution heatmap (last 365 days)
  stats-runner.svg    contribution graph + a bot running along it (replaces activity graph & snake)

Pure standard library. Run daily from a GitHub Action (see update-stats.yml).

Env:
  GH_USER   GitHub username (default: suprio-dev)
  GH_TOKEN  token (GITHUB_TOKEN works). Without it the script falls back to
            scraping the public contribution calendar, and REST calls are
            rate-limited.
  OUT_DIR   where to write the SVGs (default: assets/ in the repository root)
Flags:
  --sample  use sample repo/language numbers (only for previewing the design)
"""
import os, sys, re, json, html, datetime as dt, urllib.request

USER = os.environ.get("GH_USER", "suprio-dev")
TOKEN = os.environ.get("GH_TOKEN", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.environ.get("OUT_DIR", "assets")
OUT = OUT_DIR if os.path.isabs(OUT_DIR) else os.path.join(ROOT, OUT_DIR)
SAMPLE = "--sample" in sys.argv
NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date()
UPDATED = NOW.strftime("%Y-%m-%d") + " UTC"
MONO = "JetBrains Mono, Consolas, Menlo, monospace"
BG, EDGE = "#080D1A", "#22D3EE"


def esc(s):
    return html.escape(str(s), quote=False)


# ----------------------------------------------------------------- network
def http(url, data=None, headers=None, timeout=30):
    h = {"User-Agent": "profile-stats-bot"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def rest(path):
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return json.loads(http("https://api.github.com" + path, headers=h))


def gql(query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    res = json.loads(http("https://api.github.com/graphql", data=body,
                          headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}))
    if res.get("errors"):
        raise RuntimeError(res["errors"])
    return res["data"]


# --------------------------------------------------------- contribution days
def days_graphql(a, b):
    q = ("query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){contributionsCollection(from:$f,to:$t)"
         "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}")
    d = gql(q, {"l": USER, "f": f"{a}T00:00:00Z", "t": f"{b}T23:59:59Z"})
    out = {}
    for w in d["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in w["contributionDays"]:
            out[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
    return out


def days_scrape(a, b):
    h = http(f"https://github.com/users/{USER}/contributions?from={a}&to={b}", headers={"User-Agent": "Mozilla/5.0"})
    cells = re.findall(r'<td[^>]*?data-date="([\d-]+)"[^>]*?id="([^"]+)"', h)
    tips = dict(re.findall(r'<tool-tip[^>]*?for="([^"]+)"[^>]*>([^<]*)</tool-tip>', h))
    out = {}
    for date, cid in cells:
        m = re.match(r"(\d+) contribution", tips.get(cid, ""))
        out[dt.date.fromisoformat(date)] = int(m.group(1)) if m else 0
    return out


def get_days(a, b):
    if TOKEN:
        try:
            return days_graphql(a, b)
        except Exception as e:  # fall back to the public calendar
            print("graphql failed, scraping instead:", str(e)[:120])
    out = days_scrape(a, b)
    return {d: c for d, c in out.items() if a <= d <= b}


# ------------------------------------------------------------------ streaks
def streaks(days):
    run, start = 0, None
    best = (0, None, None)
    for d in sorted(days):
        if days[d] > 0:
            if run == 0:
                start = d
            run += 1
            if run > best[0]:
                best = (run, start, d)
        else:
            run = 0
    d = TODAY if days.get(TODAY, 0) > 0 else TODAY - dt.timedelta(days=1)
    cur, end = 0, d
    while days.get(d, 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_start = d + dt.timedelta(days=1) if cur else None
    return (cur, cur_start, end if cur else None), best


def fmt_d(d):
    return f"{d.strftime('%b')} {d.day}"


def rng(s, e):
    if not s:
        return "—"
    if s == e:
        return f"{fmt_d(s)}, {s.year}"
    if s.year == e.year:
        return f"{fmt_d(s)} - {fmt_d(e)}"
    return f"{fmt_d(s)}, {s.year} - {fmt_d(e)}, {e.year}"


# ------------------------------------------------------------------- helpers
def rev(delay, body, rise=10):
    """Fade + rise in once, after `delay` seconds (visible by default for non-animated viewers)."""
    T = round(delay + 0.7, 2)
    a = round(delay / T, 4)
    return (f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 {rise};0 {rise};0 0" '
            f'keyTimes="0;{a};1" dur="{T}s" fill="freeze"/>{body}</g>')


def card(x, y, w, h):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{BG}" stroke="{EDGE}" stroke-opacity="0.3" stroke-width="1.5"/>'


def svg(w, h, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{esc(title)}"><title>{esc(title)}</title>\n{body}\n</svg>\n')


def updated_label(x, y):
    return (f'<text x="{x}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="9.5" fill="#475569">'
            f'updated {UPDATED}</text>')


# --------------------------------------------------------------- streak card
def streak_svg(total, since, cur, longest):
    parts = [card(2, 2, 796, 196)]
    for x in (268, 532):
        parts.append(f'<line x1="{x}" y1="34" x2="{x}" y2="160" stroke="#1E293B" stroke-width="1.5"/>')

    def col(cx, num, label, sub, delay, big=True):
        return rev(delay, (
            f'<text x="{cx}" y="100" text-anchor="middle" font-family="{MONO}" font-size="38" font-weight="800" fill="#E2E8F0">{esc(num)}</text>'
            f'<text x="{cx}" y="156" text-anchor="middle" font-family="{MONO}" font-size="13" font-weight="700" fill="#22D3EE">{esc(label)}</text>'
            f'<text x="{cx}" y="176" text-anchor="middle" font-family="{MONO}" font-size="11" fill="#64748B">{esc(sub)}</text>'))

    parts.append(col(135, f"{total:,}", "Total Contributions", f"{fmt_d(since)}, {since.year} - Present", 0.2))
    parts.append(col(665, f"{longest[0]:,}", "Longest Streak", rng(longest[1], longest[2]), 0.6))

    # centre: ring + flame
    n, s, e = cur
    frac = min(1.0, n / longest[0]) if longest[0] else 0
    live = n > 0
    ring_col = "#22D3EE" if live else "#334155"
    T = 1.9
    a = round(0.4 / T, 4)
    ring = ""
    if frac > 0:
        off = round(1 - frac, 4)
        ring = (f'<circle cx="400" cy="86" r="44" fill="none" stroke="{ring_col}" stroke-opacity="0.18" stroke-width="13" transform="rotate(-90 400 86)" '
                f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="{off}"><animate attributeName="stroke-dashoffset" values="1;1;{off}" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/>'
                f'<animate attributeName="stroke-opacity" values="0.1;0.3;0.1" dur="2.4s" begin="{T}s" repeatCount="indefinite"/></circle>'
                f'<circle cx="400" cy="86" r="44" fill="none" stroke="{ring_col}" stroke-width="7" transform="rotate(-90 400 86)" '
                f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="{off}"><animate attributeName="stroke-dashoffset" values="1;1;{off}" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/></circle>')
    flame_col = ("#FB923C", "#FBBF24") if live else ("#475569", "#64748B")
    flame = (f'<circle cx="400" cy="42" r="12" fill="{BG}"/>'
             f'<g transform="translate(400,42)"><g><animateTransform attributeName="transform" type="scale" values="1;1.14;1" dur="1.4s" repeatCount="indefinite"/>'
             f'<path d="M0 -11 C7 -4 9 2 5 8 C3 11 -3 11 -5 8 C-9 2 -3 -2 0 -11Z" fill="{flame_col[0]}"/>'
             f'<path d="M0 -3 C3 1 4 4 2 7 C1 8 -1 8 -2 7 C-4 4 -2 1 0 -3Z" fill="{flame_col[1]}"/></g></g>')
    parts.append(
        f'<circle cx="400" cy="86" r="44" fill="none" stroke="#1E293B" stroke-width="7"/>{ring}{flame}'
        + rev(0.4, f'<text x="400" y="98" text-anchor="middle" font-family="{MONO}" font-size="32" font-weight="800" fill="#E2E8F0">{n}</text>', rise=6)
        + rev(0.4, f'<text x="400" y="156" text-anchor="middle" font-family="{MONO}" font-size="13" font-weight="700" fill="#FB923C">Current Streak</text>'
                   f'<text x="400" y="176" text-anchor="middle" font-family="{MONO}" font-size="11" fill="#64748B">{esc(rng(s, e))}</text>'))
    parts.append(updated_label(784, 192))
    return svg(800, 200, "GitHub contribution streak", "\n".join(parts))


# ------------------------------------------------------------ overview card
LANGC = {"JavaScript": "#F1E05A", "HTML": "#E34C26", "CSS": "#8B5CF6", "Python": "#3776AB", "Java": "#F89820",
         "C": "#94A3B8", "C++": "#F34B7D", "TypeScript": "#3178C6", "Shell": "#89E051", "SCSS": "#C6538C",
         "Jupyter Notebook": "#DA5B0B", "EJS": "#A91E50", "Dockerfile": "#38BDF8"}
PAL = ["#22D3EE", "#A78BFA", "#34D399", "#FBBF24", "#F472B6", "#FB923C"]


def overview_svg(rows, langs):
    p = [card(2, 2, 388, 272), card(410, 2, 388, 272)]
    p.append(f'<text x="26" y="36" font-family="{MONO}" font-size="12" font-weight="700" letter-spacing="2" fill="#22D3EE">GITHUB OVERVIEW</text>'
             f'<line x1="26" y1="48" x2="366" y2="48" stroke="#1E293B"/>')
    for i, (label, val) in enumerate(rows[:7]):
        y = 78 + i * 28
        c = PAL[i % len(PAL)]
        p.append(rev(0.15 + i * 0.12, (
            f'<rect x="26" y="{y-11}" width="8" height="8" rx="2.5" fill="{c}"/>'
            f'<text x="44" y="{y-3}" font-family="{MONO}" font-size="13" fill="#94A3B8">{esc(label)}</text>'
            f'<text x="366" y="{y-3}" text-anchor="end" font-family="{MONO}" font-size="15" font-weight="800" fill="#E2E8F0">{esc(val)}</text>'), rise=6))
    p.append(f'<text x="434" y="36" font-family="{MONO}" font-size="12" font-weight="700" letter-spacing="2" fill="#A78BFA">TOP LANGUAGES</text>'
             f'<line x1="434" y1="48" x2="774" y2="48" stroke="#1E293B"/>')
    if not langs:
        p.append(f'<text x="434" y="110" font-family="{MONO}" font-size="12" fill="#64748B">Language data appears after the</text>'
                 f'<text x="434" y="130" font-family="{MONO}" font-size="12" fill="#64748B">first automatic daily update.</text>')
    else:
        total = sum(b for _, b in langs) or 1
        mx = max(b for _, b in langs)
        for i, (name, b) in enumerate(langs[:5]):
            y = 80 + i * 38
            c = LANGC.get(name, PAL[i % len(PAL)])
            W = max(6, round(338 * b / mx))
            d = 0.3 + i * 0.15
            T = round(d + 1.0, 2)
            a = round(d / T, 4)
            p.append(rev(d, (
                f'<circle cx="440" cy="{y-4}" r="5" fill="{c}"/>'
                f'<text x="454" y="{y}" font-family="{MONO}" font-size="13" font-weight="700" fill="#E2E8F0">{esc(name)}</text>'
                f'<text x="774" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#94A3B8">{b*100/total:.1f}%</text>'
                f'<rect x="434" y="{y+8}" width="338" height="7" rx="3.5" fill="#1E293B"/>'
                f'<rect x="434" y="{y+8}" width="{W}" height="7" rx="3.5" fill="{c}"><animate attributeName="width" values="0;0;{W}" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/></rect>'), rise=6))
    p.append(updated_label(782, 264))
    return svg(800, 276, "GitHub overview and top languages", "\n".join(p))


# ----------------------------------------------------------------- heatmap
LV = ["#111A2E", "#155E75", "#0891B2", "#22D3EE", "#A5F3FC"]


def heatmap_svg(days, year_total):
    start = TODAY - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)  # back to Sunday
    mx = max([c for c in days.values()] + [1])

    def level(c):
        if c <= 0:
            return 0
        r = c / mx
        return 1 if r <= .25 else 2 if r <= .5 else 3 if r <= .75 else 4

    x0, y0, pitch, cs = 34, 62, 14, 11
    ncol = ((TODAY - start).days // 7) + 1
    cols, months = [], []
    for ci in range(ncol):
        cells = []
        for r in range(7):
            d = start + dt.timedelta(days=ci * 7 + r)
            if d > TODAY:
                break
            c = days.get(d, 0)
            cells.append(f'<rect x="{x0+ci*pitch}" y="{y0+r*pitch}" width="{cs}" height="{cs}" rx="2.5" fill="{LV[level(c)]}"><title>{c} contributions on {d.isoformat()}</title></rect>')
            if d.day == 1 and (not months or ci - months[-1][0] >= 3):
                months.append((ci, d.strftime("%b")))
        dly = round(ci * 0.03, 2)
        T = round(dly + 0.5, 2)
        a = round(dly / T, 4)
        cols.append(f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/>'
                    f'<animateTransform attributeName="transform" type="translate" values="0 8;0 8;0 0" keyTimes="0;{a};1" dur="{T}s" fill="freeze"/>{"".join(cells)}</g>')
    if not months or months[0][0] >= 3:
        months.insert(0, (0, (start + dt.timedelta(days=3)).strftime("%b")))
    p = [card(2, 2, 796, 200),
         '<defs><linearGradient id="sw" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#67E8F9" stop-opacity="0"/>'
         '<stop offset="0.5" stop-color="#67E8F9" stop-opacity="0.35"/><stop offset="1" stop-color="#67E8F9" stop-opacity="0"/></linearGradient>'
         f'<clipPath id="grid"><rect x="{x0-2}" y="{y0-2}" width="{ncol*pitch+2}" height="{7*pitch+2}"/></clipPath></defs>',
         f'<text x="26" y="32" font-family="{MONO}" font-size="12" font-weight="700" letter-spacing="2" fill="#22D3EE">CONTRIBUTION ACTIVITY</text>',
         f'<text x="774" y="32" text-anchor="end" font-family="{MONO}" font-size="12" fill="#94A3B8">{year_total:,} contributions in the last year</text>']
    for ci, name in months:
        p.append(f'<text x="{x0+ci*pitch}" y="54" font-family="{MONO}" font-size="10" fill="#64748B">{name}</text>')
    for r, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        p.append(f'<text x="28" y="{y0+r*pitch+9}" text-anchor="end" font-family="{MONO}" font-size="9" fill="#64748B">{name}</text>')
    p.extend(cols)
    # sweeping light + today marker
    p.append(f'<g clip-path="url(#grid)"><rect x="{x0-90}" y="{y0-4}" width="90" height="{7*pitch+6}" fill="url(#sw)">'
             f'<animate attributeName="x" values="{x0-90};{x0+ncol*pitch};{x0+ncol*pitch}" keyTimes="0;0.55;1" dur="7s" begin="2.5s" repeatCount="indefinite"/></rect></g>')
    tci, tr = (TODAY - start).days // 7, (TODAY - start).days % 7
    p.append(f'<rect x="{x0+tci*pitch-2}" y="{y0+tr*pitch-2}" width="{cs+4}" height="{cs+4}" rx="4" fill="none" stroke="#FBBF24" stroke-width="1.6" opacity="0">'
             f'<animate attributeName="opacity" values="0;0;1;0.2;1" keyTimes="0;0.01;0.1;0.6;1" dur="2s" begin="{round(ncol*0.03+0.5,2)}s" repeatCount="indefinite"/></rect>')
    # legend + footer
    p.append(f'<text x="26" y="190" font-family="{MONO}" font-size="9.5" fill="#475569">updated {UPDATED}</text>')
    lx = 774 - (5 * 14 + 70)
    p.append(f'<text x="{lx}" y="190" font-family="{MONO}" font-size="10" fill="#64748B">Less</text>')
    for i, c in enumerate(LV):
        p.append(f'<rect x="{lx+30+i*14}" y="181" width="{cs}" height="{cs}" rx="2.5" fill="{c}"/>')
    p.append(f'<text x="{lx+30+5*14+4}" y="190" font-family="{MONO}" font-size="10" fill="#64748B">More</text>')
    return svg(800, 204, "Animated GitHub contribution heatmap", "\n".join(p))
# ------------------------------------------------- runner (graph + snake merged)
BOT = """<g transform="scale(0.42)" color="#22D3EE">
<ellipse cx="0" cy="-4" rx="9" ry="12" fill="#FBBF24" opacity="0.9"><animate attributeName="ry" values="12;19;12" dur="0.25s" repeatCount="indefinite"/></ellipse>
<rect x="-14" y="-24" width="28" height="8" rx="4" fill="#475569"/>
<rect x="-18" y="-60" width="36" height="38" rx="10" fill="currentColor"/>
<circle cx="0" cy="-42" r="5" fill="#0B1220"/><circle cx="0" cy="-42" r="2.5" fill="#67E8F9"><animate attributeName="opacity" values="1;0.3;1" dur="1.2s" repeatCount="indefinite"/></circle>
<rect x="-24" y="-100" width="48" height="38" rx="14" fill="currentColor"/><rect x="-18" y="-94" width="36" height="26" rx="10" fill="#0B1220"/>
<ellipse cx="-4" cy="-82" rx="3.5" ry="4" fill="#67E8F9"><animate attributeName="ry" values="4;4;0.6;4" keyTimes="0;0.9;0.95;1" dur="3s" repeatCount="indefinite"/></ellipse>
<ellipse cx="10" cy="-82" rx="3.5" ry="4" fill="#67E8F9"><animate attributeName="ry" values="4;4;0.6;4" keyTimes="0;0.9;0.95;1" dur="3s" repeatCount="indefinite"/></ellipse>
<path d="M-1 -74 Q5 -70 11 -74" stroke="#67E8F9" stroke-width="1.8" fill="none" stroke-linecap="round"/>
<line x1="0" y1="-100" x2="0" y2="-110" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>
<circle cx="0" cy="-113" r="4" fill="#FBBF24"><animate attributeName="opacity" values="1;0.2;1" dur="0.9s" repeatCount="indefinite"/></circle></g>"""


def runner_svg(days, cur):
    N = 90
    dates = [TODAY - dt.timedelta(days=N - 1 - i) for i in range(N)]
    vals = [days.get(d, 0) for d in dates]
    x0, x1, yb, yt = 48, 770, 206, 80
    W = x1 - x0
    ymax = max(max(vals), 4)
    X = [x0 + i * W / (N - 1) for i in range(N)]
    Y = [yb - v / ymax * (yb - yt) for v in vals]
    T, A, B = 14.0, 0.8, 9.8

    d = f"M{X[0]:.1f} {Y[0]:.1f}"
    seglen = []
    for i in range(N - 1):
        p0 = (X[max(i - 1, 0)], Y[max(i - 1, 0)]); p1 = (X[i], Y[i]); p2 = (X[i + 1], Y[i + 1]); p3 = (X[min(i + 2, N - 1)], Y[min(i + 2, N - 1)])
        c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
        c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
        lo, hi = min(p1[1], p2[1]), max(p1[1], p2[1])
        c1[1] = min(max(c1[1], lo), hi); c2[1] = min(max(c2[1], lo), hi)
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
        L, prev = 0.0, p1
        for k in range(1, 13):
            t = k / 12
            bx = (1-t)**3*p1[0] + 3*(1-t)**2*t*c1[0] + 3*(1-t)*t*t*c2[0] + t**3*p2[0]
            by = (1-t)**3*p1[1] + 3*(1-t)**2*t*c1[1] + 3*(1-t)*t*t*c2[1] + t**3*p2[1]
            L += ((bx - prev[0]) ** 2 + (by - prev[1]) ** 2) ** 0.5
            prev = (bx, by)
        seglen.append(L)
    tot = sum(seglen) or 1
    frac, acc = [0.0], 0.0
    for L in seglen:
        acc += L; frac.append(acc / tot)
    ktimes = [0.0] + [round((A + (X[i] - x0) / W * (B - A)) / T, 4) for i in range(N)] + [1.0]
    kpts = [0.0] + [round(f, 4) for f in frac] + [1.0]
    node_t = lambda i: (A + (X[i] - x0) / W * (B - A)) / T

    # peaks the bot "collects"
    order = sorted([i for i in range(N) if vals[i] > 0], key=lambda i: -vals[i])
    peaks = []
    for i in order:
        if all(abs(i - j) >= 8 for j in peaks):
            peaks.append(i)
        if len(peaks) == 4:
            break

    q = [card(2, 2, 796, 258),
         '<defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#22D3EE" stop-opacity="0.38"/>'
         '<stop offset="1" stop-color="#22D3EE" stop-opacity="0"/></linearGradient>'
         f'<clipPath id="reveal"><rect x="0" y="0" width="{x1+10}" height="260"><animate attributeName="width" values="{x0};{x0};{x1+10};{x1+10}" '
         f'keyTimes="0;{round(A/T,4)};{round(B/T,4)};1" dur="{T}s" repeatCount="indefinite"/></rect></clipPath></defs>']
    inner = []
    inner.append(f'<text x="26" y="32" font-family="{MONO}" font-size="12" font-weight="700" letter-spacing="2" fill="#22D3EE">CONTRIBUTION RUNNER</text>')
    inner.append(f'<text x="774" y="32" text-anchor="end" font-family="{MONO}" font-size="12" fill="#94A3B8">last {N} days · {sum(vals):,} contributions</text>')
    inner.append(f'<text x="774" y="50" text-anchor="end" font-family="{MONO}" font-size="10.5" fill="#64748B">best day {max(vals)} · active {sum(1 for v in vals if v > 0)}/{N} days</text>')
    for yy in (yb, (yb + yt) / 2, yt):
        inner.append(f'<line x1="{x0}" y1="{yy}" x2="{x1}" y2="{yy}" stroke="#1E293B" stroke-width="1" stroke-dasharray="{"0" if yy == yb else "3 5"}"/>')
    inner.append(f'<text x="{x0-8}" y="{yb+4}" text-anchor="end" font-family="{MONO}" font-size="10" fill="#475569">0</text>'
                 f'<text x="{x0-8}" y="{yt+4}" text-anchor="end" font-family="{MONO}" font-size="10" fill="#475569">{ymax}</text>')
    last_lbl = -99
    for i, dd in enumerate(dates):
        if dd.day == 1 and i - last_lbl >= 6:
            inner.append(f'<text x="{X[i]:.1f}" y="226" text-anchor="middle" font-family="{MONO}" font-size="10" fill="#64748B">{dd.strftime("%b")}</text>')
            last_lbl = i
    inner.append(f'<text x="{x1}" y="226" text-anchor="end" font-family="{MONO}" font-size="10" font-weight="700" fill="#FBBF24">today</text>')

    clipped = []
    n_cur, s_cur, e_cur = cur
    if n_cur > 0:
        i_s = max(0, (s_cur - dates[0]).days)
        i_e = min(N - 1, (e_cur - dates[0]).days)
        bx0, bx1 = X[i_s], X[i_e]
        clipped.append(f'<rect x="{bx0:.1f}" y="{yt-18}" width="{bx1-bx0:.1f}" height="{yb-yt+18}" fill="#FB923C" fill-opacity="0.09"/>')
        if bx1 - bx0 > 80:
            clipped.append(f'<text x="{(bx0+bx1)/2:.1f}" y="{yt-6}" text-anchor="middle" font-family="{MONO}" font-size="10.5" font-weight="700" fill="#FB923C">{n_cur}-day streak</text>')
    clipped.append(f'<path d="{d} L{x1} {yb} L{x0} {yb} Z" fill="url(#ag)"/>')
    clipped.append(f'<path d="{d}" fill="none" stroke="#22D3EE" stroke-opacity="0.25" stroke-width="8" stroke-linejoin="round"/>')
    clipped.append(f'<path d="{d}" fill="none" stroke="#22D3EE" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>')
    inner.append(f'<g clip-path="url(#reveal)">{"".join(clipped)}</g>')

    for i in peaks:
        t = round(node_t(i), 4)
        k = f"0;{t};{round(t+0.012,4)};{round(t+0.03,4)};1"
        inner.append(
            f'<circle cx="{X[i]:.1f}" cy="{Y[i]:.1f}" r="4.5" fill="#FBBF24" stroke="{BG}" stroke-width="2"><animate attributeName="r" values="0;0;8;4.5;4.5" keyTimes="{k}" dur="{T}s" repeatCount="indefinite"/></circle>'
            f'<circle cx="{X[i]:.1f}" cy="{Y[i]:.1f}" r="4.5" fill="none" stroke="#FBBF24" stroke-width="1.8" opacity="0"><animate attributeName="r" values="4.5;4.5;20;20" keyTimes="0;{t};{round(t+0.05,4)};1" dur="{T}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.9;0;0" keyTimes="0;{t};{round(t+0.05,4)};1" dur="{T}s" repeatCount="indefinite"/></circle>'
            f'<text x="{X[i]:.1f}" y="{Y[i]-12:.1f}" text-anchor="middle" font-family="{MONO}" font-size="11" font-weight="800" fill="#FBBF24" opacity="1">'
            f'<animate attributeName="opacity" values="0;0;1;1" keyTimes="0;{t};{round(t+0.03,4)};1" dur="{T}s" repeatCount="indefinite"/>{vals[i]}</text>')
    # today marker
    te = round(B / T, 4)
    inner.append(f'<circle cx="{X[-1]:.1f}" cy="{Y[-1]:.1f}" r="4" fill="#FFFFFF" stroke="#22D3EE" stroke-width="2" opacity="1"><animate attributeName="opacity" values="0;0;1;1" keyTimes="0;{te};{round(te+0.02,4)};1" dur="{T}s" repeatCount="indefinite"/></circle>')
    # the bot
    inner.append(f'<g><animateMotion dur="{T}s" repeatCount="indefinite" calcMode="linear" keyPoints="{";".join(map(str,kpts))}" '
                 f'keyTimes="{";".join(map(str,ktimes))}" path="{d}"/><g transform="translate(0,-9)">{BOT}</g></g>')
    inner.append(f'<text x="26" y="250" font-family="{MONO}" font-size="9.5" fill="#475569">updated {UPDATED}</text>')
    q.append(f'<g><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.02;0.93;1" dur="{T}s" repeatCount="indefinite"/>{"".join(inner)}</g>')
    return svg(800, 262, "Contribution graph with a bot running along the last 90 days", "\n".join(q))


# ------------------------------------------------------------ contribution city
def _hex(c):
    c = c.lstrip('#'); return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))

def _to(c):
    return '#%02X%02X%02X' % tuple(max(0, min(255, round(v))) for v in c)

def mixc(a, b, t):
    return _to(tuple(x + (y - x) * t for x, y in zip(_hex(a), _hex(b))))

def shade(c, f):
    return _to(tuple(v * f for v in _hex(c)))

def time_color(t):
    return mixc('#7C3AED', '#22D3EE', t / .5) if t < .5 else mixc('#22D3EE', '#34D399', (t - .5) / .5)

def human(n):
    return f"{n/1000:.1f}K".replace(".0K", "K") if n >= 1000 else str(n)

CITY_CSS = """
  text { font-family: JetBrains Mono, Consolas, Menlo, 'Courier New', monospace; }
  .bar   { animation: grow .9s cubic-bezier(.2,.9,.3,1.15) both; }
  @keyframes grow { from { transform: scaleY(0) } to { transform: scaleY(1) } }
  .fade  { animation: fade .9s ease-out both; }
  @keyframes fade { from { opacity: 0 } to { opacity: 1 } }
  .rise  { animation: rise .8s ease-out both; }
  @keyframes rise { from { opacity: 0; transform: translateY(8px) } to { opacity: 1; transform: none } }
  .radar { animation: radar 1.3s cubic-bezier(.2,.9,.3,1.1) .6s both; }
  @keyframes radar { from { transform: scale(0) } to { transform: scale(1) } }
  .arc   { animation: arc 1.3s ease-out .5s both; }
  @keyframes arc { from { stroke-dasharray: 0 var(--c) } to { stroke-dasharray: var(--d) var(--c) } }
  .sring { animation: sring 1.6s ease-out .7s both; }
  @keyframes sring { from { stroke-dasharray: 0 var(--c) } to { stroke-dasharray: var(--d) var(--c) } }
  .flame { transform-box: fill-box; transform-origin: center bottom; animation: flame 1.4s ease-in-out infinite; }
  @keyframes flame { 50% { transform: scale(1.15) } }
  .pulse { transform-box: fill-box; transform-origin: center; animation: pulse 2.2s ease-out infinite; }
  @keyframes pulse { 0% { transform: scale(.6); opacity: .9 } 100% { transform: scale(2.6); opacity: 0 } }
  .twinkle { animation: tw 2.6s ease-in-out infinite; }
  @keyframes tw { 50% { opacity: .25 } }
  .sweep { opacity: 0; animation: sweep 8s ease-in-out 2.6s infinite; }
  @keyframes sweep { 0% { opacity: 0; transform: translate(0,0) } 8% { opacity: 1 } 70% { opacity: 1 } 80% { opacity: 0; transform: translate(var(--dx),var(--dy)) } 100% { opacity: 0; transform: translate(var(--dx),var(--dy)) } }
  .dotp  { animation: dotp 1.8s ease-in-out infinite; }
  @keyframes dotp { 50% { opacity: .35 } }
"""


def city_svg(days, cur, best, extra):
    import math
    W, H = 860, 640
    T0 = TODAY
    act = [d for d, c in days.items() if c > 0]
    first_act = min(act) if act else T0
    WEEKS = max(20, min(52, (T0 - first_act).days // 7 + 5))          # window grows with your history
    start = T0 - dt.timedelta(days=WEEKS * 7 - 1)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    ncol = (T0 - start).days // 7 + 1
    tw = min(22.0, 540.0 / (ncol + 7)); th = tw / 2
    ox = 64 + 7 * tw; oy = 450 - (ncol + 7) * th
    HMAX = max(60, min(124, tw * 5.8))
    P = lambda u, v, z=0: (ox + (u - v) * tw, oy + (u + v) * th - z)
    window = [(start + dt.timedelta(days=i), days.get(start + dt.timedelta(days=i), 0)) for i in range(ncol * 7) if start + dt.timedelta(days=i) <= T0]
    maxc = max([c for _, c in window] + [1])
    n_cur, s_cur, e_cur = cur
    streak = set()
    if n_cur:
        d_ = s_cur
        while d_ <= e_cur:
            streak.add(d_); d_ += dt.timedelta(days=1)

    tiles = sorted(((ci + r, ci, r, d, c) for ci in range(ncol) for r in range(7)
                    for d, c in [(start + dt.timedelta(days=ci * 7 + r), 0)] if d <= T0
                    for c in [days.get(d, 0)]), key=lambda t: (t[0], t[1]))
    g = 0.07
    poly = lambda pts, fill, ex="": f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="{fill}"{ex}/>'
    out, tops = [], {}
    for _, ci, r, d, cnt in tiles:
        u0, u1, v0, v1 = ci + g, ci + 1 - g, r + g, r + 1 - g
        if cnt <= 0:
            out.append(poly([P(u0, v0, 1), P(u1, v0, 1), P(u1, v1, 1), P(u0, v1, 1)], '#0F1B30', ' stroke="#1A2C4E" stroke-width=".6'))
            continue
        lvl = (cnt / maxc) ** .5
        h = 7 + lvl * HMAX
        top = mixc('#0E1A2E', time_color(ci / max(ncol - 1, 1)), .5 + .5 * lvl)
        A_, B_, C_, D_ = P(u0, v0, h), P(u1, v0, h), P(u1, v1, h), P(u0, v1, h)
        gx, gy = P(ci + .5, r + .5, 0)
        rim = ' stroke="#FB923C" stroke-width="1.2"' if d in streak else ' stroke="#FFFFFF" stroke-opacity=".28" stroke-width=".7'
        L = [D_, C_, (C_[0], C_[1] + h), (D_[0], D_[1] + h)]; Rr = [B_, C_, (C_[0], C_[1] + h), (B_[0], B_[1] + h)]
        out.append(f'<g class="bar" style="transform-origin:{gx:.1f}px {gy:.1f}px;animation-delay:{.25 + ci * .035 + r * .012:.2f}s">'
                   f'{poly(L, shade(top, .76))}{poly(L, "url(#fd)")}{poly(Rr, shade(top, .5))}{poly(Rr, "url(#fd)")}{poly([A_, B_, C_, D_], top, rim)}</g>')
        tops[(ci, r)] = (cnt, P(ci + .5, r + .5, h), d)

    S = []
    # ---------------- header
    S.append(f'<text x="28" y="36" font-size="13" font-weight="800" letter-spacing="3" fill="#22D3EE">CONTRIBUTION CITY</text>'
             f'<text x="28" y="54" font-size="11" fill="#475569">$ gh contributions --3d --last {ncol}w</text>'
             f'<text x="{W-28}" y="36" text-anchor="end" font-size="11" fill="#64748B">{start.isoformat()} / {T0.isoformat()}</text>')
    # ---------------- mini stats (top-left, over the empty back corner)
    active = sum(1 for _, c in window if c > 0); tot_w = sum(c for _, c in window)
    mini = [("ACTIVE DAYS", f"{active}", "#22D3EE"), ("BEST DAY", f"{maxc}", "#FBBF24"), ("AVG / ACTIVE DAY", f"{tot_w/active:.1f}" if active else "0", "#34D399")]
    xx = 28
    for i, (lab, val, col) in enumerate(mini):
        S.append(f'<g class="rise" style="animation-delay:{.4 + i * .15}s"><text x="{xx}" y="84" font-size="9.5" letter-spacing="1.5" fill="#64748B">{lab}</text>'
                 f'<text x="{xx + len(lab) * 7.4 + 8:.0f}" y="85" font-size="17" font-weight="800" fill="{col}">{val}</text></g>')
        xx += len(lab) * 7.4 + 8 + len(val) * 10.5 + 26
    # ---------------- floor glow + month labels
    fp = [P(0, 0), P(ncol, 0), P(ncol, 7), P(0, 7)]
    S.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in fp)}" fill="#22D3EE" opacity=".16" filter="url(#blur)"/>')
    last_ci = -9
    for ci in range(ncol):
        for r in range(7):
            d = start + dt.timedelta(days=ci * 7 + r)
            if d.day == 1 and d <= T0 and ci - last_ci >= 3:
                x, y = P(ci, 7.7)
                S.append(f'<text x="{x-4:.1f}" y="{y+12:.1f}" text-anchor="end" font-size="10" fill="#64748B">{d.strftime("%b")}</text>'); last_ci = ci
    S.append('<g id="city">' + "".join(out) + '</g>')
    # ---------------- light sweep across the city (slice perpendicular to the strip)
    k0 = 0
    sl = [P(k0, -0.2, HMAX + 14), P(k0 + 2.2, -0.2, HMAX + 14), P(k0 + 2.2, 7.2, -4), P(k0, 7.2, -4)]
    S.append(f'<polygon class="sweep" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in sl)}" fill="url(#sw)" style="--dx:{(ncol - 1) * tw:.1f}px;--dy:{(ncol - 1) * th:.1f}px"/>')
    # ---------------- best days (static beacons) + today marker
    order = sorted(tops.items(), key=lambda kv: -kv[1][0]); peaks = []
    for (ci, r), (cnt, pt, d) in order:
        if all(abs(ci - c2) >= 4 for c2, _, _ in peaks):
            peaks.append((ci, cnt, pt))
        if len(peaks) == 3:
            break
    for i, (ci, cnt, (px, py)) in enumerate(peaks):
        S.append(f'<g class="fade" style="animation-delay:{1.6 + i * .2}s"><circle class="pulse" cx="{px:.1f}" cy="{py:.1f}" r="5" fill="none" stroke="#FBBF24" stroke-width="1.6"/>'
                 f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#FBBF24" stroke="#060B16" stroke-width="1.6"/>'
                 f'<text x="{px:.1f}" y="{py-12:.1f}" text-anchor="middle" font-size="11.5" font-weight="800" fill="#FBBF24" stroke="#060B16" stroke-width="3" paint-order="stroke">{cnt}</text></g>')
    ti = (T0 - start).days; tci, tr = ti // 7, ti % 7
    tp = tops.get((tci, tr))
    tx, ty = (tp[1] if tp else P(tci + .5, tr + .5, 1))
    S.append(f'<g class="fade" style="animation-delay:2.2s"><ellipse class="pulse" cx="{tx:.1f}" cy="{ty:.1f}" rx="9" ry="4.5" fill="none" stroke="#22D3EE" stroke-width="1.5"/>'
             f'<line x1="{tx:.1f}" y1="{ty+4:.1f}" x2="{tx+20:.1f}" y2="{ty+24:.1f}" stroke="#22D3EE" stroke-opacity=".6"/>'
             f'<text x="{tx+24:.1f}" y="{ty+31:.1f}" font-size="10.5" font-weight="700" fill="#22D3EE" stroke="#060B16" stroke-width="3" paint-order="stroke">today</text></g>')
    # ---------------- level legend
    lx = 340
    S.append(f'<text x="{lx}" y="520" text-anchor="end" font-size="10" fill="#64748B">less</text>')
    for i in range(5):
        col = '#0F1B30' if i == 0 else mixc('#0E1A2E', time_color(.62), .5 + .5 * (i / 4))
        S.append(f'<rect x="{lx+8+i*15}" y="511" width="11" height="11" rx="2.5" fill="{col}" stroke="#1A2C4E" stroke-width=".6"/>')
    S.append(f'<text x="{lx+8+5*15+4}" y="520" font-size="10" fill="#64748B">more</text>')
    S.append(f'<rect x="{lx+138}" y="511" width="11" height="11" rx="2.5" fill="none" stroke="#FB923C" stroke-width="1.3"/><text x="{lx+155}" y="520" font-size="10" fill="#64748B">streak</text>')

    # ---------------- radar (top-right)
    cx, cy, R = 722, 176, 74
    axes = [("Commit", extra.get("commits")), ("Issue", extra.get("issues")), ("PullReq", extra.get("prs")), ("Review", extra.get("reviews")), ("Repo", extra.get("repos"))]
    ang = [-90 + i * 72 for i in range(5)]
    pt = lambda i, rr: (cx + rr * math.cos(math.radians(ang[i])), cy + rr * math.sin(math.radians(ang[i])))
    rad = [f'<text x="{cx}" y="58" text-anchor="middle" font-size="9.5" letter-spacing="2" fill="#64748B">ACTIVITY MIX</text>']
    for j in range(1, 6):
        rad.append(f'<polygon points="{" ".join(f"{pt(i, R*j/5)[0]:.1f},{pt(i, R*j/5)[1]:.1f}" for i in range(5))}" fill="{"#0B1626" if j == 5 else "none"}" fill-opacity=".6" stroke="#243350" stroke-dasharray="3 4"/>')
    for i in range(5):
        x, y = pt(i, R); rad.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#243350"/>')
    for j, lab in enumerate(["1", "10", "100", "1K", "10K"], 1):
        rad.append(f'<text x="{cx+3}" y="{cy-R*j/5+3:.1f}" font-size="8" fill="#475569">{lab}</text>')
    have = all(v is not None for _, v in axes)
    for i, (name, v) in enumerate(axes):
        lx2, ly2 = pt(i, R + 20); anchor = "middle" if i == 0 else ("start" if i in (1, 2) else "end")
        rad.append(f'<text x="{lx2:.1f}" y="{ly2+(-4 if i == 0 else 4):.1f}" text-anchor="{anchor}" font-size="11.5" fill="#E2E8F0">{name}</text>'
                   f'<text x="{lx2:.1f}" y="{ly2+(10 if i == 0 else 18):.1f}" text-anchor="{anchor}" font-size="11" font-weight="800" fill="#22D3EE">{human(v) if v is not None else "—"}</text>')
    if have:
        vp = [pt(i, R * (math.log10(max(v, 1)) + 1) / 5 if v > 0 else 0) for i, (_, v) in enumerate(axes)]
        pts_ = " ".join(f"{x:.1f},{y:.1f}" for x, y in vp)
        rad.append(f'<g class="radar" style="transform-origin:{cx}px {cy}px"><polygon points="{pts_}" fill="#22D3EE" opacity=".35" filter="url(#blur2)"/>'
                   f'<polygon points="{pts_}" fill="url(#rg)" stroke="#22D3EE" stroke-width="2.2" stroke-linejoin="round"/>'
                   + "".join(f'<circle class="dotp" style="animation-delay:{i*.3}s" cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="#FBBF24" stroke="#060B16" stroke-width="1.2"/>' for i, (x, y) in enumerate(vp)) + '</g>')
    else:
        rad.append(f'<text x="{cx}" y="{cy+R+46}" text-anchor="middle" font-size="9.5" fill="#475569">fills in after the first auto-update</text>')
    S.append("".join(rad))

    # ---------------- language donut (bottom-left)
    dx, dy, dr = 92, 552, 36
    langs = extra.get("langs") or []
    S.append(f'<text x="28" y="496" font-size="9.5" letter-spacing="2" fill="#64748B">LANGUAGES{" · by repos" if extra.get("langs_by_repo") else ""}</text>')
    S.append(f'<circle cx="{dx}" cy="{dy}" r="{dr}" fill="none" stroke="#111A2E" stroke-width="17"/>')
    if langs:
        tot = sum(b for _, b in langs) or 1
        top5 = langs[:5]; other = tot - sum(b for _, b in top5)
        items = [(n, b) for n, b in top5] + ([("other", other)] if other > 0 else [])
        acc = 0.0; Cc = 2 * math.pi * dr
        for idx, (n, b) in enumerate(items):
            f = b / tot; col = LANGC.get(n, "#475569" if n == "other" else PAL[idx % len(PAL)])
            dd = max(f * Cc - 1.5, 0.1)
            S.append(f'<circle class="arc" cx="{dx}" cy="{dy}" r="{dr}" fill="none" stroke="{col}" stroke-width="17" stroke-dasharray="{dd:.2f} {Cc:.2f}" '
                     f'stroke-dashoffset="{-acc*Cc:.2f}" transform="rotate(-90 {dx} {dy})" style="--d:{dd:.2f}px;--c:{Cc:.2f}px"/>')
            acc += f
        for i, (n, b) in enumerate(items):
            col = LANGC.get(n, "#475569" if n == "other" else PAL[i % len(PAL)]); y = 512 + i * 17
            S.append(f'<rect x="150" y="{y-9}" width="10" height="10" rx="2.5" fill="{col}"/><text x="167" y="{y}" font-size="11.5" fill="#E2E8F0">{esc(n)}</text>'
                     f'<text x="290" y="{y}" text-anchor="end" font-size="10.5" fill="#64748B">{b*100/tot:.0f}%</text>')
    else:
        S.append('<text x="150" y="540" font-size="10.5" fill="#475569">languages load after</text><text x="150" y="556" font-size="10.5" fill="#475569">the first auto-update</text>')

    # ---------------- bottom stats
    total = extra.get("total", 0); sx = 330
    S.append(f'<text x="{sx}" y="598" font-size="30" font-weight="800" fill="#FBBF24">{total:,}<tspan font-size="14" font-weight="500" fill="#CBD5E1" dx="8">contributions</tspan></text>')
    if extra.get("stars") is not None:
        ix = sx + len(f"{total:,}") * 18 + 140
        S.append(f'<path d="M{ix} 580 l3.2 6.6 7.2 1 -5.3 5 1.3 7.2 -6.4 -3.5 -6.4 3.5 1.3 -7.2 -5.3 -5 7.2 -1z" fill="none" stroke="#E2E8F0" stroke-width="1.8" stroke-linejoin="round"/>'
                 f'<text x="{ix+18}" y="598" font-size="19" font-weight="800" fill="#F1F5F9">{human(extra["stars"])}</text>'
                 f'<g transform="translate({ix+70},582)" fill="none" stroke="#E2E8F0" stroke-width="1.8" stroke-linecap="round"><circle cx="0" cy="0" r="3"/><circle cx="12" cy="0" r="3"/><circle cx="6" cy="16" r="3"/><path d="M0 3 V6 Q0 9 6 10 Q12 9 12 6 V3 M6 10 V13"/></g>'
                 f'<text x="{ix+92}" y="598" font-size="19" font-weight="800" fill="#F1F5F9">{human(extra.get("forks") or 0)}</text>')

    # ---------------- streak badge (bottom-right)
    rx, ry, rr = 786, 534, 34
    frac = min(1.0, n_cur / best[0]) if best[0] else 0
    live = n_cur > 0; Cr = 2 * math.pi * rr
    S.append(f'<circle cx="{rx}" cy="{ry}" r="{rr}" fill="none" stroke="#1E293B" stroke-width="7"/>'
             + (f'<circle class="sring" cx="{rx}" cy="{ry}" r="{rr}" fill="none" stroke="#FB923C" stroke-width="7" stroke-linecap="round" stroke-dasharray="{frac*Cr:.2f} {Cr:.2f}" transform="rotate(-90 {rx} {ry})" style="--d:{frac*Cr:.2f}px;--c:{Cr:.2f}px"/>' if frac > 0 else '')
             + f'<circle cx="{rx}" cy="{ry-rr}" r="11" fill="#060B16"/><g transform="translate({rx},{ry-rr})"><g class="flame"><path d="M0 -10 C6 -4 8 2 4 7 C2 10 -2 10 -4 7 C-8 2 -2 -2 0 -10Z" fill="{"#FB923C" if live else "#475569"}"/>'
             f'<path d="M0 -3 C3 1 4 4 2 6 C1 7 -1 7 -2 6 C-4 4 -2 1 0 -3Z" fill="{"#FBBF24" if live else "#64748B"}"/></g></g>'
             f'<text x="{rx}" y="{ry+9}" text-anchor="middle" font-size="26" font-weight="800" fill="#F1F5F9">{n_cur}</text>'
             f'<text x="{rx-48}" y="{ry-14}" text-anchor="end" font-size="10.5" letter-spacing="2" fill="#FB923C">CURRENT STREAK</text>'
             f'<text x="{rx-48}" y="{ry+2}" text-anchor="end" font-size="10.5" fill="#64748B">{esc(rng(s_cur, e_cur))}</text>'
             f'<text x="{rx-48}" y="{ry+26}" text-anchor="end" font-size="10.5" letter-spacing="2" fill="#22D3EE">LONGEST {best[0]}d</text>'
             f'<text x="{rx-48}" y="{ry+42}" text-anchor="end" font-size="10.5" fill="#64748B">{esc(rng(best[1], best[2]))}</text>')
    S.append(f'<text x="{W-28}" y="{H-8}" text-anchor="end" font-size="9.5" fill="#334155">updated {UPDATED}</text>')

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="3D contribution city: {total} contributions, {n_cur} day current streak">
<title>3D contribution city</title>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#060B16"/><stop offset="1" stop-color="#0B1626"/></linearGradient>
<linearGradient id="fd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".4"/></linearGradient>
<linearGradient id="sw" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#A5F3FC" stop-opacity="0"/><stop offset=".5" stop-color="#A5F3FC" stop-opacity=".16"/><stop offset="1" stop-color="#A5F3FC" stop-opacity="0"/></linearGradient>
<radialGradient id="rg"><stop offset="0" stop-color="#22D3EE" stop-opacity=".12"/><stop offset="1" stop-color="#22D3EE" stop-opacity=".42"/></radialGradient>
<filter id="blur" x="-30%" y="-60%" width="160%" height="220%"><feGaussianBlur stdDeviation="16"/></filter>
<filter id="blur2" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="5"/></filter>
<pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1" fill="#22D3EE" opacity=".07"/></pattern>
<style>{CITY_CSS}</style></defs>
<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="14" fill="url(#bg)"/><rect x="1" y="1" width="{W-2}" height="{H-2}" rx="14" fill="url(#dots)"/>
<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="14" fill="none" stroke="#22D3EE" stroke-opacity=".3" stroke-width="1.5"/>
{chr(10).join(S)}
</svg>
"""


def scrape_activity():
    """Last 12 calendar months of commits / PRs / issues / reviews / new repos, read from the public profile."""
    import calendar
    H_ = {"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest", "Accept": "text/html"}
    tot = dict(commits=0, prs=0, issues=0, reviews=0, repos=0)
    n = lambda s_: int(s_.replace(",", ""))
    y, m = TODAY.year, TODAY.month
    for _ in range(12):
        last = calendar.monthrange(y, m)[1]
        u = (f"https://github.com/{USER}?action=show&controller=profiles&from={y}-{m:02d}-01&tab=contributions"
             f"&to={y}-{m:02d}-{last}&user_id={USER}")
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", http(u, headers=H_))))
        tot["commits"] += sum(n(x) for x in re.findall(r"Created ([\d,]+) commits? in", t))
        tot["prs"] += sum(n(x) for x in re.findall(r"Opened ([\d,]+) (?:other )?pull requests?", t))
        tot["issues"] += sum(n(x) for x in re.findall(r"Opened ([\d,]+) (?:other )?issues?", t))
        tot["reviews"] += sum(n(x) for x in re.findall(r"Reviewed ([\d,]+) pull requests?", t))
        tot["repos"] += sum(n(x) for x in re.findall(r"Created ([\d,]+) (?:other )?repositor(?:y|ies)", t)) + len(re.findall(r"Created their first repository", t))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return tot


def scrape_repos():
    """Stars, forks and primary-language counts from the public repositories tab (fallback when the API is unavailable)."""
    stars = forks = 0; langs = {}
    for page in range(1, 6):
        h_ = http(f"https://github.com/{USER}?tab=repositories&type=source&page={page}", headers={"User-Agent": "Mozilla/5.0"})
        blocks = h_.split('itemprop="owns"')[1:]
        if not blocks:
            break
        for b in blocks:
            lang = re.search(r'itemprop="programmingLanguage">([^<]+)', b)
            st = re.search(r'/stargazers">.*?</svg>\s*([\d,]+)\s*</a>', b, re.S)
            fk = re.search(r'/forks">.*?</svg>\s*([\d,]+)\s*</a>', b, re.S)
            if lang: langs[lang.group(1).strip()] = langs.get(lang.group(1).strip(), 0) + 1
            if st: stars += int(st.group(1).replace(",", ""))
            if fk: forks += int(fk.group(1).replace(",", ""))
        if len(blocks) < 30:
            break
    return stars, forks, sorted(langs.items(), key=lambda kv: -kv[1])


# --------------------------------------------------------------------- main
def main():
    created = dt.date(TODAY.year - 1, 1, 1)
    user = {}
    try:
        user = rest(f"/users/{USER}")
        created = dt.date.fromisoformat(user["created_at"][:10])
    except Exception as e:
        print("user lookup failed:", str(e)[:100])

    # contribution days: every calendar year since the account was created
    days = {}
    for y in range(created.year, TODAY.year + 1):
        a, b = max(dt.date(y, 1, 1), created), min(dt.date(y, 12, 31), TODAY)
        try:
            days.update(get_days(a, b))
        except Exception as e:
            print(f"calendar {y} failed:", str(e)[:100])
    if not days:
        sys.exit("no contribution data could be fetched")

    total = sum(days.values())
    if not user:
        created = min((d for d, c in days.items() if c > 0), default=created)
    cur, best = streaks(days)
    year_total = sum(c for d, c in days.items() if d > TODAY - dt.timedelta(days=365))

    # ---- extra numbers for the radar / donut / footer of the city card
    extra = dict(total=year_total, commits=None, issues=None, prs=None, reviews=None, repos=None, langs=[], stars=None, forks=None)
    if TOKEN:
        try:
            f = (TODAY - dt.timedelta(days=364)).isoformat()
            q = ("query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){contributionsCollection(from:$f,to:$t)"
                 "{totalCommitContributions totalPullRequestContributions totalIssueContributions "
                 "totalPullRequestReviewContributions totalRepositoryContributions}}}")
            c = gql(q, {"l": USER, "f": f"{f}T00:00:00Z", "t": f"{TODAY.isoformat()}T23:59:59Z"})["user"]["contributionsCollection"]
            extra.update(commits=c["totalCommitContributions"], issues=c["totalIssueContributions"], prs=c["totalPullRequestContributions"],
                         reviews=c["totalPullRequestReviewContributions"], repos=c["totalRepositoryContributions"])
        except Exception as e:
            print("summary query failed:", str(e)[:100])

    if extra["commits"] is None and not SAMPLE:
        try:
            extra.update(scrape_activity())
            print("activity numbers read from the public profile")
        except Exception as e:
            print("activity scrape failed:", str(e)[:100])
    try:
        if SAMPLE:
            raise RuntimeError("sample mode")
        repos = [r for r in rest(f"/users/{USER}/repos?per_page=100&type=owner") if not r.get("fork")]
        extra["stars"] = sum(r.get("stargazers_count", 0) for r in repos)
        extra["forks"] = sum(r.get("forks_count", 0) for r in repos)
        agg = {}
        for r in repos:
            try:
                for k_, v in rest(f"/repos/{USER}/{r['name']}/languages").items():
                    agg[k_] = agg.get(k_, 0) + v
            except Exception:
                pass
        extra["langs"] = sorted(agg.items(), key=lambda kv: -kv[1])
    except Exception as e:
        if SAMPLE:
            extra.update(commits=412, issues=6, prs=18, reviews=3, repos=9, stars=12, forks=4,
                         langs=[("JavaScript", 52000), ("HTML", 41000), ("CSS", 30000), ("C", 9000), ("Python", 6000)])
        else:
            print("repo API failed, reading the public repositories tab:", str(e)[:80])
            try:
                st_, fk_, lg_ = scrape_repos()
                extra.update(stars=st_, forks=fk_, langs=lg_, langs_by_repo=True)
            except Exception as e2:
                print("repositories scrape failed:", str(e2)[:100])

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats-city.svg"), "w", encoding="utf-8") as fh:
        fh.write(city_svg(days, cur, best, extra))
    print(f"ok: total={total} last_year={year_total} current={cur[0]} longest={best[0]} langs={len(extra['langs'])} radar={'yes' if extra['commits'] is not None else 'no'}")


if __name__ == "__main__":
    main()
