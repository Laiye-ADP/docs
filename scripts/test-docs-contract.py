"""Offline contract regression tests using only checked-in public schemas.

All instance data below is anonymous, synthetic test data. These checks exercise
schema constraints and regression guards, not production response correctness or
SDK runtime acceptance. No backend checkout, private captures, or API Key is used.
"""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
import re
from pathlib import Path
import unittest

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.util.spec_from_file_location(
    "docs_contract_validator", ROOT / "scripts/validate-docs-contract.py"
)
contract = importlib.util.module_from_spec(loader)
loader.loader.exec_module(contract)

EXPECTED = {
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
ACKS = {
    "createDocumentExtractTask", "createDocumentRecognizeTask",
    "createDocumentConvertTask",
}
SYNTHETIC_DATA = {
    "DocumentExtractData": {"task_id": "test-task", "status": 4, "extraction_result": []},
    "DocumentRecognizeData": {"task_id": "test-task", "status": 4, "doc_recognize_result": []},
    "DocumentConvertData": {
        "task_id": "test-task", "img_detail_list": [], "total_num": 0,
        "metadata": {}, "file_type": "pdf", "source_file_type": "pdf",
        "spreadsheet_manifest_file_id": "", "spreadsheet_manifest_url": "",
        "view_type": "", "page_count": 0, "sheet_count": 0,
        "logical_unit_count": 0, "document_contents": [], "document_details": [],
        "warnings": [], "billing": {},
    },
    "AppDocClassifyResponse": {
        "task_id": "test-task", "status": "success", "app_id": "test-app",
        "config_version": "test-version", "segments": [], "unclassified_pages": [],
    },
    "AppDocRoutedResponse": {
        "task_id": "test-task", "status": "partial_success",
        "extraction_result": [], "unclassified_pages": [],
    },
}


def operations(spec):
    return {operation["operationId"]: operation
            for item in spec["paths"].values()
            for method, operation in item.items() if method in contract.METHODS}


def response_schema(spec, operation_id):
    operation = operations(spec)[operation_id]
    response = contract.resolve(spec, operation["responses"][contract.success_status(operation)])
    return response["content"]["application/json"]["schema"]


def instance_validator(spec, schema):
    # Keep inline schemas and local references in one resource base.
    uri = "urn:adp-offline-contract-test"
    resource = Resource.from_contents({
        "$schema": Draft202012Validator.META_SCHEMA["$id"], **spec,
        "$defs": {**spec.get("$defs", {}), "contract_test": schema},
    })
    return Draft202012Validator(
        {"$ref": uri + "#/$defs/contract_test"},
        registry=Registry().with_resource(uri, resource),
    )


def replace_extract_binding(spec, replacement):
    data = contract.find_data_schema(spec, response_schema(spec, "extractDocument"))
    data.clear()
    data.update(replacement)


def required_type_tag(spec):
    model = spec["components"]["schemas"]["DocumentExtractData"]
    model["properties"]["response_type"] = {"type": "string", "const": "extract"}
    model.setdefault("required", []).append("response_type")


def result_mutations():
    mutations = [
        ("extract_bound_to_recognition", lambda spec: replace_extract_binding(spec, {
            "anyOf": [{"$ref": "#/components/schemas/DocumentRecognizeData"}, {"enum": [None]}],
        })),
        ("five_result_models_in_one_of", lambda spec: replace_extract_binding(spec, {
            "oneOf": [{"$ref": "#/components/schemas/" + model}
                      for model in sorted(set(EXPECTED.values()))],
        })),
        ("nullable_result_removed", lambda spec: replace_extract_binding(spec, {
            "$ref": "#/components/schemas/DocumentExtractData",
        })),
        ("fabricated_discriminator", lambda spec: replace_extract_binding(spec, {
            "anyOf": [{"$ref": "#/components/schemas/DocumentExtractData"}, {"enum": [None]}],
            "discriminator": {"propertyName": "response_type"},
        })),
        ("fabricated_required_type_tag", required_type_tag),
        ("extract_status_changed_to_string", lambda spec:
         spec["components"]["schemas"]["DocumentExtractData"]["properties"].__setitem__(
             "status", {"type": "string", "enum": ["pending", "running", "success", "failed"]})),
        ("classification_status_changed_to_integer", lambda spec:
         spec["components"]["schemas"]["AppDocClassifyResponse"]["properties"].__setitem__(
             "status", {"type": "integer", "enum": [0, 1, 2, 4, 5, 6]})),
        ("routing_partial_success_removed", lambda spec:
         spec["components"]["schemas"]["AppDocRoutedResponse"]["properties"]["status"].__setitem__(
             "enum", ["pending", "running", "success", "failed"])),
        ("conversion_fabricated_common_status", lambda spec:
         spec["components"]["schemas"]["DocumentConvertData"]["properties"].__setitem__(
             "status", {"type": "integer"})),
    ]
    for operation_id in sorted(ACKS):
        def replace_ack(spec, operation_id=operation_id):
            operations(spec)[operation_id]["responses"]["200"] = {
                "$ref": "#/components/responses/DocumentExtractResponse",
            }
        mutations.append((operation_id + "_claims_final_result", replace_ack))
    return mutations


class DocsContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = {
            language: yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
            for language, path in (("cn", "api-reference/adp-api.yaml"),
                                   ("en", "en/api-reference/adp-api.yaml"))
        }

    def test_application_updates_use_app_id_for_all_four_forms(self):
        for lang, spec in self.specs.items():
            with self.subTest(lang=lang):
                components = spec["components"]
                schemas = components["schemas"]
                media = components["requestBodies"]["ExtractionAppUpdateRequest"]["content"]["application/json"]
                branches = contract.resolve(spec, media["schema"])["anyOf"]
                self.assertEqual(len(branches), 4)
                for branch in branches:
                    form = contract.resolve(spec, branch)
                    self.assertIn("app_id", form["required"])
                    self.assertNotIn("ai_function", form["properties"])
                    # Nested alternatives create duplicate request tabs in the playground.
                    self.assertNotIn("anyOf", form)
                    # The playground needs a blank initial ID to retain the selected request tab.
                    self.assertEqual(form["properties"]["app_id"]["x-default"], "")
                self.assertIn("ai_function", schemas["ClassificationAppCreateRequest"]["properties"])
                classifier = instance_validator(spec, schemas["ClassificationAppUpdateRequest"])
                for base in ({"app_id": "a"}, {"app_id": "a", "config_version": "v1"}):
                    self.assertFalse(classifier.is_valid(base))
                    classifier.validate({**base, "app_name": "New name"})
                    classifier.validate({**base, "description": ""})
                    classifier.validate({**base, "enable_page_segmentation": False})
                validator = instance_validator(spec, media["schema"])
                for example in media["examples"].values():
                    self.assertNotIn("ai_function", example["value"])
                    validator.validate(example["value"])
                validator.validate({"app_id": "test", "enable_page_segmentation": False})
                custom = media["examples"]["presetCustomFields"]["value"]
                table, column = custom["custom_table_fields"]
                self.assertEqual(column["field_parent_id"], table["field_key"])
                self.assertTrue(media["examples"]["resetPresetFields"]["value"]["reset_fields"])
                preset = schemas["PresetAppUpdateRequest"]
                fields = set(preset["properties"]) - {"app_id", "reset_fields"}
                self.assertTrue(fields <= set(schemas["AppConfigData"]["properties"]))
                self.assertNotIn("reset_fields", schemas["AppConfigData"]["properties"])
                validate_preset = instance_validator(spec, preset)
                reset = {"app_id": "test", "reset_fields": True}
                validate_preset.validate(reset)
                validate_preset.validate({**reset, "document_type": "receipt", "enable_highlight": False})
                for key in ("enabled_field_keys", "custom_fields", "custom_table_fields"):
                    self.assertFalse(validator.is_valid({**reset, key: []}))
                    validate_preset.validate({**reset, "reset_fields": False, key: []})
                for value in ("true", 1, None):
                    self.assertFalse(validator.is_valid({**reset, "reset_fields": value}))
                validate_preset.validate({"app_id": "test", "custom_fields": [], "enable_multi_ticket": False})
                for invalid in ({"document_type": "receipt"}, {"custom_fields": None}, {"enable_multi_ticket": 1}):
                    self.assertFalse(validate_preset.is_valid({"app_id": "test", **invalid}))

    def test_application_catalog_filters_and_list_page(self):
        base = "/open/agentic_doc_processor/{tenant_name}/v1/"
        for lang, spec in self.specs.items():
            with self.subTest(lang=lang):
                prefix = "en/" if lang == "en" else ""
                path = ROOT / prefix / "api-reference/adp-api/application-management/list-applications.mdx"
                metadata = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
                self.assertEqual(metadata["openapi"], f"/{prefix}api-reference/adp-api.yaml GET {base}app-catalog")
                self.assertNotIn(base + "app-list", spec["paths"])

                op = spec["paths"][base + "app-catalog"]["get"]
                query = {p["name"]: p["schema"] for p in op["parameters"] if p.get("in") == "query"}
                self.assertEqual(set(query), {"engine_type", "source", "app_name", "document_type",
                                              "with_output_schema", "offset", "limit"})
                self.assertEqual(set(query["engine_type"]["enum"]),
                                 {"extract", "parse", "classify", "workflow", "document"})
                self.assertNotIn("default", query["engine_type"])
                self.assertEqual(set(query["source"]["enum"]), {"all", "preset", "custom"})
                self.assertEqual(query["source"]["default"], "all")
                self.assertEqual(query["limit"]["maximum"], 1000)

                media = op["responses"]["200"]["content"]["application/json"]
                validator = instance_validator(spec, media["schema"])
                result = deepcopy(media["example"])
                validator.validate(result)
                workflow = {"app_id": "test-app", "app_name": "Approval", "source": "custom",
                            "engine_type": "workflow", "ai_function": 1501}
                result["data"]["list"] = [workflow]
                validator.validate(result)
                workflow["engine_type"] = "document"
                self.assertFalse(validator.is_valid(result))
                workflow["engine_type"] = "workflow"
                workflow["id"] = workflow.pop("app_id")
                self.assertFalse(validator.is_valid(result))

    def test_template_detail_includes_predefined_fields_without_query_flags(self):
        path = "/open/agentic_doc_processor/{tenant_name}/v1/app-manage/templates/{template_key}"
        for lang, spec in self.specs.items():
            with self.subTest(lang=lang):
                op = spec["paths"][path]["get"]
                params = [contract.resolve(spec, p) for p in op["parameters"]]
                key = next(p for p in params if p["name"] == "template_key")
                self.assertTrue(key["required"])
                self.assertEqual(key["in"], "path")
                self.assertFalse(any(p["in"] == "query" for p in params))
                media = op["responses"]["200"]["content"]["application/json"]
                validator = instance_validator(spec, media["schema"])
                validator.validate(media["example"])
                item = media["example"]["data"]
                self.assertEqual(item["template_key"], "purchase-order")
                columns = item["output_schema"]["properties"]["line_items"]["items"]["properties"]
                self.assertIn("line_items_delivery_date", columns)
                missing = deepcopy(media["example"])
                del missing["data"]["output_schema"]
                self.assertFalse(validator.is_valid(missing))
                self.assertIn("404", op["responses"])

    def test_delivery_note_catalog_matches_template_market(self):
        spec = importlib.util.spec_from_file_location("agent_guide", ROOT / "scripts/generate-agent-guide.py")
        guide = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guide)
        for en, prefix in ((False, ""), (True, "en/")):
            with self.subTest(en=en):
                link = f"(/{prefix}guide/extraction/delivery-notes)"
                market = ROOT / prefix / "api-reference/template-market.mdx"
                rows = [line for line in market.read_text(encoding="utf-8").splitlines() if link in line]
                self.assertEqual(len(rows), 1)
                label = rows[0].split("|")[1].strip()
                copy_ids = re.findall(r'data-copy-app-id="([^"]+)"', rows[0])
                self.assertEqual(len(copy_ids), 1)
                entries = [entry for entry in guide.preset_catalog(en) if entry["app_id"] == copy_ids[0]]
                self.assertEqual([entry["label"] for entry in entries], [label])
                example = {"app_id": copy_ids[0], "file_url": "https://example.com/delivery-note.pdf"}
                main = self.specs["en" if en else "cn"]
                for operation_id in ("extractDocument", "createDocumentExtractTask"):
                    body = contract.resolve(main, operations(main)[operation_id]["requestBody"])
                    instance_validator(main, body["content"]["application/json"]["schema"]).validate(example)

    def test_note_guides_use_shared_extraction_pages(self):
        docs = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
        pages = set(contract.nav_paths(docs["navigation"]))
        redirects = {rule["source"]: rule["destination"] for rule in docs["redirects"]}
        for prefix, headings in (("", ["预定义抽取字段", "支持参数配置"]),
                                 ("en/", ["Predefined fields", "Settings"])):
            with self.subTest(prefix=prefix):
                base = prefix + "api-reference/adp-api/document-extraction/"
                sync = base + "extract-document"
                reference = (ROOT / (sync + ".mdx")).read_text(encoding="utf-8")
                for slug in ("delivery-notes", "receiving-notes"):
                    guide = prefix + "guide/extraction/" + slug
                    self.assertIn(guide, pages)
                    text = (ROOT / (guide + ".mdx")).read_text(encoding="utf-8")
                    self.assertEqual(re.findall(r"^#{2,6} (.+)$", text, re.MULTILINE), headings, guide)
                    self.assertNotIn("```json", text, guide)
                    self.assertIn(f"(/{sync})", text)
                    self.assertIn(f"(/{guide})", reference)

                old = prefix + "api-reference/preset-delivery-notes"
                self.assertFalse(any(page.startswith(old) for page in pages))
                self.assertEqual(redirects["/" + old], f"/{prefix}guide/extraction/delivery-notes")
                for legacy, shared in (
                    ("extract-delivery-note", "extract-document"),
                    ("create-delivery-note-extract-task", "create-document-extract-task"),
                    ("query-delivery-note-extract-task", "query-document-extract-task"),
                ):
                    page = base + shared
                    self.assertIn(page, pages)
                    if page != sync:
                        self.assertIn(f"(/{page})", reference)
                    self.assertEqual(redirects[f"/{old}/{legacy}"], "/" + page)

    def test_generated_categories_can_be_created_and_updated(self):
        docs = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                schemas = spec["components"]["schemas"]
                op = operations(spec)["generateClassificationFieldConfig"]
                self.assertEqual(op["security"], [{"ApiKeyAuth": []}])
                request = instance_validator(spec, schemas["ClassifyConfigGenerateRequest"])
                url = {"file_url": "https://files.example.com/invoice.pdf"}
                encoded = {"file_base64": "YWJj"}
                request.validate(url)
                request.validate({**encoded, "prompt": "x" * 3000})
                for invalid in ({}, {**url, **encoded}, {**encoded, "prompt": "x" * 3001},
                                {"prompt": "invoice"}, {**url, "app_id": "a"}):
                    self.assertFalse(request.is_valid(invalid))
                sample = spec["components"]["responses"]["ClassifyConfigGenerateResponse"]
                result = sample["content"]["application/json"]["example"]
                instance_validator(spec, schemas["ClassifyConfigGenerateResponse"]).validate(result)
                data = result["data"]
                instance_validator(spec, schemas["ClassificationAppCreateRequest"]).validate(
                    {"ai_function": 1426, "app_name": "Example", **data})
                update = instance_validator(spec, schemas["ClassificationAppUpdateRequest"])
                update.validate({"app_id": "a", "config_version": "v1", **data})
                self.assertFalse(update.is_valid({"app_id": "a", "config_version": "v1"}))
                pages = list(contract.nav_paths(docs["navigation"]))
                prefix = "en/" if language == "en" else ""
                base = prefix + "api-reference/adp-api/application-management/"
                self.assertEqual(pages[pages.index(base + "generate-extraction-field-config") + 1],
                                 base + "generate-classification-field-config")

    def test_classification_segmentation_switch(self):
        flag = "enable_page_segmentation"
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                schemas = spec["components"]["schemas"]
                for name in ("ClassificationAppCreateRequest", "ClassificationAppUpdateRequest",
                             "ClassificationAppResponse"):
                    schema = schemas[name]
                    switch = schema["properties"][flag]
                    self.assertEqual(switch["type"], "boolean")
                    if name == "ClassificationAppCreateRequest":
                        self.assertIs(switch["default"], False)
                    elif name == "ClassificationAppUpdateRequest":
                        self.assertNotIn("default", switch)
                    else:
                        self.assertNotIn(flag, schema.get("required", []))
                update = instance_validator(spec, schemas["ClassificationAppUpdateRequest"])
                for value in (True, False):
                    update.validate({"app_id": "demo", flag: value})
                for value in (None, "true", 1):
                    self.assertFalse(update.is_valid({"app_id": "demo", flag: value}))
                request = instance_validator(spec, schemas["AppDocClassifyRequest"])
                payload = {"app_id": "demo", "file_url": "https://example.com/example.pdf"}
                request.validate(payload)
                self.assertNotIn("default", schemas["AppDocClassifyRequest"]["properties"][flag])
                for value in (True, False):
                    request.validate({**payload, flag: value, "model_params": {"pages": [1]}})
                for value in (None, "true", 1):
                    self.assertFalse(request.is_valid({**payload, flag: value}))
                for name in ("classifyDocument", "createClassificationTask"):
                    media = operations(spec)[name]["requestBody"]["content"]["application/json"]
                    self.assertEqual(media["schema"]["$ref"], "#/components/schemas/AppDocClassifyRequest")
                    request.validate(media["example"])
                    self.assertIs(media["example"][flag], True)
                self.assertFalse(request.is_valid({**payload, "model_params": {flag: True}}))

    def test_classification_navigation_and_scenario_links(self):
        docs = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
        redirects = {r["source"]: r["destination"] for r in docs["redirects"]}

        def groups(node):
            if isinstance(node, dict):
                if "group" in node:
                    yield node
                for child in node.values():
                    yield from groups(child)
            elif isinstance(node, list):
                for child in node:
                    yield from groups(child)

        for prefix in ("", "en/"):
            with self.subTest(prefix=prefix):
                base = prefix + "api-reference/adp-api/document-classification/"
                pages = [base + name for name in (
                    "classify-document", "create-classification-task", "query-classification-task",
                    "cancel-classification-task",
                )]
                group, = (g for g in groups(docs["navigation"]) if pages[0] in g.get("pages", []))
                self.assertNotIn("root", group)
                self.assertEqual(group["pages"], pages)
                self.assertEqual(redirects["/" + base + "overview"], "/" + prefix + "guide/classification")
                guide = (ROOT / prefix / "guide/classification.mdx").read_text(encoding="utf-8")
                table = guide.split("\n| ", 1)[1].split("\n\n", 1)[0]
                anchors = re.findall(r"^\| \[[^\]]+\]\(#([^)]+)\) \|", table, re.M)
                self.assertEqual(len(anchors), 4)
                self.assertEqual(len(set(anchors)), 4)
                headings = re.findall(r"^#{2,4} (.+)$", guide, re.M)
                targets = {h.lower().replace(" ", "-") for h in headings}
                self.assertTrue(set(anchors) <= targets, anchors)

    def test_classification_region_examples(self):
        for language, spec in self.specs.items():
            schemas = spec["components"]["schemas"]
            for name in ("classifyDocument", "queryClassificationTask"):
                with self.subTest(language=language, operation=name):
                    media = operations(spec)[name]["responses"]["200"]["content"]["application/json"]
                    validate = instance_validator(spec, media["schema"])
                    examples = {k: contract.resolve(spec, v)["value"]
                                for k, v in media["examples"].items()}
                    for value in examples.values():
                        validate.validate(value)
                    pages = examples["example"]["data"]
                    self.assertEqual(pages["granularity"], "page")
                    self.assertTrue(all("page_regions" not in item for item in pages["segments"]))
                    regions_only = examples["mixed"]["data"]
                    self.assertEqual(regions_only["granularity"], "mixed")
                    self.assertTrue(all(item["page_regions"] for item in regions_only["segments"]))
                    mixed = examples["pagesAndRegions"]["data"]
                    self.assertEqual(mixed["unclassified_pages"], [5])
                    self.assertEqual([s["pages"] for s in mixed["segments"]], [[1, 2], [3], [4], [4]])
                    self.assertEqual(mixed["granularity"], "mixed")
                    self.assertTrue(any("page_regions" not in item for item in mixed["segments"]))
                    regions = [r for item in mixed["segments"] for r in item.get("page_regions", [])]
                    self.assertEqual([r["page"] for r in regions], [4, 4])
                    self.assertNotEqual(regions[0]["bbox_2d"], regions[1]["bbox_2d"])
            with self.subTest(language=language):
                region = instance_validator(spec, schemas["ClassificationPageRegion"])
                region.validate({"page": 1, "bbox_2d": [0, 0, 1000, 1000]})
                self.assertFalse(region.is_valid({"page": 0, "bbox_2d": [0, 0, 20, 30]}))
                for box in ([0, 0, 1], [0, 0, 1, 2, 3], [-1, 0, 10, 10],
                            [0, 0, 1001, 10], [0, 0, 3.5, 10]):
                    self.assertFalse(region.is_valid({"page": 1, "bbox_2d": box}))

    def test_document_operation_bindings(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                self.assertEqual(contract.document_response_bindings(spec), EXPECTED)
                self.assertEqual(contract.check_document_response_routing(spec), 15)

    def test_document_cancellation_pages(self):
        docs = json.loads((ROOT / "docs.json").read_text(encoding="utf-8"))
        pages = list(contract.nav_paths(docs["navigation"]))
        for language, spec in self.specs.items():
            prefix = "en/" if language == "en" else ""
            for group, slug, action in (
                ("extraction", "document-extract", "extract"),
                ("parsing", "document-recognize", "recognize"),
                ("classification", "classification", "classify"),
            ):
                with self.subTest(language=language, group=group):
                    base = f"{prefix}api-reference/adp-api/document-{group}/"
                    query = base + f"query-{slug}-task"
                    cancel = base + f"cancel-{slug}-task"
                    self.assertEqual(pages[pages.index(query) + 1], cancel)
                    route = "/open/agentic_doc_processor/{tenant_name}/v1/app/doc/" + action + "/cancel/task/{task_id}"
                    self.assertNotIn("requestBody", spec["paths"][route]["post"])
                    page = (ROOT / (cancel + ".mdx")).read_text(encoding="utf-8")
                    meta = yaml.safe_load(page.split("---", 2)[1])
                    self.assertEqual(meta["openapi"], f"/{prefix}api-reference/adp-api.yaml POST {route}")
                    for source in (query, base + f"create-{slug}-task"):
                        body = (ROOT / (source + ".mdx")).read_text(encoding="utf-8").split("---", 2)[2]
                        self.assertIn(f"](/{cancel})", body)
                        self.assertNotIn("/cancel/task/", body)

    def test_credit_failure_examples(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                directory = ROOT / ("en" if language == "en" else "") / "api-reference"
                page = (directory / "error-codes.mdx").read_text(encoding="utf-8")
                heading = "Insufficient credits" if language == "en" else "积分不足"
                section = page.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
                request, task = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", section, re.S)]
                self.assertEqual(request["code"], "http_server_error")
                self.assertTrue(request["message"])
                self.assertEqual(task["code"], "success")
                self.assertEqual(task["data"]["status"], 5)
                self.assertEqual(task["data"]["message"], request["message"])
                instance_validator(spec, response_schema(spec, "recognizeDocument")).validate(request)
                for operation in ("extractDocument", "queryDocumentExtractTask", "queryDocumentRecognizeTask"):
                    instance_validator(spec, response_schema(spec, operation)).validate(task)

    def test_document_cancellation_responses(self):
        for language, spec in self.specs.items():
            failure = {
                "code": "http_server_error", "tips": None,
                "message": "任务结果不存在" if language == "cn" else "task result is not found",
            }
            detail = {
                "code": "TASK_NOT_AVAILABLE", "retryable": False,
                "fix": "请核对任务 ID 和账号。" if language == "cn" else "Check the task ID and account.",
            }
            for operation_id in ("cancelDocumentExtractTask", "cancelDocumentRecognizeTask", "cancelDocumentClassifyTask"):
                with self.subTest(language=language, operation=operation_id):
                    responses = operations(spec)[operation_id]["responses"]
                    media = contract.resolve(spec, responses["200"])["content"]["application/json"]
                    validator = instance_validator(spec, media["schema"])
                    validator.validate(media["example"])
                    validator.validate(failure)
                    validator.validate({**failure, "error": detail})
                    self.assertFalse(validator.is_valid({"code": "success", "message": ""}))
                    self.assertFalse(validator.is_valid({"code": "success", "data": {}}))
                    for bad in ({"retryable": True}, {"fix": " "}, {"code": "unknown"}):
                        self.assertFalse(validator.is_valid({**failure, "error": {**detail, **bad}}))

    def test_workflow_run_file_requires_only_url(self):
        run = "/open/agentic_engine/laiye/v1/app/run"
        app = {"application_id": "test-app"}
        file = {"url": "https://files.example.com/report.pdf"}
        details = {"name": "report.pdf", "mime_type": "application/pdf"}
        for language, spec in self.specs.items():
            for path in (run, run + "/create/task"):
                with self.subTest(language=language, path=path):
                    body = contract.resolve(spec, spec["paths"][path]["post"]["requestBody"])
                    validator = instance_validator(spec, body["content"]["application/json"]["schema"])
                    validator.validate(app)
                    validator.validate({**app, "files": [file]})
                    validator.validate({**app, "files": [file, {**file, **details}]})
                    self.assertFalse(validator.is_valid({**app, "files": [file, details]}))
                    for key in details:
                        validator.validate({**app, "files": [{**file, key: details[key]}]})
                        self.assertFalse(validator.is_valid({**app, "files": [{**file, key: None}]}))

    def test_upload_and_classification_file_limits(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                upload = spec["paths"]["/open/agentic_engine/laiye/files/upload"]["post"]
                self.assertIn("200 MiB", upload["description"])
                chunk = spec["components"]["schemas"]["FileUploadRequest"]["properties"]["chunk"]
                self.assertIn("209,715,200", chunk["description"])
                ops = operations(spec)
                for name in (
                    "classifyDocument", "createClassificationTask",
                    "extractRoutedDocument", "createRoutedExtractionTask",
                    "generateClassificationFieldConfig",
                ):
                    with self.subTest(operation=name):
                        self.assertIn("100 MiB", ops[name]["description"])
                        self.assertIn("260", ops[name]["description"])

    def test_classification_and_routing_require_one_file(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                url = {"file_url": "https://files.example.com/input.pdf"}
                raw = {"file_base64": "JVBERi0xLjQK"}
                for operation_id, identity in (
                    ("classifyDocument", {"app_id": "test-app"}),
                    ("createClassificationTask", {"app_id": "test-app"}),
                    ("extractRoutedDocument", {"app_ids": ["test-app"]}),
                    ("createRoutedExtractionTask", {"app_ids": ["test-app"]}),
                ):
                    body = contract.resolve(spec, operations(spec)[operation_id]["requestBody"])
                    validator = instance_validator(spec, body["content"]["application/json"]["schema"])
                    with self.subTest(operation=operation_id):
                        for source in (url, raw, {**url, "file_base64": None}):
                            validator.validate({**identity, **source})
                        for source in ({}, {**url, **raw}, {"file_url": " "}, {"file_base64": ""},
                                       {"file_url": None, "file_base64": None}):
                            self.assertFalse(validator.is_valid({**identity, **source}))

    def test_validation_examples_reference_real_query_parameters(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                for operation_id, operation in operations(spec).items():
                    response = contract.resolve(spec, operation["responses"].get("422", {}))
                    media = response.get("content", {}).get("application/json", {})
                    if "example" not in media:
                        continue
                    with self.subTest(operation=operation_id):
                        instance_validator(spec, media["schema"]).validate(media["example"])
                        params = [contract.resolve(spec, item) for item in operation.get("parameters", [])]
                        if media["schema"].get("$ref") == "#/components/schemas/CalibrationErrorResponse":
                            self.assertEqual(media["example"]["error"]["path"], "tables.items[0].quantity")
                            continue
                        for error in media["example"]["detail"]:
                            loc = error["loc"]
                            if loc[0] == "query":
                                self.assertIn(loc[1], [p["name"] for p in params if p["in"] == "query"])

    def test_high_speed_field_limits(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                schemas = spec["components"]["schemas"]

                def field(key):
                    return {"field_name": key, "field_key": key, "field_type": "string"}

                def fields(text, tables, columns=1):
                    return [field(f"f{i}") for i in range(text)] + [
                        {**field(f"table{i}"), "field_type": "table",
                         "sub_fields": [field(f"c{i}_{j}") for j in range(columns)]}
                        for i in range(tables)
                    ]

                for name in ("HighSpeedExtractionAppCreateRequest", "HighSpeedExtractionAppUpdateRequest"):
                    validator = instance_validator(spec, schemas[name]["properties"]["extract_fields"])
                    with self.subTest(model=name):
                        validator.validate(fields(51, 0))
                        validator.validate(fields(100, 10, 30))
                        for invalid in (fields(101, 0), fields(0, 11), fields(0, 1, 31)):
                            self.assertFalse(validator.is_valid(invalid))

    def test_classification_mixed_segment_bounds(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                schemas = spec["components"]["schemas"]
                standalone = instance_validator(spec, schemas["AppDocClassifyResponse"])
                region = {"page": 1, "bbox_2d": [20, 30, 950, 400]}
                mixed = {**SYNTHETIC_DATA["AppDocClassifyResponse"], "granularity": "mixed",
                         "segments": [{"category_key": "invoice", "category_name": "Invoice",
                                       "pages": [1], "page_regions": [region]}]}
                standalone.validate(mixed)
                region["bbox_2d"][2] = 1001
                self.assertFalse(standalone.is_valid(mixed))

    def test_routed_in_page_switch(self):
        flag = "enable_page_segmentation"
        for language, spec in self.specs.items():
            params = spec["components"]["schemas"]["RoutedExtractionModelParams"]
            self.assertIs(params["properties"][flag]["default"], False)
            for name in ("extractRoutedDocument", "createRoutedExtractionTask"):
                with self.subTest(language=language, operation=name):
                    body = contract.resolve(spec, operations(spec)[name]["requestBody"])
                    media = body["content"]["application/json"]
                    request = instance_validator(spec, media["schema"])
                    examples = {k: contract.resolve(spec, v)["value"] for k, v in media["examples"].items()}
                    for value in examples.values():
                        request.validate(value)
                    self.assertEqual(examples["mixed"]["model_params"], {"pages": [2], flag: True})
                    base = {"app_ids": ["invoice"], "file_url": "https://files.example.com/invoices.pdf"}
                    request.validate(base)
                    request.validate({**base, "model_params": {flag: False}})
                    self.assertFalse(request.is_valid({**base, flag: True}))
                    for invalid in (None, 0, 1, "true", "false"):
                        self.assertFalse(request.is_valid({**base, "model_params": {flag: invalid}}))

    def test_routed_page_and_region_results(self):
        for language, spec in self.specs.items():
            for name in ("extractRoutedDocument", "queryRoutedExtractionTask"):
                with self.subTest(language=language, operation=name):
                    media = operations(spec)[name]["responses"]["200"]["content"]["application/json"]
                    response = instance_validator(spec, media["schema"])
                    examples = {k: contract.resolve(spec, v)["value"] for k, v in media["examples"].items()}
                    for value in examples.values():
                        response.validate(value)
                    whole = examples["example"]["data"]
                    self.assertEqual(whole["granularity"], "page")
                    for group in whole["extraction_result"]:
                        for item in group["object_values"]:
                            self.assertNotIn("page_regions", item)
                    mixed = examples["mixed"]["data"]
                    self.assertEqual(mixed["granularity"], "mixed")
                    left, right = mixed["extraction_result"][0]["object_values"]
                    self.assertEqual([left["pages"], right["pages"]], [[2], [2]])
                    regions = [doc["page_regions"][0] for doc in (left, right)]
                    self.assertEqual([r["page"] for r in regions], [2, 2])
                    self.assertNotEqual(regions[0]["bbox_2d"], regions[1]["bbox_2d"])
                    schemas = spec["components"]["schemas"]
                    routed = instance_validator(spec, schemas["AppDocRoutedResponse"])
                    self.assertFalse(routed.is_valid({**mixed, "granularity": "region"}))
                    document = instance_validator(spec, schemas["RoutedDocument"])
                    for invalid in (None, [], [{"page": 2, "bbox_2d": [0, 0, 1001, 50]}]):
                        self.assertFalse(document.is_valid({**left, "page_regions": invalid}))

    def test_routed_usage_is_optional_and_only_for_terminal_results(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                create = operations(spec)["createRoutedExtractionTask"]
                receipt = create["responses"]["200"]["content"]["application/json"]
                self.assertNotIn("usage", contract.schema_fields(spec, receipt["schema"]))
                self.assertNotIn("usage", receipt["examples"]["example"]["value"])
            for name in ("extractRoutedDocument", "queryRoutedExtractionTask"):
                with self.subTest(language=language, operation=name):
                    media = operations(spec)[name]["responses"]["200"]["content"]["application/json"]
                    check = instance_validator(spec, media["schema"])
                    examples = {k: contract.resolve(spec, v)["value"] for k, v in media["examples"].items()}
                    for example in examples.values():
                        check.validate(example)
                        check.validate({key: val for key, val in example.items() if key != "usage"})
                    self.assertEqual(examples["mixed"]["usage"]["num_pages"], 1)
                    self.assertEqual(examples["partialSuccess"]["usage"]["settlement_status"], "pending")
                    example = examples["example"]
                    settled = example["usage"]
                    self.assertEqual(settled["settlement_status"], "settled")
                    self.assertEqual(sum(settled["billing_breakdown"].values()), settled["credits_consumed"])
                    for status in ("pending", "running"):
                        self.assertFalse(check.is_valid({**example, "data": {"task_id": "t", "status": status}}))
                    for status in ("success", "partial_success", "failed"):
                        check.validate({**example, "data": {**example["data"], "status": status}})
                    recorded = {"credits_consumed": 0.5, "billing_breakdown": {"split_classification": 0.5}}
                    for usage in ({"settlement_status": "unknown"}, {"settlement_status": "pending"},
                                  {**recorded, "settlement_status": "pending"},
                                  {**recorded, "settlement_status": "settled", "settled_credits": 0},
                                  {"credits_consumed": 0, "billing_breakdown": {"extraction": 0},
                                   "settlement_status": "settled", "settled_credits": 0}):
                        check.validate({**example, "usage": usage})
                    for usage in (
                        {}, recorded, {"settlement_status": "settled"},
                        {**settled, "settlement_status": "pending"}, {**settled, "settlement_status": "unknown"},
                        {**settled, "settled_credits": -1}, {**settled, "num_pages": -1},
                        {**settled, "billing_breakdown": {}}, {**settled, "billing_breakdown": {"recognition": 2}},
                        {**settled, "billing_breakdown": {"extraction": -1}}, {**settled, "nodes": []},
                        {"settlement_status": "pending", "credits_consumed": 0.5},
                        {"settlement_status": "unknown", "billing_breakdown": {"extraction": 1}},
                    ):
                        self.assertFalse(check.is_valid({**example, "usage": usage}), usage)

    def test_routed_usage_examples_match_openapi_and_count_original_pages(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                folder = ROOT / ("en" if language == "en" else "")
                validator = instance_validator(spec, spec["components"]["schemas"]["RoutedExtractionUsage"])
                text = (folder / "mcp/tools.mdx").read_text(encoding="utf-8")
                blocks = (json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S))
                examples = [item for item in blocks if isinstance(item, dict)
                            and "split_classification" in item.get("usage", {}).get("billing_breakdown", {})]
                self.assertEqual(examples[0]["usage_status"], "available")

                for name in ("extractRoutedDocument", "queryRoutedExtractionTask"):
                    media = operations(spec)[name]["responses"]["200"]["content"]["application/json"]
                    matched = contract.resolve(spec, media["examples"]["mixed"])["value"]
                    self.assertEqual(matched["usage"], spec["components"]["examples"]["RoutedWithRegions"]["value"]["usage"])
                    unmatched = contract.resolve(spec, media["examples"]["unmatched"])["value"]
                    self.assertEqual(unmatched["data"]["unclassified_pages"], [1])
                    self.assertEqual(unmatched["data"]["extraction_result"], [])
                    self.assertEqual(set(unmatched["usage"]["billing_breakdown"]), {"split_classification"})
                    self.assertGreater(unmatched["usage"]["settled_credits"], 0)
                    examples.extend([matched, unmatched])

                for example in examples:
                    usage = example["usage"]
                    validator.validate(usage)
                    self.assertEqual(usage["num_pages"], 1)
                    self.assertEqual(sum(usage["billing_breakdown"].values()), usage["credits_consumed"])
                    self.assertEqual(usage["settlement_status"], "settled")

    def test_workflow_examples_distinguish_acceptance_and_result(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                for operation_id, status in (("createDocFlowRunTask", "running"),
                                             ("rerunDocFlowRunTask", "pending"),
                                             ("cancelDocFlowRunTask", "cancelled")):
                    if language == "en":
                        operation_id = operation_id.replace("DocFlow", "Workflow")
                    response = contract.resolve(spec, operations(spec)[operation_id]["responses"]["200"])
                    data = response["content"]["application/json"]["example"]["data"]
                    self.assertEqual(data["status"], status)
                    self.assertIsNone(data.get("output"))
                    self.assertNotIn("usage", response["content"]["application/json"]["example"])

    def test_workflow_usage_for_sync_and_query(self):
        run = "/open/agentic_engine/laiye/v1/app/run"
        for language, spec in self.specs.items():
            for path, method in ((run, "post"), (run + "/query/task/{run_id}", "get")):
                with self.subTest(language=language, path=path):
                    operation = spec["paths"][path][method]
                    response = contract.resolve(spec, operation["responses"]["200"])
                    media = response["content"]["application/json"]
                    validator = instance_validator(spec, media["schema"])
                    example = media.get("example") or media["examples"]["succeeded"]["value"]
                    validator.validate(example)
                    settled = example["usage"]
                    self.assertEqual(settled["settlement_status"], "settled")
                    self.assertEqual(sum(node["credits"] for node in settled["nodes"]), settled["settled_credits"])
                    self.assertEqual(sum(settled["billing_breakdown"].values()), settled["credits_consumed"])
                    validator.validate({key: value for key, value in example.items() if key != "usage"})
                    recorded = {"credits_consumed": 2}
                    for usage in (recorded, {**recorded, "settlement_status": "pending"},
                                  {**recorded, "settlement_status": "unknown"},
                                  {**recorded, "settlement_status": "settled", "settled_credits": 0}):
                        validator.validate({**example, "usage": usage})
                    for usage in (
                        {"settlement_status": "unknown"},
                        {**recorded, "settled_credits": 0},
                        {**recorded, "settlement_status": "settled"},
                        {**recorded, "settlement_status": "pending", "nodes": settled["nodes"]},
                        {**settled, "settlement_status": "unknown"},
                        {**settled, "settled_credits": -1},
                        {**settled, "nodes": [{"node_type": "parse", "credits": 0}]},
                        {**settled, "nodes": [{"node_type": "parse", "credits": 1, "node_id": "private"}]},
                    ):
                        self.assertFalse(validator.is_valid({**example, "usage": usage}), usage)
            create = spec["paths"][run + "/create/task"]["post"]
            response = contract.resolve(spec, create["responses"]["200"])
            schema = contract.resolve(spec, response["content"]["application/json"]["schema"])
            self.assertNotIn("WorkflowRunUsage", json.dumps(schema))

    def test_direct_fast_fields_and_mcp_examples(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                operation = operations(spec)["extractDocumentDirectFast"]
                media = operation["requestBody"]["content"]["application/json"]
                validator = instance_validator(spec, media["schema"])
                samples = [item["value"] for item in media["examples"].values()]
                for sample in samples:
                    validator.validate(sample)
                self.assertTrue(any("sub_fields" in field for sample in samples for field in sample["fields"]))
                source = media["examples"]["singleField"]["value"]["file"]
                validator.validate({"file": source, "fields": [
                    {"name": "Supplier"},
                    {"name": "Total", "prompt": "Include tax"},
                    {"name": "Date", "field_type": "date"},
                    {"name": "Items", "field_type": "table"},
                    {"name": "Charges", "sub_fields": [{"name": "Description"}]},
                ]})
                self.assertFalse(validator.is_valid({"file": source, "fields": [
                    {"name": "Total", "field_type": "number", "sub_fields": [{"name": "Amount"}]},
                ]}))

                folder = ROOT / ("en" if language == "en" else "")
                text = (folder / "mcp/examples.mdx").read_text(encoding="utf-8")
                examples = (json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S))
                calls = [item for item in examples if isinstance(item, dict) and "fields" in item]
                self.assertTrue(any("sub_fields" in field for call in calls for field in call["fields"]))
                for call in calls:
                    self.assertEqual(set(call), {"file_url", "fields"})
                    validator.validate({"file": {"url": call["file_url"]}, "fields": call["fields"]})

    def test_endpoint_examples_stay_in_the_playground(self):
        for prefix in ("", "en/"):
            for path in (ROOT / prefix / "api-reference").rglob("*.mdx"):
                frontmatter, _, body = path.read_text(encoding="utf-8").partition("\n---")
                if re.search(r"^openapi:", frontmatter, re.M):
                    self.assertNotRegex(body, r"(?m)^\s*```(?:json|bash|http)\b", str(path))

    def test_document_extract_input_compatibility(self):
        identities = [
            {"app_id": "test-app"},
            {"app_key": "test-key", "app_secret": "test-secret"},
            {"app_id": None, "app_key": "test-key", "app_secret": "test-secret"},
            {"app_id": "test-app", "app_key": "test-key", "app_secret": "test-secret"},
        ]
        files = [
            {"file_url": "https://files.example.com/test.pdf"},
            {"file_base64": "JVBERi0xLjQK"},
            {"file_url": "https://files.example.com/test.pdf", "file_base64": "JVBERi0xLjQK"},
        ]
        invalid_identities = [
            {}, {"app_id": None}, {"app_id": ""}, {"app_id": " "},
            {"app_key": "test-key"}, {"app_secret": "test-secret"},
            {"app_key": "test-key", "app_secret": " "},
        ]
        invalid_files = [
            {}, {"file_url": None}, {"file_url": ""}, {"file_url": " "},
            {"file_base64": None}, {"file_base64": ""}, {"file_base64": " "},
        ]
        for language, main_spec in self.specs.items():
            overseas_path = (ROOT / ("en" if language == "en" else "")
                             / "api-reference/preset-overseas-documents.yaml")
            overseas_spec = yaml.safe_load(overseas_path.read_text(encoding="utf-8"))
            for name, spec in (("main", main_spec), ("overseas", overseas_spec)):
                validator = instance_validator(spec, spec["components"]["schemas"]["DocumentExtractRequest"])
                for identity in identities:
                    for source in files:
                        with self.subTest(language=language, spec=name, identity=identity, source=source):
                            self.assertTrue(validator.is_valid({**identity, **source}))
                for identity in invalid_identities:
                    with self.subTest(language=language, spec=name, invalid_identity=identity):
                        self.assertFalse(validator.is_valid({**identity, **files[0]}))
                for source in invalid_files:
                    with self.subTest(language=language, spec=name, invalid_source=source):
                        self.assertFalse(validator.is_valid({**identities[0], **source}))

    def test_mcp_public_catalog_keeps_regional_tools_in_discovery(self):
        for name in ("mcp/tools.mdx", "en/mcp/tools.mdx"):
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(page=name):
                contract.check_mcp_public_catalog(text, name)
                for changed in (
                    text.replace("| `get_task` |", "| `verify_invoice` |"),
                    text.replace("| `extract_document_auto_match` |", "| `extract_document` |"),
                    text.replace("| `run_workflow` |", "| `unknown_tool` |"),
                    text + "\nUse verify_invoice for regional processing.\n",
                ):
                    with self.assertRaises(AssertionError):
                        contract.check_mcp_public_catalog(changed, name)

    def test_mcp_deletion_distinguishes_template_and_instance_ids(self):
        for page, terms in (
            ("mcp/tools.mdx", ("文档处理", "多个应用实例", "请用户提供", "实例 ID")),
            ("en/mcp/tools.mdx", ("document processing", "app instances", "ask the user", "instance ID")),
        ):
            with self.subTest(page=page):
                text = (ROOT / page).read_text(encoding="utf-8")
                row = next(line for line in text.splitlines() if line.startswith("| `delete_app` |"))
                self.assertIn("`ootb_`", row)
                section = next(s for s in text.split("\n## ") if "`delete_app`" in s and "`data.list[].app_id`" in s)
                for term in ("`list_apps`", "`get_app`", "`data.app_id`", "`ootb_`", *terms):
                    self.assertIn(term, section)

    def test_mcp_workflow_usage_example_matches_openapi(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                folder = ROOT / ("en" if language == "en" else "")
                text = (folder / "mcp/tools.mdx").read_text(encoding="utf-8")
                blocks = (json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S))
                receipt = next(item for item in blocks if isinstance(item, dict)
                               and "nodes" in item.get("usage", {}))
                self.assertEqual(receipt["usage_status"], "available")
                usage = receipt["usage"]
                self.assertEqual(usage["settlement_status"], "settled")
                instance_validator(spec, spec["components"]["schemas"]["WorkflowRunUsage"]).validate(usage)
                self.assertEqual(sum(node["credits"] for node in usage["nodes"]), usage["settled_credits"])
                self.assertEqual(sum(usage["billing_breakdown"].values()), usage["credits_consumed"])

    def test_mcp_workflow_examples_use_the_app_id_and_query_the_run(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                folder = ROOT / ("en" if language == "en" else "")
                text = (folder / "mcp/examples.mdx").read_text(encoding="utf-8")
                examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S)]
                calls = [item for item in examples if isinstance(item, dict)]
                apps = [item for item in calls if item.get("engine_type") == "workflow"]
                self.assertTrue(any(item.get("app_name") and "app_id" not in item for item in apps))
                details = next(item for item in apps if "app_id" in item)
                self.assertNotIn("config_version", details)
                run = next(item for item in calls if "inputs" in item and "files" in item)
                self.assertEqual(run["app_id"], details["app_id"])
                self.assertLessEqual(set(run), {"app_id", "inputs", "files", "wait", "wait_timeout_seconds"})
                tool_page = (folder / "mcp/tools.mdx").read_text(encoding="utf-8")
                for field in ("release_version_id", "session_id"):
                    self.assertNotIn(f"`{field}`", tool_page)
                self.assertFalse(run["app_id"].startswith("wftp_app_"))
                self.assertIs(run["wait"], False)
                ref = next(item["task_ref"] for item in calls if item.get("task_ref", {}).get("kind") == "workflow")
                self.assertTrue(ref["id"])
                self.assertNotEqual(ref["id"], run["app_id"])
                self.assertRegex(run["files"][0]["url"], r"^https?://")
                request = {key: value for key, value in run.items() if key not in ("app_id", "wait")}
                request["application_id"] = run["app_id"]
                operation = spec["paths"]["/open/agentic_engine/laiye/v1/app/run/create/task"]["post"]
                body = contract.resolve(spec, operation["requestBody"])
                instance_validator(spec, body["content"]["application/json"]["schema"]).validate(request)
                for path in ("products/adp-mcp.mdx", "api-reference/agent-guide.md"):
                    self.assertIn("`run_workflow`", (folder / path).read_text(encoding="utf-8"))

    def test_mcp_routed_extraction_uses_candidate_ids_and_its_own_task_kind(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                folder = ROOT / ("en" if language == "en" else "")
                text = (folder / "mcp/examples.mdx").read_text(encoding="utf-8")
                blocks = (json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S))
                calls = [item for item in blocks if isinstance(item, dict)]
                self.assertIn({"engine_type": "extract", "source": "custom"}, calls)
                self.assertTrue(all("supports_auto_match_extraction" not in item for item in calls))
                run = next(item for item in calls if "app_ids" in item)
                self.assertEqual(set(run), {"file_url", "app_ids", "enable_page_segmentation", "wait"})
                self.assertIs(run["enable_page_segmentation"], True)
                self.assertIs(run["wait"], False)
                self.assertRegex(run["file_url"], r"^https?://")
                self.assertGreaterEqual(len(run["app_ids"]), 2)
                self.assertFalse(any(app_id.startswith("ootb_") for app_id in run["app_ids"]))
                self.assertIn({"app_id": run["app_ids"][0]}, calls)
                ref = next(item["task_ref"] for item in calls
                           if item.get("task_ref", {}).get("kind") == "routed_extract")
                self.assertTrue(ref["id"])
                self.assertNotIn(ref["id"], run["app_ids"])
                request = {"app_ids": run["app_ids"], "file_url": run["file_url"],
                           "model_params": {"enable_page_segmentation": run["enable_page_segmentation"]}}
                for name in ("extractRoutedDocument", "createRoutedExtractionTask"):
                    body = contract.resolve(spec, operations(spec)[name]["requestBody"])
                    instance_validator(spec, body["content"]["application/json"]["schema"]).validate(request)
                for path in ("mcp/tools.mdx", "guide/get-application-id.mdx", "api-reference/agent-guide.md"):
                    page = (folder / path).read_text(encoding="utf-8")
                    self.assertIn("supports_auto_match_extraction", page)
                    self.assertIn("extract_document_auto_match", page)
                for field in ("partial_success", "object_values", "page_regions", "unclassified_pages"):
                    self.assertIn(field, text)

    def test_mcp_classification_examples_preserve_same_page_regions(self):
        flag = "enable_page_segmentation"
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                page = ROOT / ("en" if language == "en" else "") / "mcp/examples.mdx"
                examples = [json.loads(block) for block in re.findall(
                    r"```json\n(.*?)\n```", page.read_text(encoding="utf-8"), re.S)]
                requests = [item for item in examples if isinstance(item, dict) and flag in item]
                self.assertTrue(all(type(item[flag]) is bool for item in requests))
                self.assertTrue(any(item.get("engine_type") == "classify" and item.get("classify_types")
                                    for item in requests))
                self.assertTrue(any(set(item) == {"app_id", flag} for item in requests))
                classify = next(item for item in requests if "file_url" in item and "app_ids" not in item and item[flag])
                self.assertIn("app_id", classify)
                segments = next(item for item in examples if isinstance(item, list)
                                and item and "page_regions" in item[0])
                schema = spec["components"]["schemas"]["AppDocClassifyResponse"]["properties"]["segments"]
                instance_validator(spec, schema).validate(segments)
                self.assertEqual(len(segments), 2)
                self.assertEqual(len({item["category_key"] for item in segments}), 1)
                regions = [item["page_regions"][0] for item in segments]
                self.assertEqual(len({region["page"] for region in regions}), 1)
                self.assertNotEqual(regions[0]["bbox_2d"], regions[1]["bbox_2d"])
                for item, region in zip(segments, regions):
                    self.assertEqual(item["pages"], [region["page"]])
                    self.assertIn(region["page"], classify["pages"])

    def test_twelve_result_guard_mutations_are_rejected(self):
        self.assertEqual(len(result_mutations()), 12)
        for language, spec in self.specs.items():
            for name, mutate in result_mutations():
                with self.subTest(language=language, mutation=name):
                    candidate = deepcopy(spec)
                    mutate(candidate)
                    with self.assertRaises(AssertionError):
                        contract.check_document_response_routing(candidate)

    def test_nullable_field_collection_detects_drift(self):
        for language, spec in self.specs.items():
            nullable = {"anyOf": [{"$ref": "#/components/schemas/DocumentExtractData"}, {"enum": [None]}]}
            for composition, node in (
                ("anyOf", nullable), ("oneOf", {"oneOf": nullable["anyOf"]}),
                ("allOf", {"allOf": [nullable]}),
            ):
                with self.subTest(language=language, composition=composition):
                    baseline = contract.schema_fields(spec, node)
                    self.assertTrue({"task_id", "status", "extraction_result"} <= baseline)
                    candidate = deepcopy(spec)
                    candidate["components"]["schemas"]["DocumentExtractData"]["properties"]["test_only_field"] = {"type": "string"}
                    self.assertEqual(contract.schema_fields(candidate, node) - baseline, {"test_only_field"})

    def test_twelve_results_accept_null_and_synthetic_untagged_data(self):
        for language, spec in self.specs.items():
            for operation_id, model in EXPECTED.items():
                with self.subTest(language=language, operation=operation_id):
                    validate = instance_validator(spec, response_schema(spec, operation_id))
                    for data in (None, SYNTHETIC_DATA[model]):
                        validate.validate({"code": "success", "message": "success", "tips": None, "data": data})

    def test_required_tag_rejects_current_shape_synthetic_samples(self):
        for language, spec in self.specs.items():
            for operation_id, model in EXPECTED.items():
                with self.subTest(language=language, operation=operation_id):
                    sample = SYNTHETIC_DATA[model]
                    self.assertNotIn("response_type", sample)
                    tagged = {"allOf": [
                        {"$ref": "#/components/schemas/" + model},
                        {"type": "object", "properties": {"response_type": {"const": "test-kind"}},
                         "required": ["response_type"]},
                    ]}
                    self.assertFalse(instance_validator(spec, tagged).is_valid(sample))

    def test_const_and_default_neither_require_nor_insert_tag(self):
        for model, sample in SYNTHETIC_DATA.items():
            with self.subTest(model=model):
                candidate = deepcopy(sample)
                Draft202012Validator({"type": "object", "properties": {
                    "response_type": {"const": "test-kind", "default": "test-kind"},
                }}).validate(candidate)
                self.assertEqual(candidate, sample)
                self.assertNotIn("response_type", candidate)

    def test_untagged_five_model_one_of_has_overlapping_branches(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                branches = [{"$ref": "#/components/schemas/" + model}
                            for model in sorted(set(EXPECTED.values()))]
                self.assertGreaterEqual(sum(instance_validator(spec, branch).is_valid({})
                                            for branch in branches), 2)
                self.assertTrue(instance_validator(spec, {"anyOf": branches}).is_valid({}))
                self.assertFalse(instance_validator(spec, {"oneOf": branches}).is_valid({}))

    def test_calibration_submission_requires_complete_typed_annotation(self):
        for lang, spec in self.specs.items():
            with self.subTest(lang=lang):
                submit = spec["paths"]["/open/agentic_doc_processor/{tenant_name}/v1/app/calibration/documents"]["post"]
                self.assertEqual(submit["operationId"], "submitCalibrationDocument")
                self.assertEqual(contract.success_status(submit), "201")
                headers = [p["name"] for p in submit["parameters"] if p.get("in") == "header"]
                self.assertIn("Idempotency-Key", headers)
                media = submit["requestBody"]["content"]
                body = media["application/json"]
                form = media["multipart/form-data"]
                sample = body["example"]
                fields = sample["annotation"]["fields"]
                self.assertEqual(json.loads(form["example"]["annotation"]), sample["annotation"])
                validate = instance_validator(spec, body["schema"])
                validate.validate(sample)
                minimum = {key: sample[key] for key in ("app_id", "request_id", "annotation")}
                validate.validate(minimum)
                for key in minimum:
                    self.assertFalse(validate.is_valid({k: v for k, v in minimum.items() if k != key}))
                for change in (
                    {"request_id": " "}, {"client_document_id": "x" * 256}, {"version_id": "v1"},
                    {"annotation": form["example"]["annotation"]},
                    {"annotation": {"fields": fields}}, {"annotation": {"tables": {}}},
                    {"annotation": {"fields": {"note": "text"}, "tables": {}}},
                    {"annotation": {"fields": fields, "tables": {"items": [{"quantity": [12]}]}}},
                ):
                    self.assertFalse(validate.is_valid({**sample, **change}), change)
                form_validator = instance_validator(spec, form["schema"])
                form_validator.validate(form["example"])
                self.assertFalse(form_validator.is_valid(sample))
                self.assertFalse(form_validator.is_valid({**form["example"], "file": "unexpected"}))

    def test_calibration_receipt_and_error_examples(self):
        for lang, spec in self.specs.items():
            with self.subTest(lang=lang):
                api = operations(spec)
                submit = api["submitCalibrationDocument"]
                query = spec["paths"]["/open/agentic_doc_processor/{tenant_name}/v1/app/calibration/imports/{import_id}"]["get"]
                self.assertEqual(query["operationId"], "getCalibrationImport")
                self.assertNotIn("requestBody", query)
                created = contract.resolve(spec, submit["responses"]["201"])
                self.assertEqual(created, contract.resolve(spec, query["responses"]["200"]))
                receipt = created["content"]["application/json"]["example"]
                validate = instance_validator(spec, response_schema(spec, "submitCalibrationDocument"))
                validate.validate(receipt)
                data = receipt["data"]
                self.assertEqual(data["request_id"], submit["requestBody"]["content"]["application/json"]["example"]["request_id"])
                self.assertTrue(data["import_id"])
                self.assertFalse(validate.is_valid({**receipt, "data": {**data, "truth_status": "UNKNOWN"}}))
                validate.validate({**receipt, "data": {
                    **data, "prediction_status": "MISSING",
                    "errors": [{"code": "PROCESSING", "message": "Processing", "retryable": True}],
                }})
                for status in ("409", "422"):
                    media = submit["responses"][status]["content"]["application/json"]
                    instance_validator(spec, media["schema"]).validate(media["example"])
                extract = spec["components"]["schemas"]["DocumentExtractData"]
                self.assertEqual(extract["properties"]["request_id"]["type"], "string")
                self.assertNotIn("request_id", extract.get("required", []))

    def test_domestic_invoice_verification_is_opt_in_for_both_extraction_modes(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language):
                api = operations(spec)
                for name in ("extractDocument", "createDocumentExtractTask"):
                    body = contract.resolve(spec, api[name]["requestBody"])
                    media = body["content"]["application/json"]
                    schema = contract.resolve(spec, media["schema"])
                    option = schema["properties"]["enable_invoice_verify"]
                    self.assertIs(option["default"], False)
                    self.assertNotIn("enable_invoice_verify", schema.get("required", []))
                    example = media["examples"]["domesticInvoiceVerification"]["value"]
                    self.assertIs(example["enable_invoice_verify"], True)
                    validator = instance_validator(spec, schema)
                    for value in (True, False, None):
                        validator.validate({**example, "enable_invoice_verify": value})
                    validator.validate({k: v for k, v in example.items() if k != "enable_invoice_verify"})
                for name in ("extractDocument", "queryDocumentExtractTask"):
                    response = contract.resolve(spec, api[name]["responses"]["200"])
                    media = response["content"]["application/json"]
                    example = media["examples"]["domesticInvoiceVerification"]["value"]
                    instance_validator(spec, media["schema"]).validate(example)
                    invoice = example["data"]["extraction_result"][0]["object_values"][0]
                    fields = {f["field_key"]: f["field_values"][0]["field_value"]
                              for f in invoice["extraction_result"]}
                    self.assertTrue(fields["fpVerification"])
                    self.assertIn("fpVerificationMsg", fields)
                    self.assertIn("fpIsVoided", fields)

    def test_authentication_guard_controls(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language, control="positive"):
                self.assertEqual(contract.check_api_key_auth(spec), 60)
            for name, mutate in (
                ("noncanonical_header", lambda candidate:
                 candidate["components"]["securitySchemes"]["ApiKeyAuth"].__setitem__("name", "X-API-Key")),
                ("anonymous_operation", lambda candidate:
                 operations(candidate)["extractDocument"].__setitem__("security", [])),
            ):
                with self.subTest(language=language, mutation=name):
                    candidate = deepcopy(spec)
                    mutate(candidate)
                    with self.assertRaises(AssertionError):
                        contract.check_api_key_auth(candidate)
        contract.check_header_spelling("X-API-KEY")
        with self.assertRaises(AssertionError):
            contract.check_header_spelling("X-API-Key")

    def test_tenant_guard_controls(self):
        for language, spec in self.specs.items():
            with self.subTest(language=language, control="positive"):
                self.assertEqual(contract.check_tenant_parameters(spec), {
                    "parameterized_tenant_operations": 48, "literal_tenant_operations": 12,
                })
            for field, value in (("default", "laiye"), ("const", "laiye"), ("minLength", 0)):
                with self.subTest(language=language, mutation=field):
                    candidate = deepcopy(spec)
                    parameter = next(node for _, node in contract.walk(candidate)
                                     if node.get("in") == "path" and node.get("name") == "tenant_name")
                    parameter["schema"][field] = value
                    with self.assertRaises(AssertionError):
                        contract.check_tenant_parameters(candidate)

    def test_region_guard_controls(self):
        for language, spec in self.specs.items():
            expected = "https://adp.laiye.com" if language == "cn" else "https://adp-global.laiye.com"
            with self.subTest(language=language, control="positive"):
                self.assertEqual(contract.check_region_servers(spec, expected), 2)
            for name, mutate in (
                ("missing_region", lambda candidate: candidate["servers"].pop()),
                ("reversed_default", lambda candidate: candidate["servers"].reverse()),
                ("missing_key_guidance", lambda candidate: candidate["servers"][0].__setitem__("description", "")),
            ):
                with self.subTest(language=language, mutation=name):
                    candidate = deepcopy(spec)
                    mutate(candidate)
                    with self.assertRaises(AssertionError):
                        contract.check_region_servers(candidate, expected)


if __name__ == "__main__":
    unittest.main()
