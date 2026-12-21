"""Redraws the contribution waveform and the merged PR counts in README.md.

Standard library only. Needs GITHUB_TOKEN in the environment.
Run it from anywhere: python3 scripts/render.py
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import urllib.parse
import urllib.request

USER = "partik03"
NAME = "Partik Singh"
TAGLINE = ["I work on AI agents, developer tools", "and multi-cloud libraries."]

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

THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "idle": "#d1d9e0", "live": "#d1431f"},
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "idle": "#3d444d", "live": "#ff7a59"},
}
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


def upstream_table(counts):
    rows = ["| Project | Merged | What I did |", "| :-- | --: | :-- |"]
    for label, repos, what in UPSTREAM:
        query = urllib.parse.quote_plus(
            " ".join(["is:pr is:merged", f"author:{USER}", *(f"repo:{r}" for r in repos)]))
        total = sum(counts.get(r.lower(), 0) for r in repos)
        rows.append(f"| [{label}](https://github.com/{repos[0]}) "
                    f"| [{total}](https://github.com/search?q={query}&type=pullrequests) | {what} |")
    return "\n".join(rows)


def main():
    # Fetch everything first, so a failed request leaves the current page untouched.
    weeks, counts = weekly_contributions(), merged_counts()
    readme = ROOT / "README.md"
    page, found = re.subn(r"(<!-- upstream:start -->\n).*?(<!-- upstream:end -->)",
                          lambda m: m[1] + "\n" + upstream_table(counts) + "\n\n" + m[2],
                          readme.read_text(), flags=re.S)
    if found != 1:
        raise SystemExit("README.md must contain one upstream:start / upstream:end pair")
    (ROOT / "assets").mkdir(exist_ok=True)
    for theme in THEMES:
        for narrow in (False, True):
            name = f"wave-{theme}{'-narrow' if narrow else ''}.svg"
            (ROOT / "assets" / name).write_text(draw(weeks, theme, narrow))
    readme.write_text(page)


if __name__ == "__main__":
    main()
