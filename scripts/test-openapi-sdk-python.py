"""Optionally exercise generated Python SDKs with explicitly supplied fixtures.

Fixtures are JSON with a nonempty ``cases`` array. Each case supplies ``name``,
``method``, the OpenAPI template ``path`` and an object ``response``; optional
fields are ``status_code``, ``path_params`` and ``request_body``. Supply responses
independently of the documentation schema for meaningful contract evidence.
All endpoint calls use MockTransport, never business API network requests.
Reports contain case identifiers and exception types, not response/request data.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import importlib.util
from importlib.metadata import version
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys
from copy import deepcopy
from datetime import datetime
from typing import get_args

import httpx2
import yaml

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "post", "put", "patch", "delete"}


class FixtureInputError(ValueError):
    """A safe, payload-free explanation of unusable fixture input."""


def read_fixtures(path: Path) -> list[dict]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise FixtureInputError("Fixtures must be an existing, readable JSON file") from None
    cases = document.get("cases") if isinstance(document, dict) else None
    if not isinstance(cases, list) or not cases:
        raise FixtureInputError("Fixtures must contain a nonempty cases array")
    names = set()
    for case in cases:
        if not isinstance(case, dict):
            raise FixtureInputError("Each fixture must be an object")
        name = case.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise FixtureInputError("Fixture names must be nonempty, unique strings")
        names.add(name)
        method, path_template = case.get("method"), case.get("path")
        if not isinstance(method, str) or method.lower() not in METHODS:
            raise FixtureInputError("Each fixture needs a supported HTTP method")
        if not isinstance(path_template, str) or not path_template.startswith("/"):
            raise FixtureInputError("Each fixture needs an OpenAPI template path")
        if not isinstance(case.get("response"), dict):
            raise FixtureInputError("Each fixture response must be a JSON object")
        status = case.get("status_code", 200)
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            raise FixtureInputError("Fixture status_code must be an HTTP status integer")
        if not isinstance(case.get("path_params", {}), dict):
            raise FixtureInputError("Fixture path_params must be an object")
    return cases


def declarations_for(spec: dict) -> dict:
    return {(method.upper(), path): operation for path, methods in spec["paths"].items()
            for method, operation in methods.items() if method in METHODS}


def matching_fixtures(spec: dict, fixtures: list[dict]) -> list[dict]:
    declarations = declarations_for(spec)
    return [case for case in fixtures if (case["method"].upper(), case["path"]) in declarations]


def require_coverage(spec: dict, fixtures: list[dict]) -> None:
    declarations = declarations_for(spec)
    covered = {(case["method"].upper(), case["path"]) for case in fixtures} & declarations.keys()
    if covered != declarations.keys():
        raise FixtureInputError(
            f"Independent fixtures must cover all {len(declarations)} main operations; "
            f"matched {len(covered)}"
        )


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


def snake(value: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", value).lower()


def sample_request(schema: dict, spec: dict):
    """Request-only smoke data. Response fixtures never use this function."""
    if "$ref" in schema:
        target = spec
        for part in schema["$ref"][2:].split("/"):
            target = target[part]
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    if "default" in schema:
        return deepcopy(schema["default"])
    for union in ("oneOf", "anyOf"):
        if union in schema:
            branch = next((v for v in schema[union] if v.get("type") != "null"), schema[union][0])
            return sample_request({**{k: v for k, v in schema.items() if k != union}, **branch}, spec)
    result = None
    for part in schema.get("allOf", []):
        value = sample_request(part, spec)
        if isinstance(value, dict):
            result = {**(result or {}), **value}
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next(k for k in kind if k != "null")
    if kind == "object" or "properties" in schema:
        result = result or {}
        for key in schema.get("required", []):
            result[key] = sample_request(schema.get("properties", {}).get(key, {}), spec)
        return result
    if result is not None:
        return result
    if kind == "array":
        return [sample_request(schema.get("items", {}), spec)]
    if kind in {"integer", "number"}:
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return False
    if schema.get("format") == "binary":
        return b"p0 file fixture"
    return "p0-test-value"


def load_package(folder: Path, name: str):
    spec = importlib.util.spec_from_file_location(
        name, folder / "__init__.py", submodule_search_locations=[str(folder)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def semantic_json(value):
    # Generated SDKs may round-trip UTC timestamps as +00:00 instead of Z.
    # Compare their instants, without relaxing any other field or value.
    if isinstance(value, dict):
        return {k: semantic_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [semantic_json(v) for v in value]
    if isinstance(value, str) and re.match(r"^\d{4}-\d\d-\d\dT", value):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
        except ValueError:
            pass
    return value


def run(spec_file: Path, output: Path, fixtures: list[dict], generate: bool) -> dict:
    spec = yaml.safe_load(spec_file.read_text(encoding="utf-8"))
    fixtures = matching_fixtures(spec, fixtures)
    if not fixtures:
        raise FixtureInputError("No fixture matches this specification")
    if generate:
        subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-m", "openapi_python_client", "generate",
             "--path", str(spec_file), "--output-path", str(output), "--meta", "none",
             "--fail-on-warning"], check=True, capture_output=True, text=True
        )
    assert output.is_dir(), output
    syntax_count = 0
    for file in output.rglob("*.py"):
        ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        syntax_count += 1
    package_name = "p0_sdk_" + hashlib.sha256(str(output).encode()).hexdigest()[:12]
    load_package(output, package_name)
    imports = 0
    operations = {}
    for file in output.rglob("*.py"):
        relative = file.relative_to(output).with_suffix("")
        if file.name == "__init__.py":
            continue
        module = importlib.import_module(package_name + "." + ".".join(relative.parts))
        imports += 1
        if hasattr(module, "sync_detailed"):
            operations[file.stem] = module
    auth_class = importlib.import_module(package_name + ".client").AuthenticatedClient
    matched = []
    failures = []
    declarations = declarations_for(spec)
    for case in fixtures:
        try:
            declaration = declarations[(case["method"].upper(), case["path"])]
            operation = declaration["operationId"]
            endpoint = operations[snake(operation)]
            signature = inspect.signature(endpoint.sync_detailed)
            kwargs = {}
            for name, parameter in signature.parameters.items():
                if name == "client":
                    continue
                if name == "tenant_name":
                    kwargs[name] = "p0-test-tenant"
                elif name == "body":
                    model = (endpoint.__dict__[parameter.annotation]
                             if isinstance(parameter.annotation, str) else parameter.annotation)
                    request = declaration["requestBody"]
                    if "$ref" in request:
                        request = spec["components"]["requestBodies"][request["$ref"].split("/")[-1]]
                    media = next(iter(request["content"].values()))
                    request_data = (case["request_body"] if "request_body" in case
                                    else sample_request(media["schema"], spec))
                    models = [model] if hasattr(model, "from_dict") else [t for t in get_args(model) if hasattr(t, "from_dict")]
                    if not models:
                        kwargs[name] = request_data
                        continue
                    for candidate in models:
                        try:
                            kwargs[name] = candidate.from_dict(request_data)
                            break
                        except (KeyError, ValueError):
                            continue
                    else:
                        raise ValueError("No request union branch accepts fixture")
                elif parameter.default is inspect.Parameter.empty:
                    kwargs[name] = case.get("path_params", {}).get(name, "p0-test-" + name)
            received = []

            def handle(request: httpx2.Request):
                assert request.url.host == "p0.local", "No production requests permitted"
                assert request.headers["X-API-KEY"] == "p0-fake-key"
                assert "Authorization" not in request.headers
                assert request.method.lower() == case["method"].lower()
                expected_path = case["path"].replace("{tenant_name}", "p0-test-tenant")
                for key, value in kwargs.items():
                    if key != "body":
                        expected_path = expected_path.replace("{" + key + "}", str(value))
                assert request.url.path == expected_path, "Request path mismatch"
                if "body" in kwargs and "application/json" in request.headers.get("content-type", ""):
                    actual_body = json.loads(request.content)
                    expected_body = (kwargs["body"].to_dict() if hasattr(kwargs["body"], "to_dict")
                                     else kwargs["body"])
                    assert actual_body == expected_body, "Request body mismatch"
                    for key, value in case.get("request_body", {}).items():
                        assert actual_body[key] == value, "Fixture request field mismatch"
                received.append(True)
                return httpx2.Response(case.get("status_code", 200), json=case["response"])

            client = auth_class(
                base_url="https://p0.local", token="p0-fake-key", prefix="",
                auth_header_name="X-API-KEY", raise_on_unexpected_status=True,
                httpx_args={"transport": httpx2.MockTransport(handle), "trust_env": False}
            )
            with client:
                response = endpoint.sync_detailed(client=client, **kwargs)
            assert len(received) == 1
            assert response.parsed is not None, case["name"]
            decoded = response.parsed.to_dict()
            assert semantic_json(decoded) == semantic_json(case["response"]), "Response round-trip mismatch"
            matched.append({"case": case["name"], "operation_id": operation,
                            "parsed_model": type(response.parsed).__name__, "round_trip": True})
        except Exception as error:
            failures.append({"case": case["name"], "error_type": type(error).__name__})
    expected_operations = sum(
        method in METHODS for path in spec["paths"].values() for method in path
    )
    assert len(operations) == expected_operations, (len(operations), expected_operations)
    return {
        "spec": display_path(spec_file),
        "sha256": hashlib.sha256(spec_file.read_bytes()).hexdigest(),
        "generated_this_run": generate,
        "generated_python_files": syntax_count, "imported_modules": imports,
        "operations": len(operations), "runtime_cases": matched, "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "temp/p0-python-sdk")
    parser.add_argument("--fixtures", type=Path, required=True,
                        help="Explicit independent response fixture JSON; never bundled with this repository.")
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--require-fixtures", action="store_true",
                        help="Fail unless independent backend fixtures cover all 48 main operations.")
    args = parser.parse_args()
    fixtures = read_fixtures(args.fixtures)
    selected_specs = []
    skipped_specs = []
    for language, directory in (("cn", "api-reference"), ("en", "en/api-reference")):
        for spec_file in sorted((ROOT / directory).glob("*.yaml")):
            spec = yaml.safe_load(spec_file.read_text(encoding="utf-8"))
            if args.require_fixtures and spec_file.name == "adp-api.yaml":
                require_coverage(spec, fixtures)
            if matching_fixtures(spec, fixtures):
                selected_specs.append((language, spec_file))
            else:
                skipped_specs.append(display_path(spec_file))
    if not selected_specs:
        raise FixtureInputError("No fixture matches any current specification operation")
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for language, spec_file in selected_specs:
        folder = args.output / (language + "_" + spec_file.stem.replace("-", "_"))
        try:
            results.append(run(spec_file, folder, fixtures, args.generate))
        except Exception as error:
            results.append({"spec": display_path(spec_file), "runtime_cases": [],
                            "failures": [{"case": "sdk_setup", "error_type": type(error).__name__}]})
    report = {"passed": not any(r["failures"] for r in results),
              "generator": "openapi-python-client " + version("openapi-python-client"),
              "business_network_requests": 0, "fixture_cases_available": len(fixtures),
              "specs_without_matching_fixtures": skipped_specs, "results": results}
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except FixtureInputError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:
        # Exceptions from generated parsers can contain the complete fixture.
        raise SystemExit(f"SDK probe failed: {type(error).__name__}") from None
