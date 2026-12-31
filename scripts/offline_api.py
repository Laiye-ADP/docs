"""Add readable endpoint details to the Markdown version of public API pages."""
from __future__ import annotations

from functools import cache
import json
from pathlib import Path
import re

import yaml

from agent_guide_reference import _fields, _resolve
from openapi_utils import success_status


ROOT = Path(__file__).resolve().parents[1]


@cache
def _spec(name: str) -> dict:
    if not re.fullmatch(r"/?(?:en/)?api-reference/[\w-]+\.yaml", name):
        raise ValueError(f"Expected a local public OpenAPI specification: {name}")
    return yaml.safe_load((ROOT / name.lstrip("/")).read_text(encoding="utf-8"))


def _table(headers, rows):
    def line(values):
        cells = (" ".join(value.split()).replace("|", r"\|") or "—" for value in values)
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(headers), line(["---"] * len(headers)), *map(line, rows)])


def _types(spec, schema):
    node = _resolve(spec, schema)
    kind = node.get("type")
    if node.get("format") == "binary":
        yield "binary"
    elif kind:
        yield from kind if isinstance(kind, list) else [kind]
    elif "enum" in node:
        types = {str: "string", int: "integer", float: "number", bool: "boolean", type(None): "null"}
        yield from (types.get(type(value), "any") for value in node["enum"])
    elif "properties" in node:
        yield "object"
    else:
        for key in ("anyOf", "oneOf", "allOf"):
            for child in node.get(key, []):
                yield from _types(spec, child)


def _field(spec, schemas, required, en):
    # An alternative can constrain a field already defined on the parent schema.
    # Keep each distinct description, but never infer a global default from a variant.
    nodes = [_resolve(spec, schema) for schema in schemas]
    kinds = dict.fromkeys(kind for node in nodes for kind in _types(spec, node))
    notes = []
    if required:
        notes.append("**Required**" if en else "**必填**")
    notes.extend(dict.fromkeys(node["description"].strip() for node in nodes if node.get("description")))
    options = list(dict.fromkeys(
        json.dumps(value, ensure_ascii=False)
        for node in nodes
        for value in ([node["const"]] if "const" in node else node.get("enum", []))
    ))
    if options and not all(value.strip('"') in " ".join(notes) for value in options):
        notes.append(("Values " if en else "可选值 ") + ", ".join(f"`{v}`" for v in options))
    if all("default" in node for node in nodes) and len(options) != 1:
        defaults = {json.dumps(node["default"], ensure_ascii=False) for node in nodes}
        if len(defaults) == 1:
            notes.append(("Default " if en else "默认值 ") + f"`{defaults.pop()}`")
    return " / ".join(kinds) or "any", " ".join(notes)


def _choices(spec, node, en):
    """Describe conditional requirements separately from unconditional ones."""
    for part in node.get("allOf", []):
        yield from _choices(spec, _resolve(spec, part), en)
    if "if" in node and "else" in node and node.get("then", True) in (True, {}):
        yield from _choices(spec, {"anyOf": [node["if"], node["else"]]}, en)
    for key in ("anyOf", "oneOf"):
        # The invoice verification description already contains its full matrix.
        if key not in node or "discriminator" in node:
            continue
        branches = [_resolve(spec, ref) for ref in node[key]]
        groups = [branch.get("required", []) for branch in branches]
        if not all(groups) or all(fields == groups[0] for fields in groups):
            continue
        prompt = ("Use exactly one group" if en else "以下参数组合须选一组") if key == "oneOf" else (
            "Use at least one group" if en else "以下参数组合至少选一组"
        )
        choices = []
        for branch, fields in zip(branches, groups):
            title = branch.get("title")
            names = ", ".join(f"`{k}`" for k in fields)
            choices.append(f"- {title} ({names})" if title else f"- {names}")
        yield prompt + "\n\n" + "\n".join(choices)


