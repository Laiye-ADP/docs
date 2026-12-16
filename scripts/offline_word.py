"""Write an editable Word handbook with a clickable contents page and native tables."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from io import BytesIO
import re
from unicodedata import east_asian_width
from urllib.parse import unquote

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor
from lxml import html
from markdown_it import MarkdownIt


def element(tag, **attrs):
    e = OxmlElement("w:" + tag)
    for key, value in attrs.items():
        e.set(qn("w:" + key), str(value))
    return e


def set_style(doc, name, size, before=0, after=6):
    style = doc.styles[name]
    style.font.name = "Times New Roman"
    fonts = style.element.get_or_add_rPr().rFonts
    for key in list(fonts.attrib):
        if key.lower().endswith("theme"):
            del fonts.attrib[key]
    fonts.set(qn("w:eastAsia"), "宋体")
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor.from_string("000000")
    fmt = style.paragraph_format
    fmt.space_before, fmt.space_after = Pt(before), Pt(after)
    fmt.line_spacing = 1.1
    props = style.element.get_or_add_pPr()
    for border in props.findall(qn("w:pBdr")):
        props.remove(border)
    if name == "Code sample":
        props.append(element("wordWrap", val="0"))
    if name == "Table text":
        fmt.space_before = Pt(3)


def new_document(label):
    doc = Document()
    doc.core_properties.title = label
    doc.core_properties.author = "Laiye ADP"
    doc.core_properties.comments = ""
    doc.core_properties.created = doc.core_properties.modified = datetime.now(timezone.utc)
    # Drop the blank template's thumbnail and placeholder word/page counts.
    rels = doc.part.package.rels
    for key, rel in list(rels.items()):
        if rel.reltype in (RT.EXTENDED_PROPERTIES, RT.THUMBNAIL):
            del rels[key]
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
    set_style(doc, "Normal", 12)
    set_style(doc, "Title", 19, after=10)
    doc.styles["Title"].font.bold = True
    for level, size in enumerate([15, 14, 13, 12, 12, 12], 1):
        set_style(doc, f"Heading {level}", size, before=12)
        doc.styles[f"Heading {level}"].font.bold = True
        doc.styles[f"Heading {level}"].font.italic = False
    for style in ("List Bullet", "List Number"):
        set_style(doc, style, 12, after=3)
    for name, size in (("Code sample", 10), ("Table text", 10.5), ("Contents entry", 11)):
        doc.styles.add_style(name, 1).base_style = doc.styles["Normal"]
        set_style(doc, name, size, after=3)
    doc.styles["Code sample"].paragraph_format.left_indent = Pt(10)
    doc.styles["Code sample"].paragraph_format.widow_control = False
    foot = sec.footer.paragraphs[0]
    foot.alignment = 1
    foot.add_run()._r.append(element("fldChar", fldCharType="begin"))
    foot.add_run()._r.append(element("instrText"))
    foot.runs[-1]._r[-1].text = " PAGE "
    foot.add_run()._r.append(element("fldChar", fldCharType="end"))
    return doc


def anchor_key(s):
    return re.sub(r"[\W_]+", "", unquote(s).lower())


def bookmark(p, name, number):
    p._p.append(element("bookmarkStart", id=number, name=name))
    p._p.append(element("bookmarkEnd", id=number))


def link(p, label, target):
    if target.startswith("#"):
        dest = element("hyperlink", anchor=target[1:])
    else:
        dest = element("hyperlink")
        dest.set(qn("r:id"), p.part.relate_to(target, RT.HYPERLINK, is_external=True))
    run = p.add_run(label)
    run.font.color.rgb = RGBColor.from_string("204C78")
    run.underline = True
    dest.append(run._r)
    p._p.append(dest)


def widths(rows):
    # Size columns by their content, keeping space for labels and long parameters.
    def length(text):
        return sum(2 if east_asian_width(c) in "FW" else 1 for c in text)
    sizes = []
    for column in zip(*rows):
        lengths = sorted(length(c.text_content()) for c in column)
        typical = lengths[int(.85 * len(lengths))]
        sizes.append(max(9, min(60, typical), min(24, max(lengths))))
    return [Inches(6.5 * (0.22 / len(sizes) + 0.78 * s / sum(sizes))) for s in sizes]


def write_word(pages, assets, en, destination, updated):
    title = "Laiye ADP user manual" if en else "来也 ADP 使用手册"
    doc = new_document(title)
    parser = MarkdownIt("commonmark").enable(["table", "strikethrough"])
    cell_style = doc.styles["Table text"].style_id
    sections = defaultdict(list)
    targets = {}
    bookmarks = {}
    for i, (path, group, label, body) in enumerate(pages, 1):
        tree = html.fragment_fromstring(parser.render(body), create_parent=True)
        sections[group].append((i, path, label, tree))
        targets[path, ""] = f"topic{i}"
        for j, h in enumerate(tree.xpath(".//h1|.//h2|.//h3|.//h4|.//h5|.//h6|.//a[@id]"), 1):
            key = anchor_key(h.get("id", h.text_content()))
            if key and (path, key) not in targets:
                name = f"part{i}_{j}"
                targets[path, key] = name
                bookmarks[h] = (name, i * 1000 + j)

    def inline(p, node, bold=False, italic=False):
        def add(text):
            if text:
                r = p.add_run(text.replace("\n", " "))
                if bold:
                    r.bold = True
                if italic:
                    r.italic = True
        add(node.text)
        for c in node:
            if c.tag == "a" and c.get("href"):
                href = c.get("href")
                if href.startswith(("/", "#")):
                    dest, _, frag = href.partition("#")
                    dest = dest.lstrip("/") or path
                    local = targets.get((dest, anchor_key(frag))) or targets.get((dest, ""))
                    href = "#" + local if local else "https://adp-doc.laiye.com/" + dest
                link(p, c.text_content(), href)
            elif c.tag == "img":
                shape = p.add_run().add_picture(BytesIO(assets[c.get("src").lstrip("/")]), width=Inches(6.35))
                shape._inline.docPr.set("descr", c.get("alt", ""))
                if shape.height > Inches(7):
                    shape.width = int(shape.width * Inches(7) / shape.height)
                    shape.height = Inches(7)
                p.alignment = 1
            elif c.tag == "br":
                p.add_run().add_break()
            elif c.tag == "code":
                r = p.add_run(c.text_content())
                r.font.color.rgb = RGBColor.from_string("1F425B")
                if bold:
                    r.bold = True
            elif c.tag not in ("ol", "ul", "pre", "table"):
                inline(p, c, bold or c.tag in ("b", "strong"), italic or c.tag in ("em", "i"))
            add(c.tail)

    def table(block):
        rows = block.xpath("./thead/tr|./tbody/tr|./tr")
        if not rows:
            return
        sizes = widths(rows)
        tab = doc.add_table(rows=0, cols=len(sizes))
        tab.autofit = False
        edges = element("tblBorders")
        for side in ("top", "bottom", "left", "right", "insideH", "insideV"):
            edges.append(element(side, val="single", sz=5, color="D9D9D9"))
        tab._tbl.tblPr.append(edges)
        for col, size in zip(tab.columns, sizes):
            col.width = size
        for i, source in enumerate(rows):
            row = tab.add_row()
            if i == 0:
                row._tr.get_or_add_trPr().append(element("tblHeader"))
            if len(source.text_content()) < 500:
                row._tr.get_or_add_trPr().append(element("cantSplit"))
            for cell, content in zip(row.cells, source, strict=True):
                p = cell.paragraphs[0]
                p._p.style = cell_style
                # Allow long parameter names to wrap without splitting ordinary English words.
                if re.search(r"[A-Za-z0-9_./-]{18,}", content.text_content()):
                    p._p.get_or_add_pPr().append(element("wordWrap", val="0"))
                if i == 0:
                    cell._tc.get_or_add_tcPr().append(element("shd", fill="E4EBF2"))
                    p.paragraph_format.keep_with_next = True
                inline(p, content, bold=(i == 0))

    def blocks(nodes, depth=0):
        for node in nodes:
            tag = node.tag
            if tag == "table":
                table(node)
            elif tag == "pre":
                p = doc.add_paragraph(node.text_content().rstrip("\n"), "Code sample")
                p.paragraph_format.keep_together = len(p.text) < 340 and p.text.count("\n") < 9
            elif tag in ("ul", "ol"):
                for i, item in enumerate(node):
                    p = doc.add_paragraph(style="List Number" if tag == "ol" else "List Bullet")
                    if depth:
                        p.paragraph_format.left_indent = Inches(.5 + .22 * depth)
                    if tag == "ol":
                        if i == 0:
                            nums = doc.part.numbering_part.element
                            num_id = nums.add_num(7).numId
                            nums.num_having_numId(num_id).add_lvlOverride(ilvl=0).add_startOverride(int(node.get("start", 1)))
                        p._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = num_id
                    inline(p, item)
                    blocks(item.xpath("./ul|./ol|./pre|./table"), depth+1)
            elif tag == "blockquote":
                blocks(node, depth + 1)
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                p = doc.add_heading(level=min(6, int(tag[1]) + 1))
                if node in bookmarks:
                    bookmark(p, *bookmarks[node])
                inline(p, node)
            elif tag == "p" and not node.text_content().strip() and node.find("img") is None:
                for a in node.xpath("./a[@id]"):
                    if a in bookmarks:
                        bookmark(doc.paragraphs[-1], *bookmarks[a])
            elif node in bookmarks:
                bookmark(doc.paragraphs[-1], *bookmarks[node])
            elif tag != "hr":
                p = doc.add_paragraph()
                if depth:
                    p.paragraph_format.left_indent = Pt(14 * depth)
                if len(node) == 1 and node[0].tag == "strong" and not node[0].tail:
                    p.paragraph_format.keep_with_next = True
                    p.paragraph_format.space_before = Pt(6)
                inline(p, node)

    doc.add_paragraph(title, "Title")
    doc.add_paragraph(updated)
    doc.add_paragraph("Select a chapter or use the navigation pane to browse topics. External sites and API calls require a connection."
                      if en else "点击章节标题进入对应目录，也可在 Word 的导航窗格中查找主题。访问外部网站和调用 API 时需要连接相应服务。")
    for k, (group, topics) in enumerate(sections.items(), 1):
        p = doc.add_paragraph()
        link(p, f"{k}  {group}", f"#chapter{k}")
        p.add_run(f"    {len(topics)} topics" if en else f"    {len(topics)} 篇")
    for k, (group, topics) in enumerate(sections.items(), 1):
        heading = doc.add_heading(f"{k}  {group}", 1)
        heading.paragraph_format.page_break_before = True
        bookmark(heading, f"chapter{k}", 500 + k)
        for i, path, label, _ in topics:
            link(doc.add_paragraph(style="Contents entry"), label, "#"+targets[path, ""])
        for i, path, label, tree in topics:
            p = doc.add_heading(level=2)
            if i == topics[0][0]:
                p.paragraph_format.page_break_before = True
            bookmark(p, targets[path, ""], i)
            p.add_run(label)
            blocks(tree)
    doc.save(destination)
