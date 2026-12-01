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
