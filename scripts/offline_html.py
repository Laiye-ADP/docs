"""Build a self-contained, printable HTML reader from the public Markdown pages."""
from base64 import b64encode
from html import escape
from pathlib import Path
import re
from urllib.parse import unquote, urljoin, urlsplit

from markdown_it import MarkdownIt


STYLES = """
*{box-sizing:border-box}
:root{--ink:#202636;--accent:#5146be;--line:#dedfeb;--soft:#f5f6fc}
body{color:var(--ink);font:16px/1.75 "Segoe UI","Microsoft YaHei",sans-serif;
 display:grid;grid-template-columns:290px minmax(0,1fr);max-width:1520px;margin:auto}
a{color:var(--accent);text-underline-offset:.18em}
a:hover{text-decoration:underline}
main a[href^=http]::after{content:" ↗";font-size:.82em}
aside{position:sticky;top:0;display:flex;flex-direction:column;height:100vh;
 background:#f9f9fd;border-right:1px solid var(--line)}
header{padding:24px 20px 16px;border-bottom:1px solid var(--line);flex:none}
header strong{font-size:21px;letter-spacing:-.03em}
header span{margin-left:12px;font-size:13px;color:var(--accent)}
header small{display:block;color:#596378;margin:4px 0}
input{width:100%;margin-top:8px;border:1px solid #c9cbda;border-radius:6px;
 padding:8px 10px;font:inherit;font-size:14px;background:white}
nav{overflow-y:auto;padding:0 12px 20px;scrollbar-width:thin}
nav h2{font-size:14px;padding:16px 8px 6px;margin:0}
nav a{display:block;text-decoration:none;color:#434e64;font-size:14px;line-height:1.55;
 padding:6px 10px;margin:2px 0;border-radius:5px}
nav a:hover,nav a[aria-current]{background:#ebe9fc;color:var(--accent)}
[hidden]{display:none}
main{padding:0 clamp(20px,5vw,80px);max-width:1100px;width:100%;margin:auto;min-width:0;overflow-wrap:anywhere}
article{padding:38px 0 50px}
article+article{border-top:1px solid var(--line)}
article>div:first-child{display:flex;justify-content:space-between;color:var(--accent);font-size:14px}
h1,h2,h3,h4,h5,h6{line-height:1.35;margin:1.45em 0 .5em;scroll-margin-top:16px}
h1{font-size:2em;letter-spacing:-.02em;margin:.35em 0 .6em}
h2{font-size:1.42em}h3{font-size:1.17em}h4,h5,h6{font-size:1em}
p{margin:.7em 0 1em}ul,ol{padding-left:1.6em}li{margin:.3em 0}
blockquote{margin:1em 0;border-left:3px solid #aba6ed;padding:2px 18px;background:var(--soft)}
hr{border:none;border-top:1px solid var(--line)}
img{display:block;max-width:100%;height:auto;margin:1.4em auto;border:1px solid var(--line)}
.table{overflow-x:auto;margin:1em 0 1.4em}
table{width:100%;border-collapse:collapse;font-size:.92em;line-height:1.6}
td,th{text-align:left;vertical-align:top;padding:9px 12px;min-width:6em;border:1px solid var(--line)}
th{background:#eef0fa}tr:nth-child(even){background:#fafbfe}
code{font:.91em/1.6 Consolas,monospace;background:#eff0f6;padding:2px 4px;border-radius:4px}
pre{background:#f6f7fb;border:1px solid var(--line);border-radius:7px;padding:14px 16px;
 white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}
pre code{background:none;padding:0}
button{font-family:inherit;font-size:13px;cursor:pointer;border:1px solid var(--line);
 border-radius:5px;color:var(--accent);background:white;float:right;margin:0 0 6px 10px;padding:4px 9px}
button:hover{background:#eeecff}
@media(max-width:820px){
 body{display:block}aside{position:static;height:auto;border:none}header{padding:12px 20px}
 nav{max-height:32vh;border-bottom:1px solid var(--line)}
 main{padding:0 20px}article{padding:24px 0}h1{font-size:1.6em}pre{padding:12px}
}
@media print{
 body{display:block;font-size:10pt;color:black}
 main{max-width:none;padding:0}aside,button,article>div:first-child a{display:none}
 article{padding:0}article+article{break-before:page;border:none}
 h1,h2,h3,h4,h5,h6{break-after:avoid}tr,img{break-inside:avoid}
 .table{overflow:visible}td,th{min-width:0;padding:4px}a{color:inherit}
}
"""

