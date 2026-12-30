"""Refresh the public open-source contribution cards in the profile README."""
from collections import Counter, defaultdict
from html import escape
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

USERNAME = "BusanGukbap"
# Personal, hackathon, school, and team projects are outside this section.
EXCLUDED = (
    "-user:BusanGukbap",
    "-org:2026-Softbank-Hackathon-Charlie",
    "-org:softbank-hackathon-2026",
    "-org:2025-softbank-hackathon",
    "-org:Reciping",
    "-org:snowducks",
    "-user:sosschs9",
    "-org:woowacourse-precourse",
)
LICENSES = {
    "0BSD", "Apache-2.0", "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause",
    "BSL-1.0", "ISC", "MPL-2.0", "EPL-1.0", "EPL-2.0", "EUPL-1.2",
    "GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0", "AGPL-3.0",
    "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later",
    "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later",
    "AGPL-3.0-only", "AGPL-3.0-or-later", "Unlicense", "WTFPL", "Zlib",
    # Open documentation and content licenses are also appropriate here.
    "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0",
}
PROJECT_LABELS = {
    "kubernetes/website": "Korean and Japanese documentation",
    "helm/helm-www": "Korean documentation and examples",
    "docker/docs": "Docker Compose documentation",
    "legeling/awesome-codex-pet": "CLI validation, localization, and pet assets",
    "nexu-io/open-design": "MCP integration and localization",
    "saadkamal/opensky": "Windows bug reports, fixes, and localization",
    "tt-a1i/archify": "Korean documentation",
    "oblien/openship": "Korean documentation",
    "stablyai/orca": "Windows Codex model picker issue",
}
METRICS = (
    ("merged", "Merged PRs", "8957E5", "pulls", "is:pr is:merged"),
    ("open", "Open PRs", "238636", "pulls", "is:pr is:open"),
    ("closed", "Closed PRs", "DA3633", "pulls", "is:pr is:closed is:unmerged"),
    ("issues", "Issues", "B08800", "issues", "is:issue"),
)
START = "<!-- OSS:START -->"
END = "<!-- OSS:END -->"
README = Path(__file__).resolve().parents[1] / "README.md"


def api_json(path, params=None):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urlencode(params)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "github-profile-contributions",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    # Public requests can see all public projects, even beyond the installation.
    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        token = os.environ.get("GITHUB_TOKEN")
        if error.code not in (403, 429) or not token:
            raise
    headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def search_items(kind):
    query = " ".join((f"is:{kind}", "is:public", f"author:{USERNAME}", *EXCLUDED))
    items = []
    seen = set()
    expected = None
    for page in range(1, 11):
        result = api_json("/search/issues", {
            "q": query, "per_page": 100, "page": page, "sort": "created", "order": "asc"
        })
        if expected is None:
            expected = result["total_count"]
        if result["incomplete_results"] or result["total_count"] != expected:
            raise RuntimeError("GitHub search results are incomplete or changed during pagination.")
        if expected > 1000:
            raise RuntimeError("GitHub search limit exceeded; split the query by date.")
        for item in result["items"]:
            if item["id"] in seen:
                raise RuntimeError("Duplicate contribution returned by GitHub search.")
            seen.add(item["id"])
            items.append(item)
        if len(seen) == expected:
            return items
    raise RuntimeError("GitHub search returned fewer contributions than expected.")


def contribution_counts():
    counts = defaultdict(Counter)
    for item in search_items("pr"):
        repo = item["repository_url"].split("/repos/", 1)[1]
        state = "merged" if item["pull_request"]["merged_at"] else item["state"]
        if state not in ("merged", "open", "closed"):
            raise RuntimeError(f"Unexpected pull request state: {state}")
        counts[repo][state] += 1
    for item in search_items("issue"):
        repo = item["repository_url"].split("/repos/", 1)[1]
        counts[repo]["issues"] += 1
    return counts


