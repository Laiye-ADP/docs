"""Validate the public docs contract without calling business APIs.

Includes Response Object $refs; checking only responses.200.content is incorrect.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate
from referencing import Registry, Resource

from openapi_utils import success_status

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
DOCUMENT_RESULT_MODELS = {
    "extractDocument": "DocumentExtractData",
    "queryDocumentExtractTask": "DocumentExtractData",
    "recognizeDocument": "DocumentRecognizeData",
    "queryDocumentRecognizeTask": "DocumentRecognizeData",
    "convertDocument": "DocumentConvertData",
    "queryDocumentConvertTask": "DocumentConvertData",
    "classifyDocument": "AppDocClassifyResponse",
    "createClassificationTask": "AppDocClassifyResponse",
    "queryClassificationTask": "AppDocClassifyResponse",
    "extractRoutedDocument": "AppDocRoutedResponse",
    "createRoutedExtractionTask": "AppDocRoutedResponse",
    "queryRoutedExtractionTask": "AppDocRoutedResponse",
}
DOCUMENT_CREATE_OPERATIONS = {
    "createDocumentExtractTask", "createDocumentRecognizeTask", "createDocumentConvertTask",
}
DOCUMENT_CREATE_MODELS = {
    "createDocumentExtractTask": "DocumentExtractTaskCreateData",
    "createDocumentRecognizeTask": "DocumentRecognizeTaskCreateData",
}
RESPONSE_TYPE_MODELS = {
    "DocumentExtractData": "extract",
    "DocumentExtractTaskCreateData": "extract",
    "DocumentRecognizeData": "recognize",
    "DocumentRecognizeTaskCreateData": "recognize",
    "AppDocClassifyResponse": "classify",
    "AppDocRoutedResponse": "routed_extract",
}
DETAIL_ERROR_CODES = ["FILE_SOURCE_REQUIRED", "APPLICATION_NOT_AVAILABLE", "TASK_NOT_AVAILABLE"]
DOCUMENT_ERROR_OPERATIONS = (set(DOCUMENT_RESULT_MODELS) - {"convertDocument", "queryDocumentConvertTask"}) | set(DOCUMENT_CREATE_MODELS)


def resolve(spec: dict, node: dict) -> dict:
    seen = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if ref in seen or not ref.startswith("#/"):
            raise ValueError(f"Invalid local reference: {ref}")
        seen.add(ref)
        target = spec
        for token in ref[2:].split("/"):
            target = target[token.replace("~1", "/").replace("~0", "~")]
        node = {**target, **{key: value for key, value in node.items() if key != "$ref"}}
    return node


def walk(node: object, location: str = ""):
    if isinstance(node, dict):
        yield location, node
        for key, value in node.items():
            yield from walk(value, location + "/" + str(key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk(value, location + "/" + str(index))


def paths(spec: dict) -> set[tuple[str, str]]:
    return {(method, path) for path, item in spec["paths"].items() for method in item if method in METHODS}


def schema_fields(spec: dict, schema: dict) -> set[str]:
    schema = resolve(spec, schema)
    result = set(schema.get("properties", {}))
    for keyword in ("allOf", "anyOf", "oneOf"):
        for branch in schema.get(keyword, []):
            result.update(schema_fields(spec, branch))
    return result


def find_response_property(spec: dict, schema: dict, name: str) -> dict | None:
    schema = resolve(spec, schema)
    if name in schema.get("properties", {}):
        return schema["properties"][name]
    for branch in schema.get("allOf", []):
        found = find_response_property(spec, branch, name)
        if found is not None:
            return found
    return None


def find_data_schema(spec: dict, schema: dict) -> dict | None:
    return find_response_property(spec, schema, "data")


def response_required_fields(spec: dict, schema: dict) -> set[str]:
    schema = resolve(spec, schema)
    return set(schema.get("required", [])) | set().union(
        *(response_required_fields(spec, branch) for branch in schema.get("allOf", [])))


def check_document_open_errors(spec: dict, source: object = "spec", *, preset: bool = False) -> int:
    """Selected Open envelopes gain optional details; no global error rewrite."""
    expected = DOCUMENT_ERROR_OPERATIONS | {
        "cancelDocumentExtractTask", "cancelDocumentRecognizeTask", "cancelDocumentClassifyTask",
        "listApplicationVersions", "getParsingApplicationConfiguration", "updateParsingApplication"
    } if not preset else {
        operation["operationId"]
        for route, item in spec["paths"].items()
        for method, operation in item.items()
        if method in METHODS and "/app/doc/extract" in route
    }
    supported = set()
    for item in spec["paths"].values():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            response = resolve(spec, operation["responses"][success_status(operation)])
            schema = response["content"]["application/json"]["schema"]
            error = find_response_property(spec, schema, "error")
            if error is None:
                continue
            assert error.get("$ref") == "#/components/schemas/AdpOpenError", f"{source}: unexpected public error contract"
            assert "error" not in response_required_fields(spec, schema), f"{source}: preserve older envelopes without error"
            assert "default" not in error, f"{source}: do not fabricate missing error details"
            supported.add(operation["operationId"])
    assert supported == expected, f"{source}: selected error detail scope drift: {supported ^ expected}"
    error = spec["components"]["schemas"]["AdpOpenError"]
    assert error.get("type") == "object" and set(error.get("properties", {})) == {"code", "retryable", "fix"}, f"{source}: invalid nested error shape"
    assert set(error.get("required", [])) == {"code", "retryable", "fix"}, f"{source}: incomplete error details"
    code, retryable, fix = (error["properties"][name] for name in ("code", "retryable", "fix"))
    assert code.get("type") == "string" and code.get("enum") == DETAIL_ERROR_CODES, f"{source}: nested wire enum drift"
    assert retryable.get("type") == "boolean" and retryable.get("const") is False and retryable.get("enum") == [False], f"{source}: selected errors must not be replayed unchanged"
    assert fix.get("type") == "string" and fix.get("minLength") == 1 and fix.get("pattern") == r"\S", f"{source}: nonblank remediation required"
    assert not any("default" in field for field in error["properties"].values()), f"{source}: do not fabricate missing detail fields"
    return len(supported)


def document_response_bindings(spec: dict) -> dict[str, str]:
    """A known operation must select one named data model, not a five-way union."""
    bindings = {}
    for item in spec["paths"].values():
        for method, operation in item.items():
            operation_id = operation.get("operationId") if isinstance(operation, dict) else None
            if method not in METHODS or operation_id not in DOCUMENT_RESULT_MODELS:
                continue
            response = resolve(spec, operation["responses"]["200"])
            data = find_data_schema(spec, response["content"]["application/json"]["schema"])
            assert data is not None, f"{operation_id}: missing data schema"
            assert not any("discriminator" in node for _, node in walk(data)), f"{operation_id}: select the data model by operation, not an artificial union"
            branches = data.get("anyOf", data.get("oneOf", [data]))
            models = []
            null_branches = 0
            for branch in branches:
                if branch == {"enum": [None]} or branch == {"type": "null"}:
                    null_branches += 1
                    continue
                ref = branch.get("$ref", "")
                assert ref.startswith("#/components/schemas/"), f"{operation_id}: expected a named data model"
                models.append(ref.rsplit("/", 1)[-1])
            assert len(models) == 1, f"{operation_id}: ambiguous data models {models}"
            assert null_branches == 1, f"{operation_id}: preserve nullable response data"
            bindings[operation_id] = models[0]
    return bindings


def check_response_type_tag(schema: dict, expected: str, source: object) -> None:
    """Tags identify capabilities, while optionality preserves older deployments."""
    tag = schema.get("properties", {}).get("response_type", {})
    assert tag.get("type") == "string", f"{source}: response_type must be a non-null string"
    assert tag.get("const") == expected and tag.get("enum") == [expected], f"{source}: incorrect capability tag"
    assert tag.get("readOnly") is True, f"{source}: response_type is output-only"
    assert "default" not in tag, f"{source}: do not fabricate a tag missing from an older response"
    assert "response_type" not in schema.get("required", []), f"{source}: older responses can omit the tag"


def check_preset_response_tags(spec: dict, source: object = "spec") -> None:
    for name in ("TaskCreateResponse", "DocumentExtractResponse"):
        data = find_data_schema(spec, spec["components"]["schemas"][name])
        assert data is not None, f"{source}: missing preset data schema in {name}"
        branches = data.get("anyOf", [])
        assert len(branches) == 2 and branches[1] == {"enum": [None]}, f"{source}: preserve nullable preset data"
        check_response_type_tag(branches[0], "extract", f"{source}: {name}")


def check_document_response_routing(spec: dict, source: object = "spec") -> int:
    bindings = document_response_bindings(spec)
    assert bindings == DOCUMENT_RESULT_MODELS, f"{source}: document response model binding drift"
    schemas = spec["components"]["schemas"]
    for model in set(bindings.values()):
        schema = schemas[model]
        assert "discriminator" not in schema, f"{source}: current data models are selected by operation"
    for model, expected in RESPONSE_TYPE_MODELS.items():
        check_response_type_tag(schemas[model], expected, f"{source}: {model}")
    assert "response_type" not in schema_fields(spec, schemas["DocumentConvertData"]), f"{source}: conversion has no capability tag contract"
    numeric = [0, 1, 2, 4, 5, 6]
    for model in ("DocumentExtractData", "DocumentRecognizeData"):
        status = schemas[model]["properties"]["status"]
        assert status.get("type") == "integer" and status.get("enum") == numeric, f"{source}: numeric task states drift for {model}"
    for model, states in (
        ("AppDocClassifyResponse", ["pending", "running", "success", "failed", "cancelled"]),
        ("AppDocRoutedResponse", ["pending", "running", "success", "partial_success", "failed"]),
    ):
        status = schemas[model]["properties"]["status"]
        assert status.get("type") == "string" and status.get("enum") == states, f"{source}: string task states drift for {model}"
    assert "status" not in schema_fields(spec, schemas["DocumentConvertData"]), f"{source}: conversion has no common status"
    created = set()
    for item in spec["paths"].values():
        for method, operation in item.items():
            operation_id = operation.get("operationId") if isinstance(operation, dict) else None
            if method not in METHODS or operation_id not in DOCUMENT_CREATE_OPERATIONS:
                continue
            response = resolve(spec, operation["responses"]["200"])
            data = find_data_schema(spec, response["content"]["application/json"]["schema"])
            allowed = {"task_id", "metadata"}
            if operation_id in DOCUMENT_CREATE_MODELS:
                allowed.add("response_type")
                assert data is not None and data.get("anyOf") == [
                    {"$ref": "#/components/schemas/" + DOCUMENT_CREATE_MODELS[operation_id]},
                    {"enum": [None]},
                ], f"{source}: creation must select its own capability model and preserve null"
            assert data is not None and schema_fields(spec, data) <= allowed, f"{source}: create response must not claim final results"
            assert "task_id" in schema_fields(spec, data), f"{source}: missing created task ID"
            created.add(operation_id)
    assert created == DOCUMENT_CREATE_OPERATIONS, f"{source}: missing task creation operation"
    return len(bindings) + len(created)


def check_api_key_auth(spec: dict, source: object = "spec") -> int:
    """Each independently consumable spec exposes the same required Key scheme."""
    schemes = spec.get("components", {}).get("securitySchemes", {})
    assert set(schemes) == {"ApiKeyAuth"}, f"{source}: expected only ApiKeyAuth"
    scheme = schemes["ApiKeyAuth"]
    expected = {"type": "apiKey", "in": "header", "name": "X-API-KEY"}
    assert {name: scheme.get(name) for name in expected} == expected, f"{source}: auth header drift"
    count = 0
    for route, item in spec["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            security = operation.get("security", spec.get("security", []))
            assert security == [{"ApiKeyAuth": []}], f"{source}: required ApiKeyAuth missing or optional for {method} {route}"
            count += 1
    return count


def check_header_spelling(text: str, source: object = "page") -> None:
    for match in re.finditer(r"(?i)(?<![a-z0-9_-])x-api-key(?![a-z0-9_-])", text):
        assert match.group() == "X-API-KEY", f"{source}: noncanonical API Key header spelling"


def check_tenant_parameters(spec: dict, source: object = "spec") -> dict:
    dynamic = fixed = 0
    for route, item in spec["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            # Operation parameters override matching path-item parameters.
            parameters = {}
            for node in [*item.get("parameters", []), *operation.get("parameters", [])]:
                parameter = resolve(spec, node)
                parameters[(parameter.get("in"), parameter.get("name"))] = parameter
            tenant_parameters = [p for (_, name), p in parameters.items() if name == "tenant_name"]
            if "{tenant_name}" not in route:
                assert not tenant_parameters, f"{source}: tenant parameter not present in {method} {route}"
                fixed += 1
                continue
            dynamic += 1
            assert len(tenant_parameters) == 1, f"{source}: missing or ambiguous tenant parameter for {method} {route}"
            tenant = tenant_parameters[0]
            assert tenant.get("in") == "path" and tenant.get("required") is True, f"{source}: tenant path must be required"
            schema = resolve(spec, tenant.get("schema", {}))
            assert schema.get("type") == "string" and schema.get("minLength") == 1, f"{source}: tenant must be a nonempty string"
            assert not {"default", "enum", "const"} & schema.keys(), f"{source}: tenant must stay explicit and deployment-configurable"
            assert tenant.get("example", schema.get("example")) == "laiye", f"{source}: missing public-cloud tenant example"
    return {"parameterized_tenant_operations": dynamic, "literal_tenant_operations": fixed}


def check_tenant_wording(text: str, source: object = "page") -> None:
    ambiguous = r"默认(?:为)?\s*`?laiye`?|(?<![\w-])default\s*:\s*`?laiye`?|default\s+`tenant_name`\s+is\s+`laiye`"
    assert not re.search(ambiguous, text, re.I), f"{source}: tenant example must not be described as an applied default"


def check_region_servers(spec: dict, expected_default: str, source: object = "spec") -> int:
    hosts = {"https://adp.laiye.com", "https://adp-global.laiye.com"}
    servers = spec.get("servers", [])
    urls = [server.get("url") for server in servers]
    assert len(urls) == 2 and set(urls) == hosts, f"{source}: both explicit regional servers are required"
    assert urls[0] == expected_default, f"{source}: regional default changed"
    assert all("API Key" in server.get("description", "") for server in servers), f"{source}: missing regional Key guidance"
    for route, item in spec["paths"].items():
        levels = [item, *(operation for method, operation in item.items() if method in METHODS)]
        for level in levels:
            if "servers" in level:
                assert [server.get("url") for server in level["servers"]] == urls, f"{source}: regional override drift for {route}"
    language = spec.get("components", {}).get("parameters", {}).get("AcceptLanguage")
    if language:
        language = resolve(spec, language)
        assert language.get("in") == "header" and language.get("name", "").lower() == "accept-language", f"{source}: language must remain a header"
        schema = language.get("schema", {})
        assert schema.get("enum") == ["zh", "en"], f"{source}: language enum drift"
        assert schema.get("default") == ("zh" if expected_default == "https://adp.laiye.com" else "en"), f"{source}: language default drift"
        assert "host" in language.get("description", ""), f"{source}: language/host distinction missing"
    return len(servers)


def check_cli_region_setup(text: str, source: object = "CLI page") -> None:
    assert "@laiye-adp/agentic-doc-parse-and-extract-cli" not in text, f"{source}: retired CLI package"
    for line in text.splitlines():
        if line.startswith("adp config set ") and "--api-key" in line:
            assert "--api-base-url" in line, f"{source}: pair the Key and host in one config command"
    for block in re.findall(r"```(?:bash|sh|shell|powershell|pwsh)[^\n]*\n(.*?)\n```", text, re.DOTALL):
        for line in block.splitlines():
            match = re.match(r"\s*adp\s+(\S+)", line)
            if not match:
                continue
            command = match.group(1)
            assert command not in {"doctor", "task", "query", "workflow", "human-review", "custom-app"}, f"{source}: unsupported CLI command: {command}"
            if not re.match(r"\s*adp\s+config\s+set(?:\s|$)", line):
                assert not re.search(r"--(?:region|api-base-url|tenant|lang)(?:[=\s]|$)", line), f"{source}: connection settings belong in config set"
            assert "--wait-timeout" not in line, f"{source}: use the public --timeout flag"


def check_spec(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    check_tenant_wording(text, path)
    spec = yaml.safe_load(text)
    validate(spec)
    references = 0
    for location, node in walk(spec):
        if "$ref" in node:
            resolve(spec, node)
            references += 1
    auth_operations = check_api_key_auth(spec, path)
    tenant_operations = check_tenant_parameters(spec, path)
    expected_default = "https://adp-global.laiye.com" if path.relative_to(ROOT).as_posix().startswith("en/") else "https://adp.laiye.com"
    regional_servers = check_region_servers(spec, expected_default, path)
    document_responses = check_document_response_routing(spec, path) if path.name == "adp-api.yaml" else 0
    if path.name.startswith("preset-"):
        check_preset_response_tags(spec, path)
    document_error_operations = check_document_open_errors(spec, path, preset=path.name != "adp-api.yaml")
    count = 0
    for route, item in spec["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            count += 1
            response = resolve(spec, operation["responses"][success_status(operation)])
            content = response.get("content", {})
            assert content and all(media.get("schema") for media in content.values()), f"{path}: missing successful schema for {method} {route}"
            for media in content.values():
                resolve(spec, media["schema"])
            parameters = [*item.get("parameters", []), *operation.get("parameters", [])]
            for parameter in parameters:
                parameter = resolve(spec, parameter)
                if parameter.get("in") == "path":
                    assert parameter.get("required") is True, f"{path}: optional path parameter"
    resource = Resource.from_contents({"$schema": Draft202012Validator.META_SCHEMA["$id"], **spec})
    registry = Registry().with_resource("urn:adp-public-spec", resource)
    for name, schema in spec.get("components", {}).get("schemas", {}).items():
        Draft202012Validator.check_schema(schema)
        for example in schema.get("examples", []):
            pointer = name.replace("~", "~0").replace("/", "~1")
            Draft202012Validator({"$ref": "urn:adp-public-spec#/components/schemas/" + pointer}, registry=registry).validate(example)
    return {"file": str(path.relative_to(ROOT)), "operations": count, "success_schemas": count, "auth_operations": auth_operations, "local_refs": references, "regional_servers": regional_servers, "typed_document_responses": document_responses, "optional_error_detail_operations": document_error_operations, **tenant_operations}


def nav_paths(node: object):
    if isinstance(node, dict):
        if node.get("hidden"):
            return
        if isinstance(node.get("root"), str):
            yield node["root"]
        for value in node.values():
            yield from nav_paths(value)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str):
                yield item
            else:
                yield from nav_paths(item)


def check_mcp_public_catalog(text: str, source: object = "MCP page") -> None:
    """Public pages describe the common catalog; regional extras stay in discovery."""
    expected = {
        "get_adp_guide", "parse_document", "extract_document", "classify_document", "extract_document_auto_match", "run_workflow",
        "create_app", "update_app", "delete_app",
        "list_apps", "get_app", "get_task", "cancel_task", "get_credits", "submit_user_feedback",
    }
    start, end = "{/* mcp-tool-catalog:start */}", "{/* mcp-tool-catalog:end */}"
    assert text.count(start) == text.count(end) == 1, f"{source}: missing catalog markers"
    catalog = text.split(start, 1)[1].split(end, 1)[0]
    names = re.findall(r"^\| `([^`]+)` \|", catalog, re.MULTILINE)
    assert len(names) == len(expected) and set(names) == expected, f"{source}: common tool catalog drift"
    for upload in ("upload_file", "prepare_file_upload"):
        assert f"`{upload}`" in text, f"{source}: missing connection-specific upload tool"
    for hidden in ("verify_invoice", "verify_domestic_invoice", "enable_invoice_verify", "发票验真", "invoice verification"):
        assert hidden not in text.casefold(), f"{source}: regional capability must remain in tool discovery"


def check_page_inventory(visible: set[str]) -> None:
    """Mintlify serves unlisted pages by URL. Keep retired pages in drafts/."""
    ignored = set((ROOT / ".mintignore").read_text(encoding="utf-8").splitlines())
    assert "drafts/" in ignored, "Retired pages must be excluded in .mintignore"
    # Standalone Markdown guides are advertised in llms.txt, outside the sidebar.
    standalone = {"api-reference/agent-guide.md", "en/api-reference/agent-guide.md"}
    excluded = {".git", ".github", ".agents", ".claude", ".idea", "node_modules", "snippets"}
    excluded.update(rule[:-1] for rule in ignored if rule.endswith("/") and not rule.startswith("#"))
    unlisted = []
    for folder, dirs, files in os.walk(ROOT):
        base = Path(folder).relative_to(ROOT)
        dirs[:] = [name for name in dirs if (base / name).as_posix() not in excluded]
        for name in files:
            if not name.endswith((".mdx", ".md")) or name in {"README.md", "LICENSE.md", "CHANGELOG.md", "CONTRIBUTING.md"}:
                continue
            path = base / name
            if path.as_posix() in ignored or path.as_posix() in standalone:
                continue
            if name.endswith(".draft.mdx") and "*.draft.mdx" in ignored:
                continue
            if path.with_suffix("").as_posix() not in visible:
                unlisted.append(path.as_posix())
    assert not unlisted, f"Pages missing from navigation (move unpublished pages to drafts/): {sorted(unlisted)}"


def check_pages(specs: dict[Path, dict]) -> dict:
    config = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
    visible = set(nav_paths(config["navigation"]))
    check_page_inventory(visible)
    for target in visible:
        if target.startswith(("https://", "http://")):
            continue
        assert any((ROOT / (target + suffix)).is_file() for suffix in (".mdx", ".md")), f"Navigation page missing: {target}"
    pages = []
    for directory in (ROOT, ROOT / "en"):
        for section in ("guide", "sdk", "products", "mcp", "cli", "api-reference"):
            pages.extend((directory / section).rglob("*.mdx"))
        pages.append(directory / "api-reference/agent-guide.md")
    python_blocks = 0
    endpoint_pages = 0
    for page in pages:
        if not page.exists():
            continue
        text = page.read_text(encoding="utf-8")
        check_header_spelling(text, page)
        relative = page.relative_to(ROOT).as_posix()
        if relative.startswith(("cli/", "en/cli/")) or relative in {
            "products/adp-cli.mdx", "en/products/adp-cli.mdx",
            "api-reference/agent-guide.md", "en/api-reference/agent-guide.md",
        }:
            check_cli_region_setup(text, page)
        if relative in {"mcp/tools.mdx", "en/mcp/tools.mdx"}:
            check_mcp_public_catalog(text, page)
        if relative.startswith(("api-reference/", "en/api-reference/")) or relative in {"products/adp-api.mdx", "en/products/adp-api.mdx"}:
            check_tenant_wording(text, page)
        if text.startswith("---\n"):
            metadata = yaml.safe_load(text.split("---", 2)[1]) or {}
            if metadata.get("openapi"):
                spec_name, method, route = metadata["openapi"].split(" ", 2)
                spec = specs[ROOT / spec_name.lstrip("/")]
                assert (method.lower(), route) in paths(spec), f"Broken OpenAPI page: {page}"
                endpoint_pages += 1
        for language, code in re.findall(r"^```([^\n]*)\n(.*?)^```", text, re.M | re.S):
            if language.strip().split(" ")[0] == "python":
                try:
                    ast.parse(code)
                except SyntaxError as error:
                    raise AssertionError(f"Invalid Python example in {page}: {error}") from error
                python_blocks += 1
    return {"endpoint_pages": endpoint_pages, "python_examples": python_blocks, "navigation_pages": len(visible)}


def main() -> int:
    files = sorted([*ROOT.joinpath("api-reference").glob("*.yaml"), *ROOT.joinpath("en/api-reference").glob("*.yaml")])
    results = []
    specs = {}
    for path in files:
        results.append(check_spec(path))
        specs[path] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for cn_path in ROOT.joinpath("api-reference").glob("*.yaml"):
        cn = specs[cn_path]
        en = specs[ROOT / "en/api-reference" / cn_path.name]
        assert paths(cn) == paths(en), f"CN/EN endpoint drift: {cn_path.name}"
        if cn_path.name in {"create-extraction-application.yaml", "create-classification-application.yaml"}:
            for directory, focused in ((cn_path.parent, cn), (ROOT / "en/api-reference", en)):
                assert paths(focused) <= paths(specs[directory / "adp-api.yaml"]), f"Unknown endpoint: {directory / cn_path.name}"
        for route, item in cn["paths"].items():
            for method, operation in item.items():
                if method not in METHODS:
                    continue
                status = success_status(operation)
                en_operation = en["paths"][route][method]
                assert status == success_status(en_operation), f"CN/EN success status drift: {route}"
                cn_response = resolve(cn, operation["responses"][status])
                en_response = resolve(en, en_operation["responses"][status])
                for mime, media in cn_response["content"].items():
                    cn_schema = resolve(cn, media["schema"])
                    en_schema = resolve(en, en_response["content"][mime]["schema"])
                    assert schema_fields(cn, cn_schema) == schema_fields(en, en_schema), f"CN/EN response fields drift: {route}"
                    for name in schema_fields(cn, cn_schema):
                        if name == "data":
                            # Resolve nullable branches as well as allOf before comparing fields.
                            left, right = find_data_schema(cn, cn_schema), find_data_schema(en, en_schema)
                            assert schema_fields(cn, left) == schema_fields(en, right), f"CN/EN data fields drift: {route}"
    pages = check_pages(specs)
    print(json.dumps({"passed": True, "specs": results, "display_operations": sum(result['operations'] for result in results), **pages}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, ValueError, KeyError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