# Reading, links, printing and browser Find all work with scripting disabled.
CONTROLS = """
const input=document.querySelector('input'), nav=document.querySelector('nav');
input.hidden=false;
input.oninput=()=>{
  const query=input.value.trim().toLowerCase();
  for (const group of nav.children) {
    const links=Array.from(group.querySelectorAll('a'));
    for(const a of links) a.hidden=!a.textContent.toLowerCase().includes(query);
    group.hidden=links.every(a=>a.hidden);
  }
};
let selected;
function highlight(){
  const current=document.elementFromPoint(innerWidth*.6,innerHeight*.18)?.closest('article');
  if(!current || selected?.hash==='#'+current.id) return;
  selected?.removeAttribute('aria-current');
  selected=nav.querySelector('a[href="#'+current.id+'"]');
  selected.setAttribute('aria-current','location');
  if(!input.value && innerWidth>820){
    const link=selected.getBoundingClientRect(), frame=nav.getBoundingClientRect();
    if(link.top<frame.top || link.bottom>frame.bottom)
      nav.scrollTop+=link.top-frame.top-frame.height/2;
  }
}
window.addEventListener('scroll',highlight,{passive:true});
window.addEventListener('load',highlight);
if(navigator.clipboard) for(const code of document.querySelectorAll('pre>code')){
  const button=document.createElement('button'), en=document.documentElement.lang==='en';
  const label=en?'Copy':'复制';
  button.textContent=label;
  button.onclick=async()=>{
    try{await navigator.clipboard.writeText(code.textContent);button.textContent=en?'Copied':'已复制'}
    catch{button.textContent=en?'Select and copy manually':'请选中文本复制'}
    setTimeout(()=>button.textContent=label,1600);
  };
  code.before(button);
}
"""


def _slug(text):
    # Match both the punctuation and spacing variants used by existing section links.
    return re.sub(r"[\W_]+", "", text.casefold())


def write_html(pages, assets: dict[str, bytes], en: bool, destination: Path, updated: str):
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    md.renderer.rules["table_open"] = lambda *_: '<div class="table"><table>\n'
    md.renderer.rules["table_close"] = lambda *_: '</table></div>\n'
    render_text = md.renderer.rules["text"]
    md.renderer.rules["text"] = lambda *args: re.sub(r"&lt;br\s*/?&gt;", "<br>", render_text(*args))

    # Scope heading IDs to the page so repeated titles and fragment links stay unambiguous.
    entries, targets = [], {}
    for number, (path, group, title, body) in enumerate(pages, 1):
        key = f"p{number}"
        targets[path, ""] = key
        tokens = md.parse(body)
        for i, token in enumerate(tokens):
            if token.type == "heading_open":
                anchor = f"{key}-s{i}"
                token.attrSet("id", anchor)
                targets.setdefault((path, _slug(tokens[i + 1].content)), anchor)
            elif token.type == "inline" and (alias := re.fullmatch(r'<a id="([^"]+)"></a>', token.content)):
                # Preserve legacy section targets without enabling arbitrary HTML in Markdown.
                anchor = f"{key}-s{i}"
                targets[path, _slug(alias[1])] = anchor
                tokens[i - 1].attrSet("id", anchor)
                token.children = []
        entries.append((path, key, escape(group), escape(title), tokens))

    def resolve(token, source):
        image = token.type == "image"
        attr = "src" if image else "href"
        url = urlsplit(urljoin("https://adp-doc.laiye.com/" + source, token.attrGet(attr)))
        name = unquote(url.path).strip("/")
        if url.hostname != "adp-doc.laiye.com":
            if image:
                raise ValueError(f"External image in {source}: {name}")
            token.attrSet("rel", "noreferrer")
            return
        if name in assets:
            mime = "application/octet-stream"
            if image:
                suffix = Path(name).suffix.lower()
                mime = {".jpg": "image/jpeg", ".svg": "image/svg+xml"}.get(suffix, "image/" + suffix[1:])
            else:
                token.attrSet("download", Path(name).name)
            token.attrSet(attr, f"data:{mime};base64," + b64encode(assets[name]).decode("ascii"))
            return
        if image:
            raise ValueError(f"Missing image in {source}: {name}")
        path = re.sub(r"\.mdx?$", "", name)
        if (path, "") not in targets:
            path = ("en/" if en else "") + path.removeprefix("en/")
        if (path, "") in targets:
            section = _slug(unquote(url.fragment))
            token.attrSet(attr, "#" + targets.get((path, section), targets[path, ""]))
        else:
            token.attrSet(attr, url.geturl())

    toc, content = [], []
    last = None
    back = "Contents" if en else "返回目录"
    for path, key, group, title, tokens in entries:
        for token in tokens:
            for child in token.children or []:
                if child.type in ("link_open", "image"):
                    resolve(child, path)
        if group != last:
            if last is not None:
                toc.append("</section>")
            toc.append(f"<section><h2>{group}</h2>")
            last = group
        toc.append(f'<a href="#{key}">{title}</a>')
        content.append(f'<article id="{key}"><div>{group}<a href="#top">{back}</a></div>'
                       f'<h1>{title}</h1>{md.renderer.render(tokens, md.options, {})}</article>')
    toc.append("</section>")
    label = "Offline documentation" if en else "离线文档"
    search = "Filter titles" if en else "筛选目录标题"
    hint = "Find text with Ctrl+F or ⌘F" if en else "按 Ctrl+F 或 ⌘F 搜索全文"
    destination.write_text(f"""<!doctype html>
<html lang="{'en' if en else 'zh-CN'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laiye ADP {label}</title><style>{STYLES}</style></head>
<body id="top"><aside><header><strong>Laiye ADP</strong><span>{label}</span>
<small>{escape(updated)}</small>
<small>{hint}</small><input hidden type="search" placeholder="{search}" aria-label="{search}">
</header><nav>{"".join(toc)}</nav></aside>
<main>{"".join(content)}</main><script>{CONTROLS}</script></body></html>
""", encoding="utf-8")
