import datetime
import json
import math
import os
import urllib.request

USERNAME = os.getenv("GH_USERNAME", "suprio-dev")
TOKEN = os.getenv("GITHUB_TOKEN", "")

GRAPHQL_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER], orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        stargazerCount
        primaryLanguage { name }
      }
    }
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
  }
}
"""


def fetch_github_stats(username: str, token: str) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc)
    start = now - datetime.timedelta(days=147)

    payload = json.dumps({
        "query": GRAPHQL_QUERY,
        "variables": {
            "login": username,
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": now.strftime("%Y-%m-%dT23:59:59Z"),
        },
    }).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"{username}-telemetry-bot",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    if "errors" in raw:
        raise RuntimeError(f"GraphQL error: {raw['errors']}")

    user = raw["data"]["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]

    days = []
    for week in cal["weeks"]:
        for d in week["contributionDays"]:
            days.append((d["date"], d["contributionCount"]))
    days.sort(key=lambda x: x[0])

    counts_by_date = dict(days)
    today_str = now.strftime("%Y-%m-%d")
    yesterday_str = (now - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    cursor = None
    if counts_by_date.get(today_str, 0) > 0:
        cursor = now.date()
    elif counts_by_date.get(yesterday_str, 0) > 0:
        cursor = (now - datetime.timedelta(days=1)).date()

    current_streak = 0
    while cursor is not None:
        if counts_by_date.get(cursor.strftime("%Y-%m-%d"), 0) > 0:
            current_streak += 1
            cursor -= datetime.timedelta(days=1)
        else:
            break

    longest_streak = 0
    running = 0
    for _, c in days:
        if c > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    peak_day = max((c for _, c in days), default=0)
    active_days = sum(1 for _, c in days[-98:] if c > 0)
    commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    prs = cc["totalPullRequestContributions"]
    issues = cc["totalIssueContributions"]
    reviews = cc["totalPullRequestReviewContributions"]
    repos = user["repositories"]["totalCount"]
    stars = sum(r.get("stargazerCount", 0) for r in user["repositories"]["nodes"])

    lang_counts = {}
    for repo in user["repositories"]["nodes"]:
        lang = (repo.get("primaryLanguage") or {}).get("name")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    top_langs = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)[:3]
    total_lang_repos = sum(v for _, v in top_langs) or 1
    lang_pcts = [(name, round((cnt / total_lang_repos) * 100)) for name, cnt in top_langs]
    while len(lang_pcts) < 3:
        lang_pcts.append(("Code", 0))

    return {
        "username": username,
        "updated_date": now.strftime("%Y-%m-%d"),
        "range_start": days[0][0] if days else start.strftime("%Y-%m-%d"),
        "range_end": days[-1][0] if days else today_str,
        "total_contributions": cal["totalContributions"],
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "peak_day": peak_day,
        "active_days": active_days,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "reviews": reviews,
        "repos": repos,
        "stars": stars,
        "daily_series": [c for _, c in days[-98:]],
        "top_langs": lang_pcts,
    }


def radar_point(cx: float, cy: float, radius: float, idx: int, total: int, ratio: float) -> tuple[float, float]:
    angle = -math.pi / 2 + (2 * math.pi * idx / total)
    r = radius * max(0.16, min(1.0, ratio))
    return round(cx + r * math.cos(angle), 1), round(cy + r * math.sin(angle), 1)


def build_svg(data: dict) -> str:
    metrics = [
        ("COMMITS", data["commits"], "#22D3EE"),
        ("PRs", data["prs"], "#38BDF8"),
        ("ISSUES", data["issues"], "#C084FC"),
        ("REPOS", data["repos"], "#34D399"),
        ("REVIEWS", data["reviews"], "#FB923C"),
    ]
    max_log = max((math.log1p(v) for _, v, _ in metrics), default=1.0) or 1.0
    cx, cy, radius = 716.0, 186.0, 54.0

    poly_pts = []
    dots_svg = []
    labels_svg = []

    label_coords = [
        (716, 114, "middle", "COMMITS"),
        (786, 166, "start", "PRs"),
        (764, 254, "start", "ISSUES"),
        (668, 254, "end", "REPOS"),
        (646, 166, "end", "REVIEWS"),
    ]

    for i, (_, val, color) in enumerate(metrics):
        norm = math.log1p(val) / max_log
        px, py = radar_point(cx, cy, radius, i, len(metrics), norm)
        poly_pts.append(f"{px},{py}")
        dots_svg.append(
            f'<circle cx="{px}" cy="{py}" r="4.5" fill="{color}" fill-opacity="0.28"/>'
            f'<circle cx="{px}" cy="{py}" r="2.8" fill="{color}"/>'
        )
        lx, ly, anchor, short_name = label_coords[i]
        labels_svg.append(
            f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" font-size="9.5" font-weight="700" fill="{color}">{short_name}</text>'
            f'<text x="{lx}" y="{ly + 11}" text-anchor="{anchor}" font-size="9" fill="#94A3B8">{val}</text>'
        )

    radar_polygon_str = " ".join(poly_pts)

    series = data["daily_series"]
    while len(series) < 98:
        series.append(0)
    max_c = max(series) if max(series) > 0 else 1

    bars_svg = []
    origin_x, origin_y = 228.0, 178.0
    dx_col, dy_col = 23.0, 11.5
    dx_row, dy_row = -23.0, 11.5

    # Ground plate under city
    g_top = f"{origin_x:.1f},{origin_y - 8:.1f}"
    g_right = f"{origin_x + 14 * dx_col + 10:.1f},{origin_y + 14 * dy_col + 4:.1f}"
    g_bot = f"{origin_x + 14 * dx_col + 7 * dx_row:.1f},{origin_y + 14 * dy_col + 7 * dy_row + 18:.1f}"
    g_left = f"{origin_x + 7 * dx_row - 10:.1f},{origin_y + 7 * dy_row + 4:.1f}"
    bars_svg.append(
        f'<polygon points="{g_top} {g_right} {g_bot} {g_left}" fill="#071122" stroke="#1E3A5F" stroke-width="1"/>'
    )

    for r in range(7):
        for c in range(14):
            val = series[r * 14 + c]
            bx = origin_x + c * dx_col + r * dx_row
            by = origin_y + c * dy_col + r * dy_row

            p1 = f"{bx:.1f},{by:.1f}"
            p2 = f"{bx + 17:.1f},{by + 8.5:.1f}"
            p3 = f"{bx:.1f},{by + 17:.1f}"
            p4 = f"{bx - 17:.1f},{by + 8.5:.1f}"
            bars_svg.append(
                f'<polygon points="{p1} {p2} {p3} {p4}" fill="#0B182E" stroke="#172B4D" stroke-width="0.6"/>'
            )

            if val > 0:
                ratio = val / max_c
                h = 10.0 + ratio * 66.0

                if ratio >= 0.72:
                    top_c, left_c, right_c, win_c = "#22D3EE", "#0E7490", "#164E63", "#A5F3FC"
                elif ratio >= 0.38:
                    top_c, left_c, right_c, win_c = "#38BDF8", "#0369A1", "#0C4A6E", "#BAE6FD"
                else:
                    top_c, left_c, right_c, win_c = "#2DD4BF", "#0F766E", "#134E4A", "#99F6E4"

                is_streak_day = (r * 14 + c) >= max(0, 98 - data["current_streak"]) and data["current_streak"] > 0
                stroke_attr = ' stroke="#FB923C" stroke-width="1.3"' if is_streak_day else ""

                t1 = f"{bx:.1f},{by - h:.1f}"
                t2 = f"{bx + 17:.1f},{by + 8.5 - h:.1f}"
                t3 = f"{bx:.1f},{by + 17 - h:.1f}"
                t4 = f"{bx - 17:.1f},{by + 8.5 - h:.1f}"

                # Subtle skyscraper window lights on taller buildings
                windows = ""
                if h >= 26:
                    wy1 = by + 8.5 - h * 0.65
                    wy2 = by + 8.5 - h * 0.35
                    windows += (
                        f'<line x1="{bx - 11:.1f}" y1="{wy1:.1f}" x2="{bx - 4:.1f}" y2="{wy1 + 3.5:.1f}" stroke="{win_c}" stroke-opacity="0.55" stroke-width="1.4"/>'
                        f'<line x1="{bx + 4:.1f}" y1="{wy2 + 3.5:.1f}" x2="{bx + 11:.1f}" y2="{wy2:.1f}" stroke="{win_c}" stroke-opacity="0.4" stroke-width="1.4"/>'
                    )

                # Peak spire beacon on top-performing days
                beacon = ""
                if ratio >= 0.85:
                    beacon = (
                        f'<line x1="{bx:.1f}" y1="{by + 8.5 - h:.1f}" x2="{bx:.1f}" y2="{by - 2 - h:.1f}" stroke="#22D3EE" stroke-width="1.2"/>'
                        f'<circle cx="{bx:.1f}" cy="{by - 3 - h:.1f}" r="2" fill="#FB923C" class="blink"/>'
                    )

                delay = round(min(0.85, (c + r) * 0.032), 2)
                bars_svg.append(
                    f'<g class="bar" style="transform-origin:{bx:.1f}px {by + 8.5:.1f}px;animation-delay:{delay}s">'
                    f'<polygon points="{p4} {p3} {t3} {t4}" fill="{left_c}"/>'
                    f'<polygon points="{p3} {p2} {t2} {t3}" fill="{right_c}"/>'
                    f'<polygon points="{t1} {t2} {t3} {t4}" fill="{top_c}"{stroke_attr}/>'
                    f"{windows}{beacon}"
                    f"</g>"
                )

    streak_ratio = min(1.0, data["current_streak"] / max(1, data["longest_streak"]))
    streak_dash = round(238.8 * streak_ratio, 1)

    l1_name, l1_pct = data["top_langs"][0]
    l2_name, l2_pct = data["top_langs"][1]
    l3_name, l3_pct = data["top_langs"][2]

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="900" height="550" viewBox="0 0 900 550" role="img" aria-label="{data['username']} 3D Contribution City: {data['total_contributions']} contributions, {data['current_streak']} day streak">
  <title>{data['username']} — Contribution City & Developer Telemetry</title>
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#040812"/>
      <stop offset="50%" stop-color="#081224"/>
      <stop offset="100%" stop-color="#050C18"/>
    </linearGradient>
    <linearGradient id="panelGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0D1C34" stop-opacity="0.92"/>
      <stop offset="100%" stop-color="#071020" stop-opacity="0.96"/>
    </linearGradient>
    <linearGradient id="radarGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#22D3EE" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#C084FC" stop-opacity="0.20"/>
    </linearGradient>
    <linearGradient id="amberGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FBBF24"/>
      <stop offset="100%" stop-color="#FB923C"/>
    </linearGradient>
    <pattern id="gridDots" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="#22D3EE" opacity="0.08"/>
    </pattern>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      text {{ font-family: 'JetBrains Mono', Consolas, Menlo, 'Courier New', monospace; }}
      .bar {{ transform-box: fill-box; animation: rise 0.85s cubic-bezier(0.2, 0.9, 0.3, 1.1) both; }}
      @keyframes rise {{ from {{ transform: scaleY(0.05); opacity: 0.2; }} to {{ transform: scaleY(1); opacity: 1; }} }}
      .radar-shape {{ transform-origin: {cx}px {cy}px; animation: expand 1s cubic-bezier(0.2, 0.9, 0.3, 1.1) 0.25s both; }}
      @keyframes expand {{ from {{ transform: scale(0.15); opacity: 0; }} to {{ transform: scale(1); opacity: 1; }} }}
      .streak-arc {{ stroke-dasharray: {streak_dash} 238.8; }}
      .blink {{ animation: pulse 2s ease-in-out infinite; }}
      @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}
    </style>
  </defs>

  <!-- Outer Frame -->
  <rect x="1" y="1" width="898" height="548" rx="16" fill="url(#bgGrad)"/>
  <rect x="1" y="1" width="898" height="548" rx="16" fill="url(#gridDots)"/>
  <rect x="1" y="1" width="898" height="548" rx="16" fill="none" stroke="#22D3EE" stroke-opacity="0.3" stroke-width="1.5"/>

  <!-- Header Bar -->
  <circle cx="30" cy="31" r="4.5" fill="#22D3EE" class="blink"/>
  <text x="44" y="36" font-size="13.5" font-weight="800" letter-spacing="2.5" fill="#F8FAFC">{data['username'].upper()} // CONTRIBUTION CITY</text>
  <text x="30" y="54" font-size="10.5" fill="#64748B">$ gh api graphql --user {data['username']} --sync daily</text>

  <rect x="650" y="20" width="224" height="34" rx="8" fill="#0B172A" stroke="#1E3A5F" stroke-width="1"/>
  <text x="762" y="35" text-anchor="middle" font-size="10.5" font-weight="700" fill="#22D3EE">{data['range_start']} → {data['range_end']}</text>
  <text x="762" y="48" text-anchor="middle" font-size="9" fill="#64748B">AUTO-SYNCED: {data['updated_date']}</text>

  <!-- Main Left Panel: 3D Isometric City -->
  <rect x="24" y="68" width="560" height="354" rx="12" fill="url(#panelGrad)" stroke="#1E3A5F" stroke-width="1"/>
  <text x="42" y="90" font-size="10" font-weight="700" letter-spacing="1.5" fill="#22D3EE">ISOMETRIC COMMIT SKYLINE (98 DAYS)</text>
  <text x="566" y="90" text-anchor="end" font-size="10" fill="#FB923C">AMBER RIM = ACTIVE STREAK</text>

  <g id="city">
    {"".join(bars_svg)}
  </g>

  <!-- Bottom-Left KPI Cards -->
  <rect x="24" y="434" width="560" height="90" rx="12" fill="url(#panelGrad)" stroke="#1E3A5F" stroke-width="1"/>

  <text x="44" y="458" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#64748B">CONTRIBUTIONS</text>
  <text x="44" y="494" font-size="27" font-weight="800" fill="#F8FAFC">{data['total_contributions']}</text>
  <text x="44" y="511" font-size="9.5" fill="#22D3EE">{data['active_days']} active days</text>

  <line x1="184" y1="448" x2="184" y2="510" stroke="#1E293B" stroke-width="1"/>
  <text x="202" y="458" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#64748B">PEAK DAY</text>
  <text x="202" y="494" font-size="25" font-weight="800" fill="#22D3EE">{data['peak_day']}</text>
  <text x="202" y="511" font-size="9.5" fill="#94A3B8">max commits</text>

  <line x1="318" y1="448" x2="318" y2="510" stroke="#1E293B" stroke-width="1"/>
  <text x="336" y="458" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#64748B">REPOSITORIES</text>
  <text x="336" y="494" font-size="25" font-weight="800" fill="#38BDF8">{data['repos']}</text>
  <text x="336" y="511" font-size="9.5" fill="#94A3B8">★ {data['stars']} stars</text>

  <line x1="454" y1="448" x2="454" y2="510" stroke="#1E293B" stroke-width="1"/>
  <text x="472" y="458" font-size="9.5" font-weight="700" letter-spacing="1.2" fill="#64748B">PULL REQUESTS</text>
  <text x="472" y="494" font-size="25" font-weight="800" fill="#C084FC">{data['prs']}</text>
  <text x="472" y="511" font-size="9.5" fill="#94A3B8">{data['issues']} issues</text>

  <!-- Top-Right Panel: Activity Radar -->
  <rect x="598" y="68" width="278" height="232" rx="12" fill="url(#panelGrad)" stroke="#1E3A5F" stroke-width="1"/>
  <text x="616" y="90" font-size="10" font-weight="700" letter-spacing="1.5" fill="#22D3EE">ACTIVITY RADAR</text>
  <text x="858" y="90" text-anchor="end" font-size="9.5" fill="#64748B">LOG-SCALE</text>

  <polygon points="716,132 767,169 748,230 684,230 665,169" fill="none" stroke="#1E293B" stroke-width="1"/>
  <polygon points="716,150 750,175 737,215 695,215 682,175" fill="none" stroke="#1E293B" stroke-width="1"/>
  <polygon points="716,168 733,180 726,200 706,200 699,180" fill="none" stroke="#1E293B" stroke-width="1"/>

  <line x1="{cx}" y1="{cy}" x2="716" y2="132" stroke="#1E293B" stroke-width="1"/>
  <line x1="{cx}" y1="{cy}" x2="767" y2="169" stroke="#1E293B" stroke-width="1"/>
  <line x1="{cx}" y1="{cy}" x2="748" y2="230" stroke="#1E293B" stroke-width="1"/>
  <line x1="{cx}" y1="{cy}" x2="684" y2="230" stroke="#1E293B" stroke-width="1"/>
  <line x1="{cx}" y1="{cy}" x2="665" y2="169" stroke="#1E293B" stroke-width="1"/>

  <g class="radar-shape" filter="url(#glow)">
    <polygon points="{radar_polygon_str}" fill="url(#radarGrad)" stroke="#22D3EE" stroke-width="1.8"/>
    {"".join(dots_svg)}
  </g>
  {"".join(labels_svg)}

  <!-- Bottom-Right Panel: Streak Ring & Language Bars -->
  <rect x="598" y="312" width="278" height="212" rx="12" fill="url(#panelGrad)" stroke="#1E3A5F" stroke-width="1"/>
  <text x="616" y="334" font-size="10" font-weight="700" letter-spacing="1.5" fill="#FB923C">STREAK & STACK</text>

  <circle cx="662" cy="396" r="38" fill="none" stroke="#1E293B" stroke-width="7"/>
  <circle cx="662" cy="396" r="38" fill="none" stroke="url(#amberGrad)" stroke-width="7" stroke-linecap="round" transform="rotate(-90 662 396)" class="streak-arc"/>
  <text x="662" y="394" text-anchor="middle" font-size="17" font-weight="800" fill="#F8FAFC">{data['current_streak']}d</text>
  <text x="662" y="408" text-anchor="middle" font-size="8.5" fill="#FB923C">CURRENT</text>
  <text x="662" y="452" text-anchor="middle" font-size="9.5" fill="#94A3B8">Longest: <tspan fill="#F8FAFC" font-weight="700">{data['longest_streak']}d</tspan></text>

  <!-- Language Progress Bars -->
  <text x="720" y="362" font-size="9.5" font-weight="700" fill="#22D3EE">TOP LANGUAGES</text>

  <text x="720" y="381" font-size="9.5" fill="#F8FAFC">{l1_name}</text>
  <text x="858" y="381" text-anchor="end" font-size="9.5" fill="#22D3EE">{l1_pct}%</text>
  <rect x="720" y="386" width="138" height="5" rx="2.5" fill="#1E293B"/>
  <rect x="720" y="386" width="{round(138 * l1_pct / 100, 1)}" height="5" rx="2.5" fill="#22D3EE"/>

  <text x="720" y="407" font-size="9.5" fill="#F8FAFC">{l2_name}</text>
  <text x="858" y="407" text-anchor="end" font-size="9.5" fill="#38BDF8">{l2_pct}%</text>
  <rect x="720" y="412" width="138" height="5" rx="2.5" fill="#1E293B"/>
  <rect x="720" y="412" width="{round(138 * l2_pct / 100, 1)}" height="5" rx="2.5" fill="#38BDF8"/>

  <text x="720" y="433" font-size="9.5" fill="#F8FAFC">{l3_name}</text>
  <text x="858" y="433" text-anchor="end" font-size="9.5" fill="#FB923C">{l3_pct}%</text>
  <rect x="720" y="438" width="138" height="5" rx="2.5" fill="#1E293B"/>
  <rect x="720" y="438" width="{round(138 * l3_pct / 100, 1)}" height="5" rx="2.5" fill="#FB923C"/>

  <line x1="616" y1="472" x2="858" y2="472" stroke="#1E293B" stroke-width="1"/>
  <text x="616" y="496" font-size="9.5" fill="#94A3B8">Commits: <tspan fill="#F8FAFC" font-weight="700">{data['commits']}</tspan>  •  Reviews: <tspan fill="#F8FAFC" font-weight="700">{data['reviews']}</tspan></text>
</svg>
"""


def main():
    data = fetch_github_stats(USERNAME, TOKEN)
    svg = build_svg(data)
    with open("stats-city.svg", "w", encoding="utf-8") as f:
        f.write(svg)


if __name__ == "__main__":
    main()
