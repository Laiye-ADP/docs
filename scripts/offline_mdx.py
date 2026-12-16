"""Flatten the MDX components used by the ADP guides, without evaluating JSX."""
from pathlib import Path
import re


SNIPPETS = Path(__file__).resolve().parents[1] / "snippets" / "mcp"
WRAPPER = re.compile(
    r"</?(?:AccordionGroup|CardGroup|CodeGroup|Columns|Frame|Steps|Tabs|div|span|"
    r"Info|Note|Warning|Card)(?:\s[^>]*)?>"
)
APP_ID = re.compile(r'<span className="app-id-value"><code>([^<]+)</code><button\b.*?</button></span>')

# The selectors on the site become headings followed by all their field tables.
SELECTOR_HINTS = {
    "选择卡证类型查看对应字段，可输入名称搜索。",
    "选择票据类型查看对应字段，可输入中文名称或英文标识搜索。",
    "切换模式，查看对应的预定义抽取字段。",
    "Select a document type to see its fields. Type part of its name to filter the list.",
    "Select a bill type to see its fields. Search by name or type ID.",
    "Select a mode to see its fields.",
}


def convert_body(text: str, en: bool) -> str:
    """Convert a public MDX body to Markdown, retaining root-relative links."""
    output = []
    depth = step = 0
    fence_indent = None

    def separate():
        if output and output[-1]:
            output.append("")

    def block(value):
        separate()
        output.extend([value, ""])

    for raw in text.splitlines():
        line = raw.strip()
        # Remove only the component indentation, preserving whitespace inside examples.
        if fence_indent is not None:
            output.append(raw.removeprefix(fence_indent))
            if line == "```":
                fence_indent = None
                separate()
            continue
        if line.startswith("```"):
            fence_indent = raw[:raw.index("```")]
            language, _, caption = line.partition(" ")
            if caption:
                block(f"**{caption}**")
            separate()
            output.append(language)
        elif not line or line in SELECTOR_HINTS or re.fullmatch(r"\{/\*.*\*/\}", line):
            separate()
        elif re.fullmatch(r'import McpClients from "/snippets/mcp/clients-(zh|en)\.mdx";', line):
            continue
        elif line == "<McpClients />":
            name = "clients-en.mdx" if en else "clients-zh.mdx"
            block(convert_body((SNIPPETS / name).read_text(encoding="utf-8"), en))
        elif panel := re.fullmatch(r'<div [^>]*data-document-type="([^"]+)"[^>]*>', line):
            block(f"### {panel[1]}")
        elif section := re.fullmatch(r'<(Accordion|Step|Tab) title="([^"]+)"[^>]*>', line):
            depth += 1
            title = section[2]
            if section[1] == "Step":
                step += 1
                title = f"{step}. {title}"
            block(f"{'#' * (2 + depth)} {title}")
        elif line in ("</Accordion>", "</Step>", "</Tab>"):
            depth -= 1
            separate()
        elif card := re.fullmatch(r"<Card ([^>]+)>(?:(.*)</Card>)?", line):
            props = dict(re.findall(r'(\w+)="([^"]*)"', card[1]))
            title = props["title"]
            label = f"[{title}]({props['href']})" if "href" in props else f"**{title}**"
            if card[2]:
                output.append(f"- {label} {card[2]}")
            else:
                block(label)
        elif notice := re.fullmatch(r"<(Info|Note|Warning)>", line):
            labels = {"Info": "说明", "Note": "提示", "Warning": "注意"}
            block(f"**{notice[1] if en else labels[notice[1]]}**")
        elif anchor := re.fullmatch(r'<span id="([^"]+)"\s*/>', line):
            block(f'<a id="{anchor[1]}"></a>')
        elif WRAPPER.fullmatch(line):
            if line == "<Steps>":
                step = 0
            separate()
        else:
            # Preserve Markdown list nesting outside the MDX containers.
            body = raw if not depth and re.match(r"\s+(?:[-*+]|\d+\.) ", raw) else raw.lstrip()
            body = APP_ID.sub(r"`\1`", body)
            body = body.replace("点击 ID 旁的复制图标即可复制完整内容。", "")
            body = body.replace("Select the copy icon next to an ID to copy the full value. ", "")
            output.append(body)

    if fence_indent is not None or depth:
        raise ValueError("Unclosed code block or MDX section")
    return "\n".join(output).strip()
