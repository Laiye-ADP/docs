"""Generate standalone bilingual agent guides and the complete navigation index.

Run with --check in CI. Only public, checked-in documentation is read.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re

import yaml

from agent_guide_examples import intro
from agent_guide_reference import compact_reference

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"
SITE = "https://adp-doc.laiye.com"
FILES = {
    "main": "adp-api.yaml",
    "domestic": "preset-domestic-bills.yaml",
    "cards": "preset-cards.yaml",
    "orders": "preset-purchase-orders.yaml",
    "overseas": "preset-overseas-documents.yaml",
}


@lru_cache(maxsize=2)
def load_specs(en: bool) -> dict:
    directory = ROOT / ("en/api-reference" if en else "api-reference")
    return {name: yaml.safe_load((directory / filename).read_text(encoding="utf-8"))
            for name, filename in FILES.items()}


def smoke_payload(en: bool = False) -> dict:
    example = load_specs(en)["main"]["components"]["examples"]["DocumentRecognitionFileUrl"]["value"]
    return {"app_id": example["app_id"], "file_url": SAMPLE}


def preset_catalog(en: bool) -> list[dict]:
    specs = load_specs(en)
    directory = ROOT / ("en/api-reference" if en else "api-reference")
    labels = ("Domestic bills", "Purchase orders", "Document parsing") if en else ("国内通用票据", "采购订单", "文档解析")
    result = []
    for namespace, label in zip(("domestic", "orders"), labels):
        examples = specs[namespace]["components"]["examples"]
        app_id = next(value["value"]["app_id"] for value in examples.values()
                      if isinstance(value.get("value"), dict) and "app_id" in value["value"])
        result.append({"label": label, "app_id": app_id, "mode": "preset" if en else "内置"})
    market = directory / "template-market.mdx"
    market_text = market.read_text(encoding="utf-8")

    def template_rows(slug: str) -> list[tuple[str, str]]:
        url = ("/en" if en else "") + "/guide/extraction/" + slug
        matches = re.findall(
            rf"^\|[ \t]*(\[[^\]|\n]+\])\({url}(?:#[^)\n]+)?\)[ \t]*\|"
            r"[^|\n]*\|[^|\n]*?<code>(ootb_[\w-]+)</code>",
            market_text, re.MULTILINE,
        )
        return [(f"{label}({url})", app_id) for label, app_id in matches]

    delivery_rows = template_rows("delivery-notes")
    if len(delivery_rows) != 1:
        raise ValueError(f"{market}: expected one linked delivery note template")
    label, app_id = delivery_rows[0]
    result.append({"label": label, "app_id": app_id, "mode": "preset" if en else "内置"})
    result.append({"label": labels[2], "app_id": smoke_payload(en)["app_id"], "mode": "preset" if en else "内置"})
    extract = specs["main"]["components"]["requestBodies"]["DocumentExtractRequest"]
    receiving = extract["content"]["application/json"]["examples"]["receivingNote"]["value"]
    receiving_url = ("/en" if en else "") + "/guide/extraction/receiving-notes"
    receiving_label = "Goods receipt notes" if en else "收货单"
    result.append({"label": f"[{receiving_label}]({receiving_url})",
                   "app_id": receiving["app_id"], "mode": "preset" if en else "内置"})
    overseas_rows = template_rows("overseas-invoices")
    if len({app_id for _, app_id in overseas_rows}) < 2:
        raise ValueError(f"{market}: missing overseas invoice modes")
    for label, app_id in overseas_rows:
        result.append({"label": label, "app_id": app_id, "mode": "preset" if en else "内置"})
    cards = specs["cards"]["components"]["schemas"]["CardAppId"]
    english_card_names = {
        "银行卡": "Bank card", "港澳通行证": "Exit-entry permit for Hong Kong and Macao",
        "组织机构代码证": "Organization code certificate", "身份证": "ID card",
        "户口本": "Household register", "护照-中国": "Chinese passport",
        "行驶证": "Vehicle license", "开户许可证": "Account opening permit",
        "驾驶证": "Driver license", "营业执照": "Business license",
        "车辆合格证": "Vehicle certificate of conformity",
    }
    for label, app_id in zip(cards["x-enumNames"], cards["enum"], strict=True):
        if en:
            label = english_card_names.get(label, label)
        result.append({"label": label, "app_id": app_id, "mode": "preset" if en else "内置"})
    return result


def generate(en: bool) -> str:
    lines = intro(en, SAMPLE, smoke_payload(en), preset_catalog(en))
    lines += compact_reference(en, load_specs(en))
    # Keep the core guide readable in one load instead of dumping every model.
    return "\n".join(lines)


def navigation_pages(node: object):
    if isinstance(node, list):
        for item in node:
            yield from navigation_pages(item)
    elif isinstance(node, dict):
        if node.get("hidden"):
            return
        if isinstance(node.get("root"), str):
            yield node["root"]
        for key in ("languages", "pages", "groups", "tabs", "anchors", "dropdowns", "products", "versions"):
            if key in node:
                yield from navigation_pages(node[key])
    elif isinstance(node, str) and not re.match(r"(?:https?://|[A-Z]+ )", node):
        yield node.strip("/")


def build_llms_index(page_contents: dict[str, str] | None = None) -> str:
    """Custom index overrides Mintlify's auto index, so retain the full nav."""
    config = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
    pages = list(dict.fromkeys(navigation_pages(config["navigation"])))
    guides = ["api-reference/agent-guide", "en/api-reference/agent-guide"]
    # Agent-only references stay in the index even when omitted from the UI sidebar.
    lines = ["# Laiye ADP documentation", "",
             "> Public documentation index. Start with one standalone agent guide for routing, executable examples, and the core request/response reference.", "",
             "## Standalone agent guides", ""]
    for page in guides + [page for page in pages if page not in guides]:
        if page not in guides and "## Documentation" not in lines:
            lines += ["", "## Documentation", ""]
        candidates = [ROOT / (page + extension) for extension in (".mdx", ".md")]
        if page_contents is not None and page in page_contents:
            text = page_contents[page]
        else:
            source = next((candidate for candidate in candidates if candidate.is_file()), None)
            if source is None:
                raise ValueError(f"Missing navigation source: {page}")
            text = source.read_text(encoding="utf-8")
        match = re.match(r"\A---\s*\n(.*?)\n---", text, re.DOTALL)
        metadata = yaml.safe_load(match.group(1)) if match else {}
        title = str((metadata or {}).get("title", page)).replace("[", "(").replace("]", ")")
        description = str((metadata or {}).get("description", "")).replace("\n", " ")
        lines.append(f"- [{title}]({SITE}/{page}.md)" + (f": {description}" if description else ""))
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = {ROOT / ("en/api-reference/agent-guide.md" if en else "api-reference/agent-guide.md"): generate(en)
               for en in (False, True)}
    generated_pages = {destination.relative_to(ROOT).as_posix().removesuffix(".md"): content
                       for destination, content in outputs.items()}
    outputs[ROOT / "llms.txt"] = build_llms_index(generated_pages)
    stale = []
    for destination, content in outputs.items():
        if args.check:
            if not destination.exists() or destination.read_text(encoding="utf-8") != content:
                stale.append(str(destination.relative_to(ROOT)))
        else:
            destination.write_text(content, encoding="utf-8", newline="\n")
            print(f"Generated {destination.relative_to(ROOT)} ({len(content.splitlines())} lines, {len(content.encode('utf-8'))} bytes)")
    if stale:
        print("Stale agent references: " + ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
