"""Build offline ADP handbooks directly from the public documentation sources."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import posixpath
import re
import runpy
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

from offline_api import api_markdown
from offline_mdx import convert_body

ROOT = Path(__file__).resolve().parents[1]
# Use the same allowlist and redirects as the website export, without invoking mint.
SOURCE = runpy.run_path(str(ROOT / "scripts/export-offline.py"))
LINK = re.compile(r"(?<=\]\()/([^)\s#]+)")
QUERY_LINK = re.compile(r"(?<=\]\()/(?!/)([^)\s?#]+)\?([^)\s#]*)(#[^)\s]*)?(?=\))")
FENCE = re.compile(r"(^[ \t]*\x60{3,}[^\n]*\n.*?^[ \t]*\x60{3,}[ \t]*$)", re.M | re.S)


def offline_links(body, headings):
    """Resolve website selectors before rendering any of the three static formats."""
    if "?" not in body:
        return body

    def resolve(match):
        path, query, fragment = match.groups()
        selected = parse_qs(query).get("type", [None])[0]
        # convert_body expands the document picker into level-three headings.
        if (path, selected) in headings:
            slug = re.sub(r"[^\w -]", "", selected.lower()).replace(" ", "-")
            return f"/{path}#{slug}"
        return f"/{path}{fragment or ''}"

    parts = FENCE.split(body)
    parts[::2] = [QUERY_LINK.sub(resolve, block) for block in parts[::2]]
    return "".join(parts)


def read_pages(site, language, redirects):
    pages = []
    seen = set()
    for tab in language["tabs"]:
        for path in SOURCE["navigation_pages"](tab):
            if path in seen:
                continue
            seen.add(path)
            text = (site / (path + ".mdx")).read_text(encoding="utf-8")
            _, header, content = text.split("---", 2)
            meta = yaml.safe_load(header)
            en = language["language"] == "en"
            body = convert_body(content, en).strip()
            if meta.get("description"):
                body = meta["description"].strip() + "\n\n" + body
            if meta.get("openapi"):
                reference = api_markdown(meta["openapi"], en).strip()
                for rule in redirects:
                    reference = reference.replace(f"]({rule['source']})", f"]({rule['destination']})")
                # The English workflow specification still links to the former heading.
                reference = reference.replace("#alternative-run-a-workflow-template-directly)",
                                              "#run-a-workflow-template-directly)")
                body += "\n\n" + reference
            pages.append((path, tab["tab"], meta["title"], body.strip()))
    headings = {(path, title) for path, _, _, body in pages
                for title in re.findall(r"^### (.+)$", body, re.M)}
    return [(path, group, title, offline_links(body, headings)) for path, group, title, body in pages]


def prepare_markdown(site, pages, en, updated):
    """Produce a self-contained directory of relative links and referenced files."""
    paths = {path for path, *_ in pages}
    assets = {}
    entries = {}
    chapters = defaultdict(list)
    index = "README.md"
    for path, group, title, body in pages:
        folder = posixpath.dirname(path)

        def relative(match):
            target = match[1]
            if target in paths:
                target += ".md"
            elif re.fullmatch(r"images/[\w/.-]+\.(png|jpe?g|gif|svg|webp)|(?:en/)?api-reference/[\w-]+\.yaml", target):
                if ".." in Path(target).parts:
                    raise ValueError(target)
                if target not in assets:
                    assets[target] = (site / target).read_bytes()
            else:
                raise ValueError(f"Unresolved link from {path}: /{target}")
            return posixpath.relpath(target, folder)

        parts = FENCE.split(body)
        parts[::2] = [LINK.sub(relative, block) for block in parts[::2]]
        back = "Contents" if en else "返回目录"
        content = f"# {title}\n\n[{back}]({posixpath.relpath(index, folder)})\n\n{''.join(parts)}\n"
        entries[f"{path}.md"] = content.encode("utf-8")
        chapters[group].append(f"- [{title}]({path}.md)")
    intro = (f"# Laiye ADP documentation\n\n{updated}\n\nOpen any topic below. External sites and API calls require a network connection."
             if en else f"# 来也 ADP 使用手册\n\n{updated}\n\n点击标题查看对应文档。访问外部网站和调用 API 时需要连接相应服务。")
    contents = [intro]
    for group, links in chapters.items():
        contents += [f"## {group}", "\n".join(links)]
    entries[index] = ("\n\n".join(contents) + "\n").encode("utf-8")
    return entries, assets


def prepare_downloads(output, basename, en, formats):
    """Package only the files just built. Never include neighboring output files."""
    downloads = ROOT / "downloads"
    downloads.mkdir(exist_ok=True)
    prefix = "adp-docs-en" if en else "adp-docs-zh-cn"
    if "html" in formats:
        # A raw HTML link can show source text in the browser instead of downloading.
        with ZipFile(downloads / f"{prefix}-html.zip", "w", ZIP_DEFLATED) as out:
            out.write(output / f"{basename}.html", f"{prefix}.html")
    if "docx" in formats:
        shutil.copyfile(output / f"{basename}.docx", downloads / f"{prefix}.docx")
    if "md" in formats:
        shutil.copyfile(output / f"{basename}-Markdown.zip", downloads / f"{prefix}-markdown.zip")


def build(site, output, language, formats, redirects, downloads, timestamp):
    en = language["language"] == "en"
    updated = ("Updated " if en else "更新于 ") + timestamp
    basename = "ADP-Manual-EN" if en else "ADP-使用手册"
    pages = read_pages(site, language, redirects)
    entries, assets = prepare_markdown(site, pages, en, updated)
    print(f"{basename}: {len(pages)} pages, {len(assets)} assets", flush=True)
    if "md" in formats:
        with ZipFile(output / f"{basename}-Markdown.zip", "w", ZIP_DEFLATED) as out:
            for path, content in {**entries, **assets}.items():
                out.writestr(path, content)
    if "html" in formats:
        from offline_html import write_html
        write_html(pages, assets, en, output / f"{basename}.html", updated)
    if "docx" in formats:
        from offline_word import write_word
        write_word(pages, assets, en, output / f"{basename}.docx", updated)
    if downloads:
        prepare_downloads(output, basename, en, formats)
    return {page[0] for page in pages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/adp-readable")
    parser.add_argument("--prepare-downloads", action="store_true",
                        help="Also prepare the website files in downloads/ for the selected languages and formats.")
    parser.add_argument("--lang", choices=("cn", "en", "both"), default="both")
    parser.add_argument("--formats", nargs="+", choices=("md", "html", "docx"), default=("md", "html", "docx"))
    args = parser.parse_args()
    timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8")
    args.output.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix="adp-readable-") as tmp:
        site = Path(tmp)
        expected = SOURCE["stage"](site)
        config = json.loads((site / "docs.json").read_text(encoding="utf-8"))
        exported = set()
        for language in config["navigation"]["languages"]:
            if args.lang in ("both", language["language"]):
                exported.update(build(site, args.output, language, args.formats, config["redirects"],
                                      args.prepare_downloads, timestamp))
        if args.lang == "both" and exported != expected:
            raise ValueError(f"Missing pages: {sorted(expected - exported)}")
    print(args.output.resolve())
    if args.prepare_downloads:
        print(ROOT / "downloads")


if __name__ == "__main__":
    main()
