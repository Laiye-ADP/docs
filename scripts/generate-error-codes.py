"""Generate reviewed public error tables without importing backend modules.

Normal generation and --check use only the committed, reviewed catalog.
Source verification/refresh requires an explicitly supplied --backend-root.
Only selected public response projections are documented; discovering an
exception class does not automatically make it part of the public catalog.
"""
from __future__ import annotations

import argparse
import ast
from copy import deepcopy
import hashlib
from http import HTTPStatus
import json
from pathlib import Path, PurePosixPath
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "scripts/data/error-code-catalog.json"
PAGES = {"zh": ROOT / "api-reference/error-codes.mdx",
         "en": ROOT / "en/api-reference/error-codes.mdx"}
BLOCKS = ("error-business", "error-detail", "error-http-client", "error-http-server")
FIELDS = ("scope", "meaning", "action")
CODE_GROUPS = ("business", "detail_errors")
WIRE_SELECTORS = {"class_attribute", "call_keyword", "raised_code"}


class CatalogError(ValueError):
    """An invalid catalog, unresolved selector or stale generated table."""


def fingerprint(node: ast.AST) -> str:
    """Ignore formatting/comments, but detect changes to selected source logic."""
    return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()


def validate_selector(source: dict) -> None:
    if not isinstance(source, dict):
        raise CatalogError("Every source must be an object")
    relative = source.get("file", "")
    path = PurePosixPath(relative)
    if not relative or path.is_absolute() or ".." in path.parts or "\\" in relative:
        raise CatalogError(f"Source path must be a repository-relative POSIX path: {relative!r}")
    selector = source.get("selector", {})
    kind = selector.get("kind")
    if kind == "class_attribute":
        if set(selector) != {"kind", "symbol", "attribute"}:
            raise CatalogError(f"Invalid class_attribute selector: {selector!r}")
    elif kind == "call_keyword":
        if set(selector) != {"kind", "symbol", "callee", "keyword", "match_argument"}:
            raise CatalogError(f"Invalid call_keyword selector: {selector!r}")
        match = selector["match_argument"]
        if (not isinstance(match, dict) or set(match) != {"position", "value"}
                or type(match["position"]) is not int or match["position"] < 0
                or not isinstance(match["value"], (str, int, float, bool, type(None)))):
            raise CatalogError(f"Invalid fixed positional argument match: {match!r}")
        for name in (selector["callee"], selector["keyword"]):
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", name):
                raise CatalogError(f"Invalid call selector identifier: {name!r}")
    elif kind in {"symbol", "module_assignment", "raised_code"}:
        if set(selector) != {"kind", "symbol"}:
            raise CatalogError(f"Invalid symbol selector: {selector!r}")
        if kind == "module_assignment" and not re.fullmatch(r"[A-Za-z_]\w*", selector.get("symbol", "")):
            raise CatalogError("Module assignments require a single top-level name")
    else:
        raise CatalogError(f"Unknown source selector kind: {kind!r}")
    for name in (selector.get("symbol"), selector.get("attribute", "code")):
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", name):
            raise CatalogError(f"Invalid source symbol: {name!r}")


