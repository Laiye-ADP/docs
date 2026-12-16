"""Check both editions before release and print their shared update time."""
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from lxml import etree, html


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "downloads"
LATEST = "https://github.com/Laiye-ADP/docs/releases/latest/download/"


def check_edition(lang):
    en = lang == "en"
    prefix = f"adp-docs-{lang}"
    webpage, word, markdown = (prefix + suffix for suffix in ("-html.zip", ".docx", "-markdown.zip"))
    page = ROOT / ("en/guide/offline.mdx" if en else "guide/offline.mdx")
    links = re.findall(r'<Card\b[^>]*\bhref="([^"]+)"', page.read_text(encoding="utf-8"))
    if sorted(links) != sorted(LATEST + name for name in (webpage, word, markdown)):
        raise ValueError(f"Check the three download links in {page}")

    with ZipFile(DOWNLOADS / markdown) as archive:
        index = archive.read("README.md").decode("utf-8")
        topics = set(archive.namelist()) - {"README.md"}
        pages = {name for name in topics if name.endswith(".md")}
        if not pages or pages != set(re.findall(r"\]\(([^)]+\.md)\)", index)):
            raise ValueError(f"Incomplete table of contents in {markdown}")
        if archive.testzip() or any(Path(name).suffix not in {
            ".md", ".yaml", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"
        } for name in topics):
            raise ValueError(f"Corrupt or unexpected files in {markdown}")
    stamp = re.fullmatch(r"(?:Updated|更新于) (\d{4}-\d\d-\d\d \d\d:\d\d UTC\+8)", index.splitlines()[2])
    if not stamp or not stamp[0].startswith("Updated " if en else "更新于 "):
        raise ValueError(f"Missing update time in {markdown}")

    with ZipFile(DOWNLOADS / webpage) as archive:
        if archive.namelist() != [prefix + ".html"]:
            raise ValueError(f"Expected a single HTML file in {webpage}")
        doc = html.fromstring(archive.read(prefix + ".html").decode("utf-8"))
        if stamp[0] not in doc.xpath("//header/small/text()") or len(doc.xpath("//article")) != len(pages):
            raise ValueError(f"Update time or topic count mismatch in {webpage}")
        if doc.xpath('//img[not(starts-with(@src, "data:"))] | //script[@src] | //link[@href]'):
            raise ValueError(f"Non-embedded assets in {webpage}")

    with ZipFile(DOWNLOADS / word) as archive:
        doc = etree.fromstring(archive.read("word/document.xml"))
        bookmarks = doc.xpath('//w:bookmarkStart[starts-with(@w:name, "topic")]', namespaces=doc.nsmap)
        if archive.testzip() or stamp[0] not in doc.xpath("//w:t/text()", namespaces=doc.nsmap) or len(bookmarks) != len(pages):
            raise ValueError(f"Corrupt file, update time or topic count mismatch in {word}")
    print(f"{lang}: verified {len(pages)} topics in all three formats", file=sys.stderr)
    return stamp[1]


if __name__ == "__main__":
    updated = check_edition("zh-cn")
    if check_edition("en") != updated:
        raise ValueError("Chinese and English editions have different update times")
    print(updated)
