"""Draws the stats card in the profile README (assets/stats-light.svg and stats-dark.svg).

Runs every day from .github/workflows/stats.yml. Uses only the standard library.
"""
import datetime
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLYPHS = json.loads((ROOT / "scripts" / "glyphs.json").read_text())
SKIP_LANGUAGES = {"Jupyter Notebook"}  # its size is mostly saved chart images, not code

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes { languages(first: 20) { edges { size node { name color } } } }
    }
  }
}
"""


def fetch(login, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": login},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors") or not body.get("data", {}).get("user"):
        raise SystemExit(f"GitHub API error: {body.get('errors')}")
    return body["data"]["user"]


def summarise(user, today):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = sorted(
        (d["date"], d["contributionCount"])
        for week in calendar["weeks"]
        for d in week["contributionDays"]
        if d["date"] <= today
    )
    active = sum(1 for _, count in days if count)
    longest = run = 0
    for _, count in days:
        run = run + 1 if count else 0
        longest = max(longest, run)

    # A day without a commit only breaks the streak once that day is over.
    if days and days[-1][0] == today and days[-1][1] == 0:
        days.pop()
    current = 0
    for _, count in reversed(days):
        if not count:
            break
        current += 1

    sizes, colors = {}, {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name not in SKIP_LANGUAGES:
                sizes[name] = sizes.get(name, 0) + edge["size"]
                colors[name] = edge["node"]["color"] or "#8b9199"
    total = sum(sizes.values()) or 1
    top = sorted(sizes, key=sizes.get, reverse=True)[:4]
    languages = [(n, sizes[n] / total * 100, colors[n]) for n in top if sizes[n] / total >= 0.01]
    return calendar["totalContributions"], current, longest, active, languages


def text(value, x, y, size, weight="regular"):
    """Text drawn as shapes, so it looks the same on every device."""
    parts, offset = [], 0
    for char in value:
        advance, path = GLYPHS[weight].get(char, GLYPHS[weight]["-"])
        if path:
            parts.append(f'<path transform="translate({offset})" d="{path}"/>')
        offset += advance
    scale = size / 1000
    return f'<g transform="translate({x:.1f} {y}) scale({scale})">{"".join(parts)}</g>', offset * scale


def plural(days):
    return f"{days} day" if days == 1 else f"{days} days"


def draw(stats, background, ink, muted, edge):
    total, current, longest, active, languages = stats
    width, height, pad = 840, 262, 36
    out = []
    numbers = [
        (str(total), "contributions, past year"),
        (plural(current), "current streak") if current else (str(active), "active days, past year"),
        (plural(longest), "longest streak"),
    ]
    for i, (number, label) in enumerate(numbers):
        x = pad + i * 268
        out.append(f'<g fill="{ink}">{text(number, x, 82, 56, "bold")[0]}</g>')
        out.append(f'<g fill="{muted}">{text(label, x, 114, 20)[0]}</g>')

    out.append(f'<path stroke="{edge}" d="M{pad} 144H{width - pad}"/>')

    shown = sum(share for _, share, _ in languages) or 1
    bar, x = width - 2 * pad, pad
    out.append(f'<clipPath id="bar"><rect x="{pad}" y="170" width="{bar}" height="14" rx="7"/></clipPath><g clip-path="url(#bar)">')
    for _, share, color in languages:
        w = bar * share / shown
        out.append(f'<rect x="{x:.1f}" y="170" width="{w - 2:.1f}" height="14" fill="{color}"/>')
        x += w
    out.append("</g>")

    x = pad
    for name, share, color in languages:
        out.append(f'<circle cx="{x + 6}" cy="219" r="6" fill="{color}"/>')
        shape, w = text(name, x + 20, 226, 20)
        out.append(f'<g fill="{ink}">{shape}</g>')
        shape, w2 = text(f"{share:.0f}%", x + 28 + w, 226, 20)
        out.append(f'<g fill="{muted}">{shape}</g>')
        x += 28 + w + w2 + 34

    label = ", ".join(f"{number} {name}" for number, name in numbers) + ". " + ", ".join(
        f"{n} {s:.0f}%" for n, s, _ in languages
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="10" fill="{background}" stroke="{edge}"/>'
        + "".join(out)
        + "</svg>\n"
    )


def save(stats):
    assets = ROOT / "assets"
    (assets / "stats-light.svg").write_text(draw(stats, "#f4f4f2", "#15171a", "#5b626b", "#d8d9d6"))
    (assets / "stats-dark.svg").write_text(draw(stats, "#151a21", "#e8ebef", "#9aa4af", "#2b323b"))


if __name__ == "__main__":
    user = fetch(os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["GITHUB_TOKEN"])
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    save(summarise(user, today))