def _field_tables(spec, schema, en, *, request, depth=3, path=""):
    """Render child objects separately so field names fit in printed tables."""
    node = _resolve(spec, schema)
    fields, required = _fields(spec, node)
    if not fields:
        return
    if path:
        yield f"**`{path}`**"
    if request:
        yield from _choices(spec, node, en)
    headers = ("Field", "Type", "Description") if en else ("字段", "类型", "说明")
    rows = []
    children = []
    for name, variants in fields.items():
        kind, note = _field(spec, variants, request and name in required, en)
        rows.append((f"`{name}`", kind, note))
        if depth > 1:
            options = []
            prefix = f"{path}.{name}" if path else name
            for variant in variants:
                obj = _resolve(spec, variant)
                if "items" in obj:
                    obj = obj["items"]
                    prefix = prefix.removesuffix("[]") + "[]"
                if obj not in options:
                    options.append(obj)
            child = options[0] if len(options) == 1 else {"anyOf": options}
            children.append((child, prefix))
    yield _table(headers, rows)
    for child, prefix in children:
        yield from _field_tables(spec, child, en, request=request, depth=depth - 1, path=prefix)


def _example(spec, media, title):
    """Keep one complete published example per direction, never fabricate values."""
    if "example" in media:
        value = media["example"]
    elif media.get("examples"):
        first = _resolve(spec, next(iter(media["examples"].values())))
        if "value" not in first:
            return
        value = first["value"]
    else:
        return
    yield f"### {title}"
    yield "```json\n" + json.dumps(value, ensure_ascii=False, indent=2) + "\n```"


def api_markdown(openapi: str, en: bool) -> str:
    """Resolve a Mintlify 'openapi' frontmatter value without loading any remote URLs."""
    source, method, path = openapi.split()
    spec = _spec(source)
    item = spec["paths"][path]
    operation = item[method.lower()]
    sections = [
        "## Endpoint" if en else "## 调用方式",
        f"`{method.upper()} {path}`",
        "\n".join(f"- `{server['url']}` {server.get('description', '')}" for server in spec["servers"]),
        operation.get("description", ""),
    ]
    params = {}
    for scheme in operation.get("security", spec.get("security", [])):
        for name in scheme:
            auth = _resolve(spec, spec["components"]["securitySchemes"][name])
            params[auth["name"], auth["in"]] = {**auth, "required": True, "schema": {"type": "string"}}
    for ref in item.get("parameters", []) + operation.get("parameters", []):
        parameter = _resolve(spec, ref)
        params[parameter["name"], parameter["in"]] = parameter
    if params:
        rows = []
        for (name, location), param in params.items():
            schema = {**param.get("schema", {}), "description": param.get("description", "")}
            kind, note = _field(spec, [schema], param.get("required"), en)
            rows.append((f"`{name}`", f"{location} ({kind})", note))
        sections.append("### Request parameters" if en else "### 请求参数")
        headers = ("Parameter", "Location (type)", "Description") if en else ("参数", "位置（类型）", "说明")
        sections.append(_table(headers, rows))

    body = _resolve(spec, operation.get("requestBody"))
    for content_type, media in body.get("content", {}).items():
        schema = _resolve(spec, media["schema"])
        title = "Request body" if en else "请求体"
        sections.extend([f"### {title} (`{content_type}`)", body.get("description", ""), schema.get("description", "")])
        # Distinct application types can impose different limits on the same field.
        # Keep their tables separate. The invoice discriminator has its own matrix.
        branches = schema.get("oneOf", []) + schema.get("anyOf", [])
        if branches and "discriminator" not in schema and all("$ref" in b for b in branches):
            for ref in branches:
                branch = _resolve(spec, ref)
                sections.extend([f"#### {branch['title']}", branch.get("description", "")])
                sections.extend(_field_tables(spec, branch, en, request=True))
        else:
            sections.extend(_field_tables(spec, schema, en, request=True))
        sections.extend(_example(spec, media, "Request example" if en else "请求示例"))

    responses = {str(code): _resolve(spec, ref) for code, ref in operation["responses"].items()}
    sections.append("### Responses" if en else "### 响应说明")
    sections.append(_table(("HTTP", "Description" if en else "说明"),
                           [(code, response.get("description", "")) for code, response in responses.items()]))
    for media in responses[success_status(operation)].get("content", {}).values():
        sections.append("### Main response fields" if en else "### 主要响应字段")
        sections.extend(_field_tables(spec, media["schema"], en, request=False))
        sections.extend(_example(spec, media, "Response example" if en else "响应示例"))
    return "\n\n".join(part.strip() for part in sections if part.strip())