def validate_catalog(catalog: dict, *, source_refresh: bool = False) -> None:
    if catalog.get("version") != 1:
        raise CatalogError("Unsupported error catalog version")
    groups = {group: catalog.get(group, []) for group in CODE_GROUPS}
    if any(not isinstance(entries, list) or not entries for entries in groups.values()):
        raise CatalogError("The reviewed outer and nested code catalogs must both be nonempty arrays")
    entries = [entry for rows in groups.values() for entry in rows]
    seen_ids, seen_codes = set(), set()
    for entry in entries:
        identity, code = entry.get("id"), entry.get("code")
        if not isinstance(identity, str) or not identity or identity in seen_ids:
            raise CatalogError(f"Missing or duplicate entry ID: {identity!r}")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", code) or code in seen_codes:
            raise CatalogError(f"Missing, invalid or duplicate wire code: {code!r}")
        seen_ids.add(identity)
        seen_codes.add(code)
        validate_selector(entry.get("source"))
        if entry["source"]["selector"]["kind"] not in WIRE_SELECTORS:
            raise CatalogError(f"Wire code {code!r} must select a literal public code")
        for language in PAGES:
            for field in FIELDS:
                value = entry.get(language, {}).get(field)
                if not isinstance(value, str) or not value.strip():
                    raise CatalogError(f"{identity}: missing {language}.{field}")
        if not source_refresh and not re.fullmatch(r"[a-f0-9]{64}", entry.get("source_digest", "")):
            raise CatalogError(f"{identity}: source snapshot has not been refreshed")
    evidence = catalog.get("projection_evidence", [])
    if not evidence:
        raise CatalogError("Public response projection evidence is required")
    evidence_ids = set()
    for item in evidence:
        identity = item.get("id")
        if not identity or identity in evidence_ids:
            raise CatalogError(f"Missing or duplicate evidence ID: {identity!r}")
        evidence_ids.add(identity)
        validate_selector(item.get("source"))
        if not source_refresh and not re.fullmatch(r"[a-f0-9]{64}", item.get("source_digest", "")):
            raise CatalogError(f"{identity}: projection snapshot has not been refreshed")
    for entry in entries:
        references = entry.get("evidence", [])
        if not references or set(references) - evidence_ids:
            raise CatalogError(f"{entry['id']}: missing or unknown public projection evidence")
    status_values = set()
    for group, hundred in (("client", 4), ("server", 5)):
        rows = catalog.get("http", {}).get(group, [])
        if not rows:
            raise CatalogError(f"HTTP {group} catalog is empty")
        for row in rows:
            status = row.get("status")
            if type(status) is not int or status // 100 != hundred or status in status_values:
                raise CatalogError(f"Invalid or duplicate HTTP status: {status!r}")
            try:
                HTTPStatus(status)
            except ValueError as exc:
                raise CatalogError(f"Unknown standard HTTP status: {status}") from exc
            status_values.add(status)
            for language in PAGES:
                for field in ("meaning", "action"):
                    if not isinstance(row.get(language, {}).get(field), str) or not row[language][field].strip():
                        raise CatalogError(f"HTTP {status}: missing {language}.{field}")


def load_catalog(*, source_refresh: bool = False) -> dict:
    try:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Cannot read error catalog: {exc}") from exc
    validate_catalog(catalog, source_refresh=source_refresh)
    return catalog


def resolve_symbol(tree: ast.AST, dotted: str, relative: str) -> ast.AST:
    node = tree
    for part in dotted.split("."):
        candidates = [child for child in getattr(node, "body", [])
                      if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                      and child.name == part]
        if len(candidates) != 1:
            raise CatalogError(f"Expected exactly one symbol {dotted!r} in {relative}; found {len(candidates)}")
        node = candidates[0]
    return node


