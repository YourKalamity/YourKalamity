#!/usr/bin/env python3
import base64
import html
import json
import os
import pathlib
import urllib.request
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).parent
OUT = HERE.parent.parent / "aero.svg"

SPEED = 0.04
PAUSE = 2.2


def graphql(query, token, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "aero-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if "errors" in body:
        raise SystemExit("GitHub GraphQL error: " + json.dumps(body["errors"]))
    return body["data"]["user"]


def stats(login, token):
    stars, after = 0, None
    while True:
        user = graphql("""query($login: String!, $after: String) { user(login: $login) {
            createdAt followers { totalCount } pullRequests { totalCount }
            repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false) {
              pageInfo { hasNextPage endCursor } nodes { stargazerCount } } } }""", token, login=login, after=after)
        repos = user["repositories"]
        stars += sum(r["stargazerCount"] for r in repos["nodes"])
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]

    years = range(int(user["createdAt"][:4]), datetime.now(timezone.utc).year + 1)
    aliases = " ".join(f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") '
                       "{ contributionCalendar { totalContributions } }" for y in years)
    contrib = graphql("query($login: String!) { user(login: $login) { " + aliases + " } }", token, login=login)
    return {
        "contributions": sum(c["contributionCalendar"]["totalContributions"] for c in contrib.values()),
        "stars": stars,
        "prs": user["pullRequests"]["totalCount"],
        "followers": user["followers"]["totalCount"],
    }


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def stats_line(s):
    return " · ".join([plural(s["contributions"], "contribution"), plural(s["stars"], "star"),
                       plural(s["prs"], "pull request"), plural(s["followers"], "follower")])


def typing(t):
    starts, clock = [], 0.0
    for line in t["lines"]:
        starts.append(clock)
        clock += len(line) * SPEED + PAUSE
    total, skip = clock, len(t["lines"][0]) * SPEED

    def track(points):
        pts = sorted({round(sec / total, 5): v for sec, v in points}.items())
        return ";".join(f"{k:g}" for k, _ in pts), ";".join(f"{v:g}" for _, v in pts)

    anim = f'dur="{total:g}s" begin="-{skip:g}s" repeatCount="indefinite" calcMode="discrete"'
    out = []
    for n, (line, widths) in enumerate(zip(t["lines"], t["prefixes"])):
        end = starts[n + 1] if n + 1 < len(starts) else total
        kt, kv = track([(0, 0.01)] + [(starts[n] + k * SPEED, w + .5) for k, w in enumerate(widths)])
        vt, vv = track([(0, 0), (starts[n], 1), (end, 0)] if n else [(0, 1), (end, 0)])
        first = n == 0
        out.append(f"""<clipPath id="t{n}"><rect x="{t['x'] - 1}" y="{t['baseline'] - t['size'] - 4}" height="{t['size'] + 10}" width="{widths[-1] + 1 if first else 0.01}">
<animate attributeName="width" {anim} keyTimes="{kt}" values="{kv}"/></rect></clipPath>
<text x="{t['x']}" y="{t['baseline']}" font-size="{t['size']}" fill="{t['colour']}" clip-path="url(#t{n})" opacity="{1 if first else 0}">{html.escape(line)}
<animate attributeName="opacity" {anim} keyTimes="{vt}" values="{vv}"/></text>""")
    return "\n".join(out)


def b64(name):
    return base64.b64encode((HERE / name).read_bytes()).decode()


def main():
    scene = json.loads((HERE / "scene.json").read_text())
    text = stats_line(stats(os.environ["GH_USER"], os.environ["GH_TOKEN"]))
    w, h, st = scene["width"], scene["height"], scene["stats"]
    OUT.write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="m kalam, {html.escape(', '.join(scene['title']['lines']))}. {html.escape(text)}">
<style>@font-face{{font-family:'Segoe UI Web';src:url(data:font/woff2;base64,{b64('segoe-ui.woff2')}) format('woff2')}}
text{{font-family:'Segoe UI','Segoe UI Web',-apple-system,sans-serif}}</style>
<defs><clipPath id="r"><rect width="{w}" height="{h}" rx="8"/></clipPath></defs>
<image width="{w}" height="{h}" href="data:image/jpeg;base64,{b64('scene.jpg')}" clip-path="url(#r)"/>
{typing(scene["title"])}
<text x="{st['x']}" y="{st['baseline']}" font-size="{st['size']}" fill="{st['colour']}">{html.escape(text)}</text>
</svg>
""")
    print(text)


if __name__ == "__main__":
    main()
