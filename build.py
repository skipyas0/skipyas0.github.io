"""Build the website from the (private) Obsidian vault into _site/.

The vault lives in its own private repo. Only what this script extracts reaches _site/,
which is the only folder that gets published:
  _site/content.json          cv + published projects (drafts are skipped)
  _site/workouts.json         workout stats (see workouts.py; no raw notes, no clock times)
  _site/p/<slug>/index.html   one page per post, so shared links get a title and preview
  _site/vault/assets/...      only the images that published content actually uses
  _site/sitemap.xml + the static site files

Usage: python3 build.py [--vault PATH]   (default: ../vault next to this repo, or $VAULT)
Local preview: python3 build.py && python3 -m http.server -d _site
No dependencies, runs in the deploy workflow too.
"""
import argparse
import html
import json
import os
import re
import shutil
import unicodedata
from pathlib import Path
from urllib.parse import quote

import workouts

SITE = "https://vojtechklouda.com"
ROOT = Path(__file__).parent
OUT = ROOT / "_site"
STATIC = ["index.html", "site.js", "training.js", "background.js", "style.css", "robots.txt"]


def parse_value(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        return [parse_value(v) for v in raw[1:-1].split(",") if v.strip()]
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    return raw


def split_frontmatter(text):
    """Parse the simple YAML that Obsidian's properties editor writes."""
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    if not match:
        return {}, text
    meta, key = {}, None
    for line in match.group(1).splitlines():
        item = re.match(r"^\s+-\s*(.*)$", line)
        if item and key:  # "  - value" list items
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(parse_value(item.group(1)))
        elif ":" in line:
            key, raw = line.split(":", 1)
            key = key.strip()
            meta[key] = parse_value(raw)
    return meta, text[match.end():]


def slugify(name):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", ascii_name.lower())).strip("-")


def head_meta(title, description, url, image="", kind="website"):
    """The <head> tags that link previews (LinkedIn etc.) and search engines read."""
    e = html.escape
    tags = [
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(description)}">',
        f'<link rel="canonical" href="{e(url)}">',
        f'<meta property="og:type" content="{kind}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
    ]
    if image:
        tags.append(f'<meta property="og:image" content="{e(image)}">')
    return "\n    ".join(tags)


def image_url(value):
    """`image:` is a file in vault/assets (just the name is enough) or a full URL."""
    if not value or value.startswith("http"):
        return value or ""
    return f"{SITE}/vault/assets/{value.split('/')[-1]}"


def write_post_pages(projects):
    template = (ROOT / "index.html").read_text(encoding="utf-8")
    start, end = "<!-- meta -->", "<!-- /meta -->"
    before, rest = template.split(start)
    after = rest.split(end)[1]
    for p in projects:
        url = f"{SITE}/p/{p['slug']}/"
        meta = head_meta(f"{p['title']} — Vojtěch Klouda", p["summary"] or p["title"], url,
                         image_url(p["image"]), kind="article")
        page = OUT / "p" / p["slug"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(f"{before}{start}\n    {meta}\n    {end}{after}", encoding="utf-8")

    urls = [f"{SITE}/"] + [f"{SITE}/p/{p['slug']}/" for p in projects]
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
        + "</urlset>\n", encoding="utf-8")


def copy_used_assets(vault, texts):
    """Publish only the assets that published text mentions (drafts' images stay private)."""
    published = "\n".join(texts)
    copied = []
    for path in sorted((vault / "assets").glob("*")):
        if path.is_file() and (path.name in published or quote(path.name) in published):
            dest = OUT / "vault" / "assets" / path.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            copied.append(path.name)
    return copied


def exercise_aliases(folder):
    """{spelling: canonical} from Exercises/<Canonical>.md and its `aliases` property."""
    table = {}
    for path in sorted(folder.glob("*.md")):
        meta, _ = split_frontmatter(path.read_text(encoding="utf-8"))
        names = meta.get("aliases") or []
        for name in [path.stem] + (names if isinstance(names, list) else [names]):
            if name:
                table[str(name)] = path.stem
    return table


def main():
    default_vault = os.environ.get("VAULT") or ROOT.parent / "vault"
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", type=Path, default=Path(default_vault))
    vault = parser.parse_args().vault.resolve()
    if not (vault / "cv.md").exists():
        raise SystemExit(f"No vault at {vault} (expected cv.md there). Pass --vault PATH.")

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for name in STATIC:
        shutil.copy2(ROOT / name, OUT / name)

    projects = []
    for path in sorted((vault / "projects").glob("*.md")):
        meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
        if meta.get("draft") is True:
            continue
        projects.append({
            "slug": slugify(path.stem),
            "file": path.name,
            "title": meta.get("title") or path.stem,
            "type": meta.get("type") or "project",
            "date": str(meta.get("date") or ""),
            "summary": meta.get("summary") or "",
            "link": meta.get("link") or "",
            "image": meta.get("image") or "",
            "tags": meta.get("tags") or [],
            "body": body.strip(),
        })
    projects.sort(key=lambda p: p["date"], reverse=True)

    _, cv = split_frontmatter((vault / "cv.md").read_text(encoding="utf-8"))
    (OUT / "content.json").write_text(
        json.dumps({"cv": cv.strip(), "projects": projects}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    write_post_pages(projects)
    assets = copy_used_assets(vault, [cv] + [p["body"] + "\n" + p["image"] for p in projects])

    sessions, warnings = workouts.load(vault / "workouts", exercise_aliases(vault / "Exercises"))
    (OUT / "workouts.json").write_text(
        json.dumps({"sessions": sessions}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")

    print(f"Built {OUT}/ from {vault}")
    print(f"  {len(projects)} post pages, {len(assets)} assets, {len(sessions)} workouts")
    for p in projects:
        print(f"  {SITE}/p/{p['slug']}/")
    for w in warnings:
        print(f"  warning: {w}")


if __name__ == "__main__":
    main()
