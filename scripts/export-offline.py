"""Export the public ADP documentation from a minimal, isolated Mintlify project."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
# Keep the server-based Mintlify export local. Public downloads use export-readable.py.
OUTPUT = ROOT / "output/mintlify-local/adp-docs-offline.zip"
SITE_FILES = ("style.css", "api-playground-required.js", "app-id-copy.js", "document-type-picker.js")
PAGE = re.compile(r"(?:en/)?(?:guide|api-reference|products|sdk|mcp|cli)/[\w/-]+")
REFERENCE = re.compile(
    r"""(?:\]\(|(?:src|href)=["']|^openapi:\s*["']?|from ["'])/([^\s"'?#)]+)""", re.M
)


def navigation_pages(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for child in node:
            yield from navigation_pages(child)
    elif not node.get("hidden"):
        for key in ("languages", "tabs", "groups", "root", "pages"):
            if key in node:
                yield from navigation_pages(node[key])


def stage(site: Path) -> set[str]:
    config = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
    languages = config["navigation"]["languages"]
    # The online-only download group must never pull a previous archive into an export.
    for language in languages:
        for tab in language["tabs"]:
            if "groups" in tab:
                tab["groups"] = [g for g in tab["groups"] if g["pages"] not in (
                    ["guide/offline"], ["en/guide/offline"],
                )]

    visible = set(navigation_pages(config["navigation"]))
    pending = {page + ".mdx" for page in visible}
    assets = set(SITE_FILES)
    for key in ("logo", "favicon"):
        assets.update(value.lstrip("/") for value in config[key].values())

    def read_source(name):
        # The static server cannot resolve online redirects in MDX or OpenAPI descriptions.
        text = (ROOT / name).read_text(encoding="utf-8")
        for rule in config["redirects"]:
            text = text.replace(f"]({rule['source']})", f"]({rule['destination']})")
        return text

    pages = set()
    while pending:
        name = pending.pop()
        if not re.fullmatch(r"snippets/[\w/-]+\.mdx", name):
            page = name.removesuffix(".mdx")
            if not PAGE.fullmatch(page):
                raise ValueError(f"Unexpected page: {name}")
            pages.add(page)
        if (site / name).exists():
            continue
        text = read_source(name)
        # External redirects return HTTP 307, which Mintlify cannot export as HTML.
        external = re.search(r'^url: "(https://[^"]+)"$', text.split("\n---", 1)[0], re.M)
        if external:
            label = "Open the online guide (internet required)" if name.startswith("en/") else "查看在线指南（需联网）"
            text = text.replace(external[0] + "\n", "", 1) + f"\n[{label}]({external[1]})\n"
        for ref in REFERENCE.findall(text):
            if PAGE.fullmatch(ref):
                pending.add(ref + ".mdx")
            elif re.fullmatch(r"snippets/[\w/-]+\.mdx", ref):
                pending.add(ref)
            elif re.fullmatch(r"(?:en/)?api-reference/[\w/-]+\.yaml|images/[\w/.-]+\.(?:png|svg|jpe?g|webp|gif)", ref):
                assets.add(ref)
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_text(text, encoding="utf-8")

    # Mintlify only renders navigation entries. Keep pages reached via in-text links usable.
    for language in languages:
        en = language["language"] == "en"
        extra = sorted(p for p in pages - visible if p.startswith("en/") == en)
        if extra:
            api = next(t for t in language["tabs"] if t["tab"] in ("API 文档", "API reference"))
            api["groups"].append({
                "group": "Related pages" if en else "相关页面", "pages": extra,
            })
    for name in assets:
        if ".." in Path(name).parts or not (ROOT / name).resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected asset: {name}")
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".yaml"):
            (site / name).write_text(read_source(name), encoding="utf-8")
        else:
            shutil.copyfile(ROOT / name, site / name)
    (site / "docs.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    print(f"Staged {len(visible)} navigation pages, {len(pages - visible)} linked pages and {len(assets)} assets.", flush=True)
    return pages


def package(archive: Path, site: Path, pages: set[str]):
    """Exclude source snippets copied to public/ and preserve the macOS launcher on Windows."""
    required = {"index.html", "serve.js", "Start Docs.bat", "Start Docs.command",
                "_mintlify/search-index.json"} | {f"{p}/index.html" for p in pages}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    pending = OUTPUT.with_suffix(".zip.tmp")
    try:
        with ZipFile(archive) as bundle, ZipFile(pending, "w", ZIP_DEFLATED) as clean:
            missing = required.difference(bundle.namelist())
            if missing:
                raise ValueError(f"Missing files: {sorted(missing)}")
            # The two versioning pages link directly to these public specifications.
            for spec in ("api-reference/adp-api.yaml", "en/api-reference/adp-api.yaml"):
                if spec not in bundle.namelist():
                    clean.write(site / spec, spec)
            for item in bundle.infolist():
                path = Path(item.filename)
                if path.suffix == ".mdx" and item.filename.startswith("snippets/"):
                    continue
                if path.is_absolute() or ".." in path.parts or path.suffix in (".zip", ".mdx"):
                    raise ValueError(f"Unexpected file: {item.filename}")
                if item.filename == "Start Docs.command":
                    item.create_system = 3
                    item.external_attr = 0o100755 << 16
                clean.writestr(item, bundle.read(item))
        pending.replace(OUTPUT)
    finally:
        pending.unlink(missing_ok=True)


def main():
    mint = shutil.which("mint")
    if not mint:
        raise SystemExit("Install the Mintlify CLI first (npm install -g mint).")
    with TemporaryDirectory(prefix="adp-offline-") as temp:
        site = Path(temp) / "site"
        archive = Path(temp) / OUTPUT.name
        pages = stage(site)
        subprocess.run([mint, "export", "--output", str(archive)], cwd=site, check=True)
        package(archive, site, pages)
        print(f"Exported {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