def extract_source(backend_root: Path, source: dict, cache: dict) -> dict:
    """Read only selected source AST; reject unresolved or dynamic constants."""
    validate_selector(source)
    relative = source["file"]
    if relative not in cache:
        target = (backend_root / relative).resolve()
        if not target.is_relative_to(backend_root):
            raise CatalogError(f"Source path escaped backend root: {relative}")
        try:
            cache[relative] = ast.parse(target.read_text(encoding="utf-8-sig"), filename=relative)
        except (OSError, SyntaxError) as exc:
            raise CatalogError(f"Cannot parse selected backend source {relative}: {exc}") from exc
    selector = source["selector"]
    if selector["kind"] == "module_assignment":
        matches = []
        for statement in cache[relative].body:
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target] if isinstance(statement, ast.AnnAssign) else []
            if any(isinstance(target, ast.Name) and target.id == selector["symbol"] for target in targets):
                matches.append(statement)
        if len(matches) != 1:
            raise CatalogError(f"Expected one explicit module assignment {selector!r}; found {len(matches)}")
        symbol = matches[0]
    else:
        symbol = resolve_symbol(cache[relative], selector["symbol"], relative)
    selected = symbol
    result = {"source_line": symbol.lineno}
    if selector["kind"] == "class_attribute":
        if not isinstance(symbol, ast.ClassDef):
            raise CatalogError(f"class_attribute selected a non-class: {relative}:{selector['symbol']}")
        matches = []
        for statement in symbol.body:
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target] if isinstance(statement, ast.AnnAssign) else []
            if any(isinstance(target, ast.Name) and target.id == selector["attribute"] for target in targets):
                matches.append(statement)
        if len(matches) != 1:
            raise CatalogError(f"Expected one explicit attribute {selector!r}; found {len(matches)}")
        selected = matches[0]
        value_node = selected.value
    elif selector["kind"] == "call_keyword":
        if not isinstance(symbol, (ast.FunctionDef, ast.AsyncFunctionDef)):
            raise CatalogError(f"call_keyword must select a function: {relative}:{selector['symbol']}")
        matches = []
        fixed = selector["match_argument"]
        for statement in ast.walk(symbol):
            # Only directly raised exceptions are eligible; unrelated calls
            # inside the same function must not create a public wire code.
            call = statement.exc if isinstance(statement, ast.Raise) else None
            if not isinstance(call, ast.Call) or ast.unparse(call.func) != selector["callee"]:
                continue
            keyword_values = [kw.value for kw in call.keywords if kw.arg == selector["keyword"]]
            if len(keyword_values) != 1 or fixed["position"] >= len(call.args):
                continue
            try:
                argument = ast.literal_eval(call.args[fixed["position"]])
            except (ValueError, TypeError):
                continue
            if type(argument) is type(fixed["value"]) and argument == fixed["value"]:
                matches.append((call, keyword_values[0]))
        if len(matches) != 1:
            raise CatalogError(f"Expected one raised exception matching {selector!r}; found {len(matches)}")
        selected, value_node = matches[0]
    elif selector["kind"] == "raised_code":
        # Only accept an explicit error.code assignment immediately followed by raise error.
        matches = []
        for block in ast.walk(symbol):
            body = getattr(block, "body", None)
            if not isinstance(body, list):
                continue
            for assignment, raised in zip(body, body[1:]):
                if not (isinstance(assignment, ast.Assign) and len(assignment.targets) == 1
                        and isinstance(raised, ast.Raise) and isinstance(raised.exc, ast.Name)):
                    continue
                target = assignment.targets[0]
                if (isinstance(target, ast.Attribute) and target.attr == "code"
                        and isinstance(target.value, ast.Name) and target.value.id == raised.exc.id):
                    matches.append(assignment)
        if len(matches) != 1:
            raise CatalogError(f"Expected one assigned code on a raised exception in {selector!r}")
        selected = matches[0]
        value_node = selected.value
    if selector["kind"] in WIRE_SELECTORS:
        try:
            value = ast.literal_eval(value_node)
        except (ValueError, TypeError) as exc:
            raise CatalogError(f"Wire code must be a literal string: {relative}:{selected.lineno}") from exc
        if not isinstance(value, str) or not value:
            raise CatalogError(f"Wire code must be a nonempty string: {relative}:{selected.lineno}")
        result.update(code=value, source_line=selected.lineno)
    result["source_digest"] = fingerprint(selected)
    return result


def read_source_snapshot(catalog: dict, backend_root: Path) -> dict:
    backend_root = backend_root.expanduser().resolve()
    if not backend_root.is_dir():
        raise CatalogError(f"Backend root is not an existing directory: {backend_root}")
    refreshed, cache = deepcopy(catalog), {}
    for item in [item for group in CODE_GROUPS for item in refreshed[group]] + refreshed["projection_evidence"]:
        item.update(extract_source(backend_root, item["source"], cache))
    # Detect source value collisions before modifying any tracked output.
    validate_catalog(refreshed)
    return refreshed


def source_differences(catalog: dict, refreshed: dict) -> list[str]:
    differences = []
    for group in (*CODE_GROUPS, "projection_evidence"):
        for old, new in zip(catalog[group], refreshed[group]):
            changed = [field for field in ("code", "source_digest") if old.get(field) != new.get(field)]
            if changed:
                differences.append(f"{old['id']}: {', '.join(changed)} changed; review the public response projection before refreshing")
    return differences


def cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render_tables(catalog: dict, language: str) -> dict[str, str]:
    en = language == "en"
    header = ("| Body `code` | Documented scope | Meaning | Recommended client action |\n| --- | --- | --- | --- |"
              if en else "| 正文 `code` | 适用范围 | 含义 | 客户端建议 |\n| --- | --- | --- | --- |")
    business = [header]
    for entry in catalog["business"]:
        text = entry[language]
        business.append("| `" + entry["code"] + "` | " + " | ".join(cell(text[field]) for field in FIELDS) + " |")
    result = {"error-business": "\n".join(business)}
    detail = [("| Nested `error.code` | Documented scope | Meaning | Recommended client action |\n| --- | --- | --- | --- |"
               if en else "| 嵌套 `error.code` | 适用范围 | 含义 | 客户端建议 |\n| --- | --- | --- | --- |")]
    for entry in catalog["detail_errors"]:
        text = entry[language]
        detail.append("| `" + entry["code"] + "` | " + " | ".join(cell(text[field]) for field in FIELDS) + " |")
    result["error-detail"] = "\n".join(detail)
    for group in ("client", "server"):
        rows = [("| HTTP | HTTP standard name | Meaning | Recommended client action |\n| --- | --- | --- | --- |"
                 if en else "| HTTP | HTTP 标准名称 | 含义 | 客户端建议 |\n| --- | --- | --- | --- |")]
        for entry in catalog["http"][group]:
            text, status = entry[language], entry["status"]
            rows.append(f"| {status} | `{HTTPStatus(status).name}` | {cell(text['meaning'])} | {cell(text['action'])} |")
        result[f"error-http-{group}"] = "\n".join(rows)
    return result


