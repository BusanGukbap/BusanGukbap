"""Refresh the public open-source contribution cards in the profile README."""
from collections import Counter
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
    "saadkamal/opensky": "Windows keyboard detection",
    "tt-a1i/archify": "Korean documentation",
    "oblien/openship": "Korean documentation",
}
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


def merged_pr_counts():
    query = " ".join(("is:pr", "is:merged", "is:public", f"author:{USERNAME}", *EXCLUDED))
    counts = Counter()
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
                raise RuntimeError("Duplicate PR returned by GitHub search.")
            seen.add(item["id"])
            repo = item["repository_url"].split("/repos/", 1)[1]
            counts[repo] += 1
        if len(seen) == expected:
            return counts
    raise RuntimeError("GitHub search returned fewer PRs than expected.")


def qualifying_projects(counts):
    projects = []
    featured_order = {name: index for index, name in enumerate(PROJECT_LABELS)}
    for name, count in counts.items():
        repo = api_json("/repos/" + quote(name, safe="/"))
        license_id = (repo.get("license") or {}).get("spdx_id")
        if repo["private"] or repo["fork"] or license_id not in LICENSES:
            continue
        full_name = repo["full_name"]
        label = PROJECT_LABELS.get(full_name, repo.get("description") or "Open source project")
        label = " ".join(label.split())
        if len(label) > 110:
            label = label[:107].rstrip() + "..."
        projects.append((full_name, count, label))
    projects.sort(key=lambda project: (
        featured_order.get(project[0], len(featured_order)), -project[1], project[0].lower()
    ))
    return projects


def project_card(project):
    name, count, description = project
    owner = name.split("/", 1)[0]
    base = f"https://github.com/{name}"
    query = f"is%3Apr+author%3A{USERNAME}+is%3Amerged"
    plural = "" if count == 1 else "s"
    return f"""<td align="center" valign="top" width="50%">
  <a href="{base}"><img src="https://github.com/{owner}.png?size=96" width="48" height="48" alt="{owner}"/></a><br/>
  <a href="{base}"><b>{name}</b></a><br/>
  <img src="https://img.shields.io/github/stars/{name}?style=flat-square&label=stars&color=E3B341" alt="GitHub stars"/>
  <a href="{base}/pulls?q={query}"><img src="https://img.shields.io/badge/merged_PRs-{count}-8957E5?style=flat-square" alt="{count} merged pull request{plural}"/></a><br/>
  <sub>{escape(description)}</sub>
</td>"""


def render(projects):
    if not projects:
        raise RuntimeError("No qualifying projects returned; preserving the existing README.")
    total = sum(count for _, count, _ in projects)
    cards = [project_card(project) for project in projects]
    rows = ["<tr>\n" + "\n".join(cards[i:i + 2]) + "\n</tr>" for i in range(0, len(cards), 2)]
    table = "\n".join(rows)
    return f"""
![Projects](https://img.shields.io/badge/projects-{len(projects)}-0969DA?style=flat-square&logo=github&logoColor=white)
![Merged PRs](https://img.shields.io/badge/merged_PRs-{total}-8957E5?style=flat-square)

<table>
{table}
</table>

<sub>PR counts are refreshed daily. Click a merged PR badge to browse the contributions.</sub>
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
    projects = qualifying_projects(merged_pr_counts())
    changed = update_readme(README, projects)
    total = sum(count for _, count, _ in projects)
    print(f"Found {len(projects)} public projects and {total} merged PRs. README changed: {changed}")


if __name__ == "__main__":
    main()
