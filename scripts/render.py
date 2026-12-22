"""Redraws the contribution waveform and grid, the skill tracks, the merged PR counts and the recent PRs.

Standard library only. Needs GITHUB_TOKEN in the environment.
Run it from anywhere: python3 scripts/render.py
"""
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import urllib.parse
import urllib.request

USER = "partik03"
NAME = "Partik Singh"
TAGLINE = ["Software engineer at JPMorgan Chase,", "building AI agents."]

# Open source work shown in the README: label, repos, what I did there.
UPSTREAM = [
    ("Lingo.dev", ["lingodotdev/lingo.dev"],
     "XML, SRT, VTT and XLIFF file loaders for the CLI, plus its login and logout commands"),
    ("NodeCloud", ["leopardslab/nodecloud"],
     "Oracle and Linode providers, generated from their SDKs (GSoC 2023)"),
    ("RustCloud", ["c2siorg/RustCloud"],
     "AWS and GCP packages (GSoC 2024)"),
    ("Meshery", ["meshery/meshery"],
     "UI fixes across the settings, filters and applications pages"),
    ("Novu", ["novuhq/novu-rust", "novuhq/go-novu"],
     "Execution API in the Rust SDK, tenants API in the Go SDK"),
    ("KubeArmor", ["kubearmor/kubearmor-client"],
     "Fixed a panic in the CLI's probe command"),
]

RECENT = 10  # most recent PRs listed one by one

# Skill tracks: skill, then clips of (label, kind, first day, last day or None if ongoing).
JPMC = ("JPMorgan", "job", "2025-08-01", None)
INTERNSHIP = ("JPMorgan intern", "job", "2024-05-01", "2024-07-31")
TEXTR = ("Textr AI", "job", "2023-11-01", "2025-01-31")
NODECLOUD = ("NodeCloud", "oss", "2023-05-01", "2023-08-31")
RUSTCLOUD = ("RustCloud", "oss", "2024-05-01", "2024-08-31")
RUSTCODER = ("RustCoder", "oss", "2025-09-01", "2025-11-30")
AIETH = ("aieth", "own", "2025-07-12", "2025-09-27")
TRACKS = [
    ("AI agents, LLMs", [TEXTR, JPMC, ("gromo-realtime", "own", "2025-05-30", "2025-05-31"),
                         RUSTCODER, ("onco-assist", "own", "2025-09-01", "2025-09-15")]),
    ("Python", [TEXTR, JPMC, INTERNSHIP, AIETH]),
    ("Cloud, infra", [NODECLOUD, RUSTCLOUD, JPMC, INTERNSHIP]),
    ("Rust", [("Novu", "oss", "2023-10-19", "2023-10-19"), RUSTCLOUD,
              ("openlayer-rust", "own", "2024-11-02", "2024-11-02"), RUSTCODER]),
    ("JavaScript, TS", [("Meshery", "oss", "2022-12-07", "2023-02-20"), NODECLOUD, TEXTR,
                        ("Lingo.dev", "oss", "2024-11-02", "2025-06-07"),
                        ("flowtest", "own", "2025-06-18", "2025-06-23")]),
    ("Go", [("Novu", "oss", "2023-10-09", "2023-10-09"), TEXTR,
            ("KubeArmor", "oss", "2024-03-15", "2024-03-15")]),
    ("Web3", [("Solidity apps", "own", "2022-09-26", "2023-01-01"),
              ("SnapX", "own", "2023-02-01", "2023-04-11"), AIETH]),
]
KINDS = [("job", "Jobs"), ("oss", "Open source"), ("own", "Projects and hackathons")]

THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "idle": "#d1d9e0", "live": "#d1431f",
              "job": "#d1431f", "oss": "#2a78d6", "own": "#1a7f5a", "on": "#ffffff", "page": "#ffffff"},
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "idle": "#3d444d", "live": "#e8623f",
             "job": "#e8623f", "oss": "#3987e5", "own": "#199e70", "on": "#0d1117", "page": "#0d1117"},
}
# GitHub's own contribution greens, from no contributions to the busiest quarter.
GREENS = {"light": ["#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329"],
          "dark": ["#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364"]}
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def api(path, body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if isinstance(data, dict) and data.get("errors"):
        raise RuntimeError(data["errors"])
    return data


def weekly_contributions():
    """[(week start, contributions)] from the week the account was created."""
    query = """query($u:String!,$from:DateTime!,$to:DateTime!){user(login:$u){createdAt
      contributionsCollection(from:$from,to:$to){contributionCalendar{weeks{contributionDays{
      date contributionCount}}}}}}"""
    today = dt.datetime.now(dt.timezone.utc).date()
    created, year, weeks = today, today.year, {}
    while year >= created.year:
        user = api("/graphql", {"query": query, "variables": {
            "u": USER, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"}})["data"]["user"]
        created = dt.date.fromisoformat(user["createdAt"][:10])
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                date = dt.date.fromisoformat(day["date"])
                if created <= date <= today:
                    start = date - dt.timedelta(days=(date.weekday() + 1) % 7)
                    weeks[start] = weeks.get(start, 0) + day["contributionCount"]
        year -= 1
    return sorted(weeks.items())


def daily_contributions():
    """The contribution calendar of the past year: (total, weeks of (date, count, level) days)."""
    query = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}"""
    calendar = api("/graphql", {"query": query, "variables": {"u": USER}})["data"]["user"][
        "contributionsCollection"]["contributionCalendar"]
    weeks = [[(dt.date.fromisoformat(d["date"]), d["contributionCount"], LEVELS.index(d["contributionLevel"]))
              for d in week["contributionDays"]] for week in calendar["weeks"]]
    return calendar["totalContributions"], weeks


def merged_counts():
    query = urllib.parse.quote(f"author:{USER} is:pr is:merged is:public -user:{USER}")
    counts, page = {}, 1
    while True:
        data = api(f"/search/issues?q={query}&per_page=100&page={page}")
        for item in data["items"]:
            repo = item["repository_url"].split("/repos/")[1].lower()
            counts[repo] = counts.get(repo, 0) + 1
        if page * 100 >= min(data["total_count"], 1000):
            return counts
        page += 1


def draw(weeks, theme, narrow):
    c = THEMES[theme]
    width, per_bar = (400, 2) if narrow else (840, 1)
    name_size, tag_size, small = (38, 19, 13) if narrow else (52, 22, 14)
    bars = [(weeks[i][0], sum(v for _, v in weeks[i:i + per_bar])) for i in range(0, len(weeks), per_bar)]

    text, y = [], name_size
    text.append(f'<text y="{y}" class="n">{NAME}</text>')
    for line in (TAGLINE if narrow else [" ".join(TAGLINE)]):
        y += round(tag_size * 1.55)
        text.append(f'<text y="{y}" class="t">{line}</text>')

    reach = 52 if narrow else 64
    mid = y + 30 + reach
    pitch = width / len(bars)
    peak = math.log1p(max(v for _, v in bars) or 1)
    shapes, years, seen = [], [], None
    for i, (start, value) in enumerate(bars):
        x, half = i * pitch, 1 + (reach - 1) * math.log1p(value) / peak
        shapes.append(f'<rect x="{x:.2f}" y="{mid - half:.1f}" width="{pitch * .66:.2f}" height="{half * 2:.1f}" '
                      f'rx="{pitch * .33:.2f}" style="animation-delay:{i * 5 / len(bars):.2f}s"/>')
        if start.year != seen:
            seen = start.year
            years.append(f'<text x="{x:.1f}" y="{mid + reach + 26}" class="s">{seen}</text>')
    unit = "two weeks" if per_bar == 2 else "one week"
    note_y = mid + reach + 50
    note = f'<text y="{note_y}" class="s">Each bar is {unit} of GitHub contributions, on a log scale.</text>'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {note_y + 18}" width="{width}" height="{note_y + 18}" role="img">
<title>{NAME}. {" ".join(TAGLINE)} GitHub contributions since {bars[0][0].year}, drawn as a waveform.</title>
<style>
text{{font-family:{FONT};fill:{c["muted"]}}}
.n{{font-size:{name_size}px;font-weight:700;letter-spacing:-.02em;fill:{c["ink"]}}}
.t{{font-size:{tag_size}px}}
.s{{font-size:{small}px}}
rect{{fill:{c["live"]};transform-box:fill-box;transform-origin:center;animation:play .45s ease-out backwards}}
@keyframes play{{0%{{fill:{c["idle"]};transform:scaleY(.4)}}60%{{transform:scaleY(1.12)}}}}
@media (prefers-reduced-motion:reduce){{rect{{animation:none}}}}
</style>
{"".join(text)}
<g>{"".join(shapes)}</g>
{"".join(years)}{note}
</svg>
"""


def draw_grid(calendar, theme, narrow):
    total, weeks = calendar
    if narrow:
        weeks = weeks[-26:]
        total = sum(count for week in weeks for _, count, _ in week)
    greens, c = GREENS[theme], THEMES[theme]
    width, left, top = (400, 30, 22) if narrow else (840, 32, 22)
    pitch = (width - left) / len(weeks)
    cell = pitch * .8
    sweep, ripple = 1.6, 2.8
    cells, months, seen = [], [], None
    for col, week in enumerate(weeks):
        x = left + col * pitch
        for date, count, level in week:
            y = top + ((date.weekday() + 1) % 7) * pitch
            delay = f"{col * sweep / len(weeks):.2f}s"
            if level:
                delay += f",{sweep + .6 + col * ripple / len(weeks):.2f}s"
            cells.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.5" '
                         f'class="{"g" if level else "e"}" fill="{greens[level]}" style="animation-delay:{delay}"/>')
        first = week[0][0]
        if first.month != seen and col < len(weeks) - 2:
            if seen is not None or first.day <= 7:
                if not months or x - months[-1][0] > 3 * pitch:
                    months.append((x, first.strftime("%b")))
            seen = first.month
    labels = [f'<text x="{x:.1f}" y="{top - 8}" class="s">{m}</text>' for x, m in months]
    labels += [f'<text x="0" y="{top + row * pitch + cell - 1.5:.1f}" class="s">{day}</text>'
               for row, day in ((1, "Mon"), (3, "Wed"), (5, "Fri"))]
    bottom = top + 7 * pitch + 22
    span = "the last 26 weeks" if narrow else "the last year"
    labels.append(f'<text x="{left}" y="{bottom}" class="s">{total:,} contributions in {span}</text>')
    legend_x = width - 5 * 14 - 34
    labels.append(f'<text x="{legend_x - 6}" y="{bottom}" class="s" text-anchor="end">Less</text>')
    labels += [f'<rect x="{legend_x + i * 14}" y="{bottom - 10}" width="11" height="11" rx="2.5" fill="{g}"/>'
               for i, g in enumerate(greens)]
    labels.append(f'<text x="{legend_x + 5 * 14 + 2}" y="{bottom}" class="s">More</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {bottom + 6}" width="{width}" height="{bottom + 6}" role="img">
<title>{total:,} GitHub contributions in {span}, one square per day, darker green for busier days.</title>
<style>
text{{font-family:{FONT};fill:{c["muted"]};font-size:12px}}
rect.e,rect.g{{transform-box:fill-box;transform-origin:center}}
rect.e{{animation:in .4s ease-out backwards}}
rect.g{{animation:in .4s ease-out backwards,ripple 7s ease-in-out infinite}}
@keyframes in{{0%{{transform:scale(0)}}}}
@keyframes ripple{{0%,12%,100%{{transform:scale(1)}}6%{{transform:scale(1.3)}}}}
@media (prefers-reduced-motion:reduce){{rect.e,rect.g{{animation:none}}}}
</style>
{"".join(cells)}
{"".join(labels)}
</svg>
"""


def pack(clips, x_of, right, char):
    """Put clips on as few rows as possible, with each label inside, right or left of its clip."""
    rows, placed = [], []
    for label, kind, first, last in sorted(clips, key=lambda k: k[2]):
        x0 = x_of(dt.date.fromisoformat(first))
        x1 = max(x0 + 7, x_of(dt.date.fromisoformat(last)) if last else right)
        text = len(label) * char
        if x1 - x0 > text + 14:
            options = [("in", x0, x1)]
        else:
            options = [("right", x0, x1 + 5 + text), ("left", x0 - 5 - text, x1)]
            options = [o for o in options if o[1] >= x_of(None) and o[2] <= right]
        row = 0
        while True:
            if row == len(rows):
                rows.append([])
            fit = next((o for o in options if all(o[2] + 8 <= a or o[1] >= b + 8 for a, b in rows[row])), None)
            if fit:
                rows[row].append(fit[1:])
                placed.append((label, kind, x0, x1, row, fit[0], last is None))
                break
            row += 1
    return len(rows), placed


def draw_tracks(weeks, theme, narrow):
    c = THEMES[theme]
    width, left, size = (400, 0, 13) if narrow else (840, 132, 13)
    start, end = weeks[0][0], weeks[-1][0] + dt.timedelta(days=7)
    row_h, bar_h, char = 22, 16, size * .54

    def x_of(day):
        return left if day is None else left + (width - left) * min(1, (day - start).days / (end - start).days)

    out, x, y = [], 0, 14
    for kind, name in KINDS:
        out.append(f'<rect x="{x}" y="{y - 10}" width="12" height="12" rx="3" fill="{c[kind]}"/>'
                   f'<text x="{x + 18}" y="{y}" class="s">{name}</text>')
        x += 18 + len(name) * char + 20
    y += 18
    top = y
    for skill, clips in TRACKS:
        rows, placed = pack(clips, x_of, width, char)
        out.append(f'<path d="M0 {y}H{width}" stroke="{c["idle"]}" stroke-opacity=".6"/>')
        if narrow:
            out.append(f'<text y="{y + 20}" class="k">{skill}</text>')
            y += 24
        else:
            out.append(f'<text y="{y + 8 + bar_h - 3}" class="k">{skill}</text>')
        for label, kind, x0, x1, row, side, ongoing in placed:
            cy, r = y + 8 + row * row_h, 4
            shape = (f"M{x1:.1f} {cy}H{x0 + r:.1f}a{r} {r} 0 0 0 -{r} {r}v{bar_h - 2 * r}a{r} {r} 0 0 0 {r} {r}H{x1:.1f}z"
                     if ongoing else None)
            delay = f'style="animation-delay:{5 * (x0 - left) / (width - left):.2f}s"'
            bar = (f'<path d="{shape}" fill="{c[kind]}"/>' if shape else
                   f'<rect x="{x0:.1f}" y="{cy}" width="{x1 - x0:.1f}" height="{bar_h}" rx="{min(r, (x1 - x0) / 2):.1f}" '
                   f'fill="{c[kind]}"/>')
            tx, anchor, cls = {"in": (x0 + 7, "start", "i"), "right": (x1 + 5, "start", "s"),
                               "left": (x0 - 5, "end", "s")}[side]
            out.append(f'<g class="c" {delay}>{bar}<text x="{tx:.1f}" y="{cy + 12.5}" text-anchor="{anchor}" '
                       f'class="{cls}">{label}</text></g>')
        y += 16 + rows * row_h - (row_h - bar_h)
    grid = []
    for year in range(start.year, end.year + 1):
        gx = x_of(max(start, dt.date(year, 1, 1)))
        if year > start.year:
            grid.append(f'<path d="M{gx:.1f} {top}V{y}" stroke="{c["idle"]}" stroke-opacity=".6"/>')
        out.append(f'<text x="{gx:.1f}" y="{y + 18}" class="s">{year}</text>')
    head = f'<path class="p" d="M{width - 1} {top}V{y}" stroke="{c["ink"]}" stroke-width="1.5"/>'
    names = ", ".join(skill for skill, _ in TRACKS)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {y + 26}" width="{width}" height="{y + 26}" role="img">
<title>Skill tracks ({names}), with a clip for each job or project where I used the skill.</title>
<style>
text{{font-family:{FONT};fill:{c["muted"]};font-size:{size}px}}
.k{{font-weight:600;fill:{c["ink"]};font-size:14px}}
.i{{font-weight:600;fill:{c["on"]}}}
.s{{paint-order:stroke;stroke:{c["page"]};stroke-width:4px;stroke-linejoin:round}}
.c{{animation:on .5s ease-out backwards}}
.p{{animation:sweep 5s linear backwards}}
@keyframes on{{0%{{opacity:.35}}}}
@keyframes sweep{{0%{{transform:translateX(-{width - left - 1}px)}}}}
@media (prefers-reduced-motion:reduce){{.c,.p{{animation:none}}}}
</style>
{"".join(grid)}
{"".join(out)}
{head}
</svg>
"""


def upstream_table(counts):
    rows = ["| Project | Merged | What I did |", "| :-- | --: | :-- |"]
    for label, repos, what in UPSTREAM:
        query = urllib.parse.quote_plus(
            " ".join(["is:pr is:merged", f"author:{USER}", *(f"repo:{r}" for r in repos)]))
        total = sum(counts.get(r.lower(), 0) for r in repos)
        rows.append(f"| [{label}](https://github.com/{repos[0]}) "
                    f"| [{total}](https://github.com/search?q={query}&type=pullrequests) | {what} |")
    return "\n".join(rows)


def recent_prs():
    """Open and merged PRs from the past year in other people's public repos, newest first."""
    since = dt.date.today() - dt.timedelta(days=365)
    # is:public matters: a personal token would also return private repos.
    query = urllib.parse.quote_plus(f"is:pr is:public author:{USER} -user:{USER} created:>={since}")
    items = api(f"/search/issues?q={query}&sort=created&order=desc&per_page=100")["items"]
    return [i for i in items if i["state"] == "open" or i["pull_request"].get("merged_at")][:RECENT]


def recent_table(prs):
    rows = ["| Project | Pull request | Status |", "| :-- | :-- | :-- |"]
    for pr in prs:
        repo = pr["repository_url"].split("/repos/")[1]
        title = re.sub(r"^\w+(\([^)]*\))?!?: ", "", pr["title"])
        # Maintainers can edit titles, so nothing in one may turn into markup here.
        title = re.sub(r"([\\`*_\[\]|~])", r"\\\1", html.escape(title[:1].upper() + title[1:], quote=False))
        status = "Merged" if pr["pull_request"].get("merged_at") else "Open"
        rows.append(f"| [{repo.split('/')[1]}](https://github.com/{repo}) | [{title}]({pr['html_url']}) | {status} |")
    return "\n".join(rows)


def fill(page, name, table):
    page, found = re.subn(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)",
                          lambda m: m[1] + "\n" + table + "\n\n" + m[2], page, flags=re.S)
    if found != 1:
        raise SystemExit(f"README.md must contain one {name}:start / {name}:end pair")
    return page


def main():
    # Fetch everything first, so a failed request leaves the current page untouched.
    weeks, calendar, counts, prs = weekly_contributions(), daily_contributions(), merged_counts(), recent_prs()
    readme = ROOT / "README.md"
    page = fill(readme.read_text(), "upstream", upstream_table(counts))
    page = fill(page, "recent", recent_table(prs))
    (ROOT / "assets").mkdir(exist_ok=True)
    for theme in THEMES:
        for narrow in (False, True):
            name = f"{theme}{'-narrow' if narrow else ''}.svg"
            (ROOT / "assets" / f"wave-{name}").write_text(draw(weeks, theme, narrow))
            (ROOT / "assets" / f"tracks-{name}").write_text(draw_tracks(weeks, theme, narrow))
            (ROOT / "assets" / f"grid-{name}").write_text(draw_grid(calendar, theme, narrow))
    readme.write_text(page)


if __name__ == "__main__":
    main()