def replace_blocks(source: str, tables: dict[str, str], page: Path) -> str:
    for name in BLOCKS:
        start, end = f"{{/* {name}:start */}}", f"{{/* {name}:end */}}"
        if source.count(start) != 1 or source.count(end) != 1:
            raise CatalogError(f"{page.relative_to(ROOT)} must have exactly one {name} start/end marker")
        start_at, end_at = source.index(start) + len(start), source.index(end)
        if end_at < start_at:
            raise CatalogError(f"Reversed markers for {name} in {page.relative_to(ROOT)}")
        source = source[:start_at] + "\n\n" + tables[name] + "\n\n" + source[end_at:]
    return source


def generated_pages(catalog: dict) -> dict[Path, str]:
    expected_codes = [entry["code"] for entry in catalog["detail_errors"]]
    for directory in (ROOT / "api-reference", ROOT / "en/api-reference"):
        for path in directory.glob("*.yaml"):
            spec = yaml.safe_load(path.read_text(encoding="utf-8"))
            schema = spec.get("components", {}).get("schemas", {}).get("AdpOpenError", {})
            if schema.get("properties", {}).get("code", {}).get("enum") != expected_codes:
                raise CatalogError(f"Nested public error schema differs from the reviewed catalog: {path.relative_to(ROOT)}")
    result = {}
    for language, page in PAGES.items():
        try:
            source = page.read_text(encoding="utf-8")
        except OSError as exc:
            raise CatalogError(f"Cannot read error reference page: {page}") from exc
        result[page] = replace_blocks(source, render_tables(catalog, language), page)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check generated bilingual tables against the committed catalog only")
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--check-source", action="store_true", help="Verify explicitly selected backend constants and response projections")
    source_group.add_argument("--refresh-source", action="store_true", help="Refresh the reviewed source snapshot, then regenerate tables")
    parser.add_argument("--backend-root", type=Path, help="Explicit backend checkout root; never inferred")
    parser.add_argument("--snapshot-only", action="store_true", help="With --refresh-source, update only the maintenance catalog")
    args = parser.parse_args()
    if bool(args.backend_root) != bool(args.check_source or args.refresh_source):
        parser.error("--backend-root must be supplied with --check-source or --refresh-source, and vice versa")
    if args.check and args.refresh_source:
        parser.error("--check and --refresh-source cannot be combined")
    if args.snapshot_only and not args.refresh_source:
        parser.error("--snapshot-only requires --refresh-source")
    try:
        catalog = load_catalog(source_refresh=args.refresh_source)
        if args.check_source or args.refresh_source:
            refreshed = read_source_snapshot(catalog, args.backend_root)
            if args.check_source:
                differences = source_differences(catalog, refreshed)
                if differences:
                    raise CatalogError("Backend source differs from the reviewed snapshot:\n" + "\n".join(differences))
                print("Selected backend constants and public response projections match the reviewed snapshot.")
                if not args.check:
                    return 0
            else:
                catalog = refreshed
        pages = {} if args.snapshot_only else generated_pages(catalog)
        if args.check:
            stale = [str(path.relative_to(ROOT)) for path, expected in pages.items()
                     if path.read_text(encoding="utf-8") != expected]
            if stale:
                raise CatalogError("Stale error reference tables: " + ", ".join(stale))
            print(f"Error reference tables are current: {len(catalog['business'])} reviewed outer codes and {len(catalog['detail_errors'])} nested codes; both languages.")
        else:
            if args.refresh_source:
                CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
                print("Refreshed the reviewed backend source snapshot.")
            for path, output in pages.items():
                if path.read_text(encoding="utf-8") != output:
                    path.write_text(output, encoding="utf-8", newline="\n")
                print(f"Generated {path.relative_to(ROOT)}")
        return 0
    except CatalogError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