def qualifying_projects(counts):
    projects = []
    featured_order = {name: index for index, name in enumerate(PROJECT_LABELS)}
    for name, metrics in counts.items():
        repo = api_json("/repos/" + quote(name, safe="/"))
        license_id = (repo.get("license") or {}).get("spdx_id")
        if repo["private"] or repo["fork"] or license_id not in LICENSES:
            continue
        full_name = repo["full_name"]
        label = PROJECT_LABELS.get(full_name, repo.get("description") or "Open source project")
        label = " ".join(label.split())
        if len(label) > 110:
            label = label[:107].rstrip() + "..."
        projects.append((full_name, metrics, label))
    projects.sort(key=lambda project: (
        featured_order.get(project[0], len(featured_order)),
        -sum(project[1].values()),
        project[0].lower(),
    ))
    return projects


def badge_url(label, count, color):
    return f"https://img.shields.io/badge/{label.replace(' ', '_')}-{count}-{color}?style=flat-square"


def metric_badge(base, metrics, metric):
    key, label, color, endpoint, qualifiers = metric
    count = metrics[key]
    query = urlencode({"q": f"{qualifiers} author:{USERNAME}"})
    return f'<a href="{base}/{endpoint}?{query}"><img src="{badge_url(label, count, color)}" alt="{label}: {count}"/></a>'


def project_card(project):
    name, metrics, description = project
    owner = name.split("/", 1)[0]
    base = f"https://github.com/{name}"
    badges = [metric_badge(base, metrics, metric) for metric in METRICS]
    return f"""<td align="center" valign="top" width="50%">
  <a href="{base}"><img src="https://github.com/{owner}.png?size=96" width="48" height="48" alt="{owner}"/></a><br/>
  <a href="{base}"><b>{name}</b></a><br/>
  <img src="https://img.shields.io/github/stars/{name}?style=flat-square&label=stars&color=E3B341" alt="GitHub stars"/><br/>
  {' '.join(badges[:2])}<br/>
  {' '.join(badges[2:])}<br/>
  <sub>{escape(description)}</sub>
</td>"""


def total_metrics(projects):
    totals = Counter()
    for _, metrics, _ in projects:
        totals.update(metrics)
    return totals


def render(projects):
    if not projects:
        raise RuntimeError("No qualifying projects returned; preserving the existing README.")
    totals = total_metrics(projects)
    summary = "\n".join(
        f"![{label}]({badge_url(label, totals[key], color)})"
        for key, label, color, _, _ in METRICS
    )
    cards = [project_card(project) for project in projects]
    rows = ["<tr>\n" + "\n".join(cards[i:i + 2]) + "\n</tr>" for i in range(0, len(cards), 2)]
    table = "\n".join(rows)
    return f"""
![Projects](https://img.shields.io/badge/projects-{len(projects)}-0969DA?style=flat-square&logo=github&logoColor=white)
{summary}

<table>
{table}
</table>

<sub>Closed PRs exclude merged PRs. Issues include both open and closed reports. Click a badge to browse the corresponding contributions.</sub>
<br/>
<sub><a href="https://github.com/{USERNAME}/{USERNAME}/actions/workflows/update-contributions.yml">Refresh manually</a></sub>
"""


def update_readme(path, projects):
    original = path.read_text(encoding="utf-8")
    if original.count(START) != 1 or original.count(END) != 1:
        raise RuntimeError("Expected exactly one pair of contribution markers in README.")
    before, _, remainder = original.partition(START)
    _, separator, after = remainder.partition(END)
    if not separator:
        raise RuntimeError("Contribution markers are out of order.")
    updated = before + START + render(projects) + END + after
    if updated != original:
        path.write_text(updated, encoding="utf-8", newline="\n")
        return True
    return False


def main():
    projects = qualifying_projects(contribution_counts())
    changed = update_readme(README, projects)
    totals = total_metrics(projects)
    summary = ", ".join(f"{label}: {totals[key]}" for key, label, *_ in METRICS)
    print(f"Found {len(projects)} public projects ({summary}). README changed: {changed}")


if __name__ == "__main__":
    main()
