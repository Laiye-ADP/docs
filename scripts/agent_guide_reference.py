"""Compact operation tables and illustrative JSON response shapes.

This module keeps one-file core recipes small enough for a single agent read.
It is generated from public contracts, with advanced optional inputs omitted.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
import json

from openapi_utils import success_status


METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
CORE_RESPONSE_FIELDS = {
    "task_id", "response_type", "metadata", "collaboration_task_id", "status", "message", "cancelled", "already_cancelled",
    "extraction_result", "field_key", "field_name", "field_type", "field_values",
    "field_value", "field_value_translation", "field_confidence", "references",
    "table_values", "object_values", "doc_type", "recognition_status",
    "pages", "error", "segments", "category_key", "category_name",
    "unclassified_pages", "doc_recognize_result", "page", "document_content",
    "document_content_url", "document_details", "text", "position", "points",
    "x", "y", "run_id", "output", "application_id", "release_version_id",
    "download_url", "file_id", "file_name", "content_type", "sharing_scope",
    "id", "task_number", "task_state", "output_result", "collaboration_result",
    "field_verify_state", "field_verify_values", "table_verify_values",
    "config_version", "app_id", "app_name", "app_code", "ai_function",
    "allowed_parse_modes", "stamp_recognition_available",
    "extract_fields", "sub_fields", "classify_types", "type_name", "description",
    "range", "offset", "size", "total", "list", "events", "event_types",
    "webhook_id", "webhook_url", "webhook_list", "logs", "is_active",
    "file_status", "rule", "rule_status", "rule_logic", "rule_dimension",
    "rule_setting", "template_key", "template_version", "can_run", "published",
    "img_detail_list", "img_url", "img_base64", "page_num", "total_num",
    "ticket_id", "ticket_index", "ticket_count", "tickets", "page_labels",
    "success", "result", "data", "result_code", "result_message",
    "file_type", "source_file_type", "view_type", "spreadsheet_manifest_url",
}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _resolve(spec: dict, node: object) -> dict:
    if not isinstance(node, dict):
        return {}
    seen = set()
    while "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/") or ref in seen:
            raise ValueError(f"Unresolvable guide reference: {ref}")
        seen.add(ref)
        target = spec
        for part in ref[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        node = {**target, **{key: value for key, value in node.items() if key != "$ref"}}
    return node


def _fields(spec: dict, node: dict) -> tuple[dict, set]:
    """Collect all top-level fields; only common union requirements are required."""
    node = _resolve(spec, node)
    fields = OrderedDict((key, [value]) for key, value in node.get("properties", {}).items())
    required = set(node.get("required", []))
    for branch in node.get("allOf", []):
        extra, needed = _fields(spec, branch)
        for name, schemas in extra.items():
            fields.setdefault(name, []).extend(schemas)
        required.update(needed)
    for union in ("oneOf", "anyOf"):
        branches = node.get(union, [])
        branch_required = []
        for branch in branches:
            extra, needed = _fields(spec, branch)
            for name, schemas in extra.items():
                fields.setdefault(name, []).extend(schemas)
            branch_required.append(needed)
        if branch_required:
            required.update(set.intersection(*branch_required))
    return fields, required


def _kind(spec: dict, schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    schema = _resolve(spec, schema)
    if "const" in schema:
        return "=" + _json(schema["const"])
    if "enum" in schema:
        return "/".join(_json(value) for value in schema["enum"]) if len(schema["enum"]) <= 5 else f"enum({len(schema['enum'])})"
    for union in ("oneOf", "anyOf"):
        if union in schema:
            return "/".join(dict.fromkeys(_kind(spec, item) for item in schema[union]))
    kind = schema.get("type", "object" if "properties" in schema else "any")
    kinds = kind if isinstance(kind, list) else [kind]
    label = "/".join({"string": "str", "integer": "int", "boolean": "bool", "object": "obj"}.get(value, value) for value in kinds)
    if "array" in kinds:
        label = "[" + _kind(spec, schema.get("items", {})) + "]" + ("/null" if "null" in kinds else "")
    if schema.get("format") == "binary":
        label = "binary"
    return label


def _field(spec: dict, name: str, schemas: list[dict], required: bool) -> str:
    kinds = list(dict.fromkeys(_kind(spec, value) for value in schemas))
    defaults = list(dict.fromkeys(_json(_resolve(spec, value)["default"]) for value in schemas if "default" in _resolve(spec, value)))
    if name == "ai_function" and len(kinds) > 1:
        variants = []
        for value in schemas:
            resolved = _resolve(spec, value)
            variant = _kind(spec, value).removeprefix("=")
            if "default" in resolved:
                variant += "(default=" + _json(resolved["default"]) + ")"
            if variant not in variants:
                variants.append(variant)
        return name + ("*" if required else "") + ":" + "/".join(variants)
    if name == "type_key" and len(kinds) > 5:
        # Its discriminator choices are listed alongside required invoice fields
        # in the union note, not repeated twice as misleading global defaults.
        return "type_key:branch-selector"
    kind_tokens = list(dict.fromkeys(token for kind in kinds for token in kind.split("/")))
    return name + ("*" if required else "") + ":" + "/".join(kind_tokens) + ("=" + "/".join(defaults) if defaults else "")


def _unions(spec: dict, node: dict) -> list[str]:
    node = _resolve(spec, node)
    result = []
    # An unconstrained then branch makes this condition equivalent to if OR else.
    # Keep its alternative requirements visible without expanding the API UI.
    if "if" in node and "else" in node and node.get("then", True) in (True, {}):
        requirements = [_fields(spec, node[key])[1] for key in ("if", "else")]
        if all(requirements):
            result.append("anyOf(" + " | ".join("+".join(sorted(items))
                                              for items in requirements) + ")")
    for union in ("oneOf", "anyOf"):
        if union in node:
            choices = []
            grouped = OrderedDict()
            for branch in node[union]:
                fields, required = _fields(spec, branch)
                consts = [name + _kind(spec, schemas[0]) for name, schemas in fields.items()
                          if "const" in _resolve(spec, schemas[0])]
                const_names = {name for name, schemas in fields.items() if "const" in _resolve(spec, schemas[0])}
                needed = tuple(sorted(required - const_names))
                if consts:
                    grouped.setdefault(needed, []).append("+".join(consts))
                else:
                    choices.append("+".join(needed) or _kind(spec, branch))
            choices += ["/".join(selectors) + ":" + "+".join(needed) for needed, selectors in grouped.items()]
            result.append(union + "(" + " | ".join(choices) + ")")
    for branch in node.get("allOf", []):
        result += _unions(spec, branch)
    return result


def _merge(spec: dict, node: dict) -> dict:
    """Merge object intersections for illustration, not for contract validation."""
    node = _resolve(spec, node)
    merged = deepcopy(node)
    for branch in node.get("allOf", []):
        part = _merge(spec, branch)
        merged.setdefault("properties", {}).update(part.get("properties", {}))
        if "type" not in merged and "type" in part:
            merged["type"] = part["type"]
    return merged


def _sample(spec: dict, schema: dict, field: str = "", depth: int = 0) -> object:
    """Make a representative *partial* shape with JSON values, not type strings."""
    node = _merge(spec, schema)
    if node.get("examples"):
        return deepcopy(node["examples"][0])
    if "const" in node:
        return node["const"]
    for union in ("oneOf", "anyOf"):
        if union in node:
            branches = node[union]
            # Prefer a non-null branch with structure, including successful data.
            usable = [branch for branch in branches if _resolve(spec, branch).get("enum") != [None] and _resolve(spec, branch).get("type") != "null"]
            return _sample(spec, (usable or branches)[0], field, depth)
    if "enum" in node:
        values = node["enum"]
        for preferred in (4, "succeeded", "success", "pending"):
            if type(preferred) in {type(value) for value in values} and preferred in values:
                return preferred
        return next((value for value in values if value is not None), None)
    kinds = node.get("type", "object" if "properties" in node else None)
    kind = next((value for value in kinds if value != "null"), "null") if isinstance(kinds, list) else kinds
    # Truncation may shorten containers, never change a typed scalar to null.
    if depth >= 7 and kind in ("array", "object"):
        return [] if kind == "array" else {}
    if kind == "object":
        properties = node.get("properties", {})
        selected = properties if depth == 0 else {name: value for name, value in properties.items()
                                                   if name in CORE_RESPONSE_FIELDS or name in node.get("required", [])}
        return {name: _sample(spec, value, name, depth + 1) for name, value in selected.items()}
    if kind == "array":
        items = node.get("items", {})
        if not items:
            return []
        return [_sample(spec, items, field, depth + 1)]
    if kind == "boolean":
        return True
    if kind in ("integer", "number"):
        if field == "task_state":
            return 2
        if field == "ai_function":
            return 1425
        return max(node.get("minimum", 0), 1 if field in ("page", "page_num", "pages", "unclassified_pages", "ticket_index", "ticket_count", "total", "total_num") else 0)
    if kind == "string":
        if field == "code":
            return "success"
        if node.get("format") == "date-time":
            return "2026-01-01T00:00:00Z"
        if node.get("format") == "uri" or field.endswith("_url"):
            return "https://example.com/r"
        if field in {"message", "tips", "error"}:
            return ""
        if field in {"field_key", "category_key", "type_key"}:
            return "invoice_no"
        if field in {"field_value", "text", "document_content"}:
            return "INV-001"
        if field == "collaboration_task_id":
            return "review-id"
        if field.endswith("_id") or field == "id":
            return "id1"
        if field == "config_version":
            return "v1"
        return "X"
    # Some published value schemas deliberately permit any JSON value. Pick a
    # concrete illustrative string rather than teaching clients a null sentinel.
    if field == "field_value":
        return "INV-001"
    return None


def _short_path(path: str) -> str:
    return path.replace("/open/agentic_doc_processor/{tenant_name}/v1", "D", 1).replace("/open/agentic_engine/laiye", "W", 1)


def _body_profile(spec: dict, operation: dict) -> str:
    if "requestBody" not in operation:
        return ""
    # Advanced long-document policies are intentionally not part of the core
    # guide. Do not leave an undefined nested model name in a one-file recipe.
    body = deepcopy(_resolve(spec, operation["requestBody"]))
    for mime, media in body.get("content", {}).items():
        fields, required = _fields(spec, media.get("schema", {}))
        fields.pop("long_doc_config", None)
        summary = ";".join(_field(spec, name, schemas, name in required) for name, schemas in fields.items())
        rules = ";".join(_unions(spec, media.get("schema", {})))
        return ("multipart:" if mime == "multipart/form-data" else "") + summary + (";" + rules if rules else "")
    return ""


def _response_projection(value: object, name: str = "") -> object:
    """Use shared field/page fragments instead of repeating deep result trees."""
    if isinstance(value, list):
        if name in {"doc_recognize_result", "collaboration_result", "output_result", "extract_fields", "classify_types"}:
            return []
        if name == "extraction_result" and value and isinstance(value[0], dict) and "object_values" not in value[0]:
            return []
        if name in {"references", "table_values", "field_verify_values", "table_verify_values"}:
            return []
        return [_response_projection(item) for item in value]
    if isinstance(value, dict):
        omitted = {
            "created_at", "updated_at", "started_at", "ended_at", "export_time",
            "file_type", "source_file_type", "view_type", "page_count", "sheet_count",
            "logical_unit_count", "document_contents", "warnings", "billing",
            "spreadsheet_manifest_file_id", "spreadsheet_manifest_url", "run_summaries",
            "total_runs", "included_runs", "skipped_runs", "engine_type", "app_label",
            "file_id", "file_name", "width", "height", "preprocess", "app_type",
        }
        # file_id/file_name are core upload outputs, not review-task metadata.
        if "download_url" in value or "content_type" in value:
            omitted -= {"file_id", "file_name"}
        if value.get("status") == "success":
            omitted.add("error")
        return {key: _response_projection(item, key) for key, item in value.items() if key not in omitted}
    return value


def _nested_inputs(en: bool, specs: dict) -> list[str]:
    # Concrete minimum examples are shared by corresponding input model names.
    examples = OrderedDict([
        ("CalibrationIdentifier", "order_031"),
        ("CalibrationAnnotation", {"fields": {"order_no": ["PO-031"], "note": []}, "tables": {"items": [{"sku": ["A-17"], "quantity": ["12"]}]}}),
        ("DocumentRecognizeModelParams", {"pages": [1], "recognize_config": {"recognize_mode": "standard", "enable_highlight": 1}}),
        ("HighSpeedExtractionFieldConfig", {"field_key": "items", "field_name": "Items", "field_type": "table", "sub_fields": [{"field_key": "item_name", "field_name": "Item", "field_type": "string"}]}),
        ("ExtractionFieldConfig", {"field_name": "Invoice number", "field_type": "string"}),
        ("ClassificationCategory", {"category_key": "contract", "type_name": "Contract", "description": "Signed contract"}),
        ("RoutedExtractionModelParams", {"pages": [1], "enable_page_segmentation": True, "enable_highlight": False, "enable_field_value_translation": False, "enable_confidence": False}),
        ("WorkflowInputFile" if en else "DocFlowInputFile", {"url": "https://example.com/report.pdf"}),
        ("CollaborationRuleItem", {"rule_dimension": "Invoice number", "rule_setting": "equals INV-001"}),
        ("CollaborationResultField", {"field_name": "Invoice number", "field_type": "string", "field_values": ["INV-001"]}),
        ("CollaborationResultField.table", {"field_name": "Items", "field_type": "table", "table_values": [[{"field_key": "item_name", "field_name": "Item", "field_values": [{"field_value": "Paper", "references": []}]}]]}),
    ])
    config = specs["main"]["components"]["schemas"]["DocumentRecognizeConfig"]
    modes = "/".join(config["properties"]["recognize_mode"]["enum"])
    events = specs["main"]["components"]["schemas"]["WebhookEventType"]["enum"]
    field_schema = specs["main"]["components"]["schemas"]["HighSpeedExtractionFieldConfig"]
    sub_fields = field_schema["properties"]["sub_fields"]
    min_columns = max([sub_fields.get("minItems", 0), *[
        clause.get("then", {}).get("properties", {}).get("sub_fields", {}).get("minItems", 0)
        for clause in field_schema.get("allOf", [])
    ]])
    max_columns = sub_fields["maxItems"]
    lines = ["", "### Nested inputs" if en else "### 必要嵌套参数", "",
             ("Concrete synthetic minimum examples; replace IDs, URLs, field names and values with actual inputs. Named models in P profiles refer to these definitions, not another page."
              if en else "以下为合成的最小构造例；替换实际 ID、URL、字段名和值。P 中的模型名在这里定义，不依赖其他页面。"),
             "```json", "{"]
    entries = list(examples.items())
    lines += ["  " + _json(name) + ":" + _json(value) + ("," if index + 1 < len(entries) else "")
              for index, (name, value) in enumerate(entries)]
    lines += ["}", "```"]
    if en:
        lines += [
            f"Set the following fields inside `model_params.recognize_config`. Choose `recognize_mode` from {modes}. If omitted, ADP uses the application setting or the environment default when none is saved. Use 0/1 for `enable_highlight` and booleans for `remove_header_footer`, `enable_pdf_parse`, and `enable_stamp_recognition`.",
            "Source highlighting supports standard/agentic/fast_vlm/agentic_v2. Header and footer removal supports standard/agentic/agentic_v2. `pdf_pic_second_parsing` is retained for compatibility. When selecting PDF pages, disable `enable_pdf_parse` and verify `page_num`.",
            f"High-speed fields require field_key/field_name/field_type; types string/number/date/table. Table sub_fields: {min_columns}–{max_columns} columns, requiring field_key/field_name; field_type defaults to string, accepts string/number/date. Provide at least one entry in `extract_fields`, with up to 100 regular fields and 10 tables. Keys `[A-Za-z0-9][A-Za-z0-9_]{{0,63}}` are case-insensitively unique across fields/tables/columns. Standard ai_function=1406 (not 0); ExtractionFieldConfig uses string/date/table, field_key optional. Advanced format/long_doc_config: omit, never guess.",
            "ClassificationCategory requires category_key/type_name: key starts with a letter and contains letters/digits/underscores (1–64); names are trimmed, 1–100 characters, case-insensitively unique and not UNCLASSIFIED. `ClassificationModelParams` contains only optional pages (1-based); `RoutedExtractionModelParams.enable_page_segmentation` accepts only a boolean and defaults to false. The other three extraction options inherit app settings if omitted or null.",
            "Standard creation explicitly uses ai_function=1406 (omitted defaults to 1406); app_name/extract_fields/parse_mode are required. parse_mode uses the six recognize_mode choices above, for example standard. ExtractionFieldConfig requires field_name/field_type; its table sub_fields require field_name (type string/date, default string). High-speed/classification creation explicitly uses 1425/1426; defaults in P are branch-specific, never a shared API default.",
            "Each `WorkflowInputFile` requires only `url`. The fields `name`, `mime_type`, `size`, and `metadata` are optional.",
            "Rule items require rule_dimension/rule_setting: rule_setting is a natural-language review trigger, not a published expression language. Corrections require field_name/field_type (string/date/table, matching the original) plus ordinary field_values or full table_values; use existing names/keys. References are optional locator arrays, possibly empty.",
            "WebhookEventType: " + "/".join(events) + ". HTTPS only. Update requires webhook_id plus at least one of webhook_url/event_types/app_id; omitted app_id retains scope, null/[] clears it. Conversion URL: HTTPS ≤2048 chars; file limits apply to decoded Base64 bytes; scale>0, default 1; first/last pages≥1, last≥first. Export task_data/task_package requires one run_id and no node/variable filters; task_data format excel/json, task_package explicit word/markdown/html.",
            "Conversion creation returns task_id only. Conversion queries have no numeric task status: null data is not success, and a result object uses img_detail_list or spreadsheet file_type/view_type/spreadsheet_manifest_url. Check HTTP/business errors and impose a client polling deadline; if no usable result arrives, report unresolved, never invent a failed status or resubmit the processing POST.",
        ]
    else:
        lines += [
            f"`DocumentRecognizeConfig` 即上例 recognize_config 对象。recognize_mode 可选 {modes}。省略时先用应用配置，未配置则采用所在环境的默认模式。enable_highlight 为 0/1。remove_header_footer、enable_pdf_parse、enable_stamp_recognition 为布尔值，均放在 model_params.recognize_config 内。",
            "位置回标仅 standard/agentic/fast_vlm/agentic_v2；去页眉页脚仅 standard/agentic/agentic_v2。pdf_pic_second_parsing 仅供旧请求兼容。指定 PDF 页码时建议关闭 enable_pdf_parse，按 page_num 核对结果。",
            f"高速字段必填 field_key/field_name/field_type，类型string/number/date/table；table的sub_fields为{min_columns}～{max_columns}列，列必填field_key/field_name，field_type默认string，可选string/number/date。extract_fields 至少 1 项，普通字段最多 100 个，表格最多 10 张。key匹配`[A-Za-z0-9][A-Za-z0-9_]{{0,63}}`，全应用字段/表格/列不区分大小写唯一。标准版ai_function=1406（非0）；ExtractionFieldConfig用string/date/table，field_key可选。高级format/long_doc_config省略，不猜填。",
            "ClassificationCategory 必填 category_key/type_name：key 字母开头、字母数字下划线共 1～64 字符；名称去空白后 1～100 字符，应用内不区分大小写唯一且不能为 UNCLASSIFIED。ClassificationModelParams 仅可选 pages（从1开始）；RoutedExtractionModelParams.enable_page_segmentation 仅接受布尔值，默认 false。其余三个抽取开关省略或传 null 时沿用应用设置。",
            "标准创建显式ai_function=1406（省略默认1406），必填app_name/extract_fields/parse_mode；parse_mode使用上方recognize_mode的六个值，例如standard。ExtractionFieldConfig必填field_name/field_type；表格sub_fields必填field_name，列类型string/date、默认string。高速/分类创建显式1425/1426，P里的默认值分支内生效，不是接口统一默认。",
            "每个 `DocFlowInputFile` 只需提供 `url`。`name`、`mime_type`、`size` 和 `metadata` 均为可选字段。",
            "规则项必填rule_dimension/rule_setting，rule_setting是触发复核的自然语言条件，不是已发布表达式语言。修正项必填field_name/field_type（string/date/table，与原字段一致），加普通field_values或完整table_values；用已有字段名/key。references为可选定位数组，可为空。",
            "WebhookEventType：" + "/".join(events) + "；仅公网HTTPS。更新必填webhook_id，且webhook_url/event_types/app_id至少一个；app_id省略保留、null/[]清空。转换URL须HTTPS且≤2048字符，文件上限按Base64解码后的字节数校验；scale>0默认1；起止页≥1且末页≥起始页。导出task_data/task_package恰好一个run_id，无节点/变量筛选；task_data格式excel/json，task_package显式word/markdown/html。",
            "转换创建只返回task_id；转换查询没有数字任务status：data=null不能当成功，结果对象按img_detail_list或电子表格file_type/view_type/spreadsheet_manifest_url读取。检查HTTP/业务错误，并设客户端轮询截止时间；始终无可用结果则报告未确认，不编造失败状态、不重提处理POST。",
        ]
    return lines


def compact_reference(en: bool, specs: dict) -> list[str]:
    """Deduplicated request profiles, short endpoint rows and core JSON shapes."""
    rows, aliases = [], []
    shapes, profiles = OrderedDict(), OrderedDict()
    main_routes = {}
    for namespace, spec in specs.items():
        for path, path_item in spec["paths"].items():
            for method, operation in path_item.items():
                if method not in METHODS:
                    continue
                body = _body_profile(spec, operation)
                if body and body not in profiles:
                    profiles[body] = f"P{len(profiles) + 1}"
                response = _resolve(spec, operation["responses"][success_status(operation)])
                sample = _sample(spec, response.get("content", {}).get("application/json", {}).get("schema", {}))
                # Share the success envelope once, keeping bare account objects
                # visibly distinct instead of pretending every API returns data.
                wrapped = isinstance(sample, dict) and "code" in sample and "data" in sample
                if operation["operationId"] in {"listAppCatalog", "submitCalibrationDocument", "getCalibrationImport"}:
                    # Keep related identifiers and status fields consistent with the public example.
                    core = response["content"]["application/json"]["example"]["data"]
                else:
                    core = _response_projection(sample.get("data") if wrapped else sample)
                encoded = _json(core)
                shape_key = (wrapped, encoded)
                if shape_key not in shapes:
                    shapes[shape_key] = f"S{len(shapes) + 1}"
                shape = ("E+" if wrapped else "bare+") + shapes[shape_key]
                if wrapped:
                    shape += "".join(f"+{field}?" for field in ("recorded_credits", "usage") if field in sample)
                if namespace != "main" and (method, path) in main_routes:
                    target = main_routes[(method, path)]
                    aliases.append("|" + "|".join(_cell(value) for value in (operation["operationId"], namespace, target + ";" + profiles.get(body, "—"), shape)) + "|")
                    continue
                query = []
                for item in [*path_item.get("parameters", []), *operation.get("parameters", [])]:
                    parameter = _resolve(spec, item)
                    if parameter.get("in") == "query":
                        query.append(_field(spec, parameter["name"], [parameter.get("schema", {})], parameter.get("required", False)))
                inputs = profiles.get(body, "—") + ((";q:" + ";".join(query)) if query else "")
                route = method.upper() + " " + _short_path(path)
                cells = (operation["operationId"], route, inputs, shape, "/".join(operation.get("tags", [])))
                row = "|" + "|".join(_cell(value) for value in cells) + "|"
                if namespace == "main":
                    main_routes[(method, path)] = operation["operationId"]
                    rows.append(row)
                else:
                    aliases.append("|" + "|".join(_cell(value) for value in (operation["operationId"], namespace, route + ";" + inputs, shape)) + "|")
    lines = ["## Core API reference" if en else "## 核心接口速查", "",
             ("D=`/open/agentic_doc_processor/{tenant_name}/v1`; W=`/open/agentic_engine/laiye`. Every path placeholder is a required string; public-cloud tenant_name=laiye. Send X-API-KEY on every request; optional accept-language is zh/en (default zh on CN, en on EN). P profiles describe JSON body unless marked multipart; q means query. `*` is unconditionally required; union rules additionally require the stated branches. Declared defaults use `=`, vary by branch where listed, and are not inferred. Advanced optional inputs omitted from this core guide must not be invented."
              if en else "D=`/open/agentic_doc_processor/{tenant_name}/v1`，W=`/open/agentic_engine/laiye`。路径占位符均为必填 string；公有云 tenant_name=laiye。所有请求带 X-API-KEY；可选 accept-language 为 zh/en（CN默认zh、EN默认en）。P 是 JSON body，标注 multipart 除外，q 是查询参数。*为所有分支必填，联合分支另须满足；=为声明默认，多个值依分支选择，不推断默认。未列高级可选输入应省略，不得猜填。"), "",
             "|operationId|Method/path|Input|HTTP200|Group|", "|---|---|---|---|---|", *rows, "",
             "### Preset variants" if en else "### 内置操作变体", "",
             ("Reuse the target operation's path and input profile with a preset app_id from the catalog above; no private app inventory is needed. Shapes remain preset-specific."
              if en else "复用目标操作路径与输入 P，app_id 选择上方内置目录，不查私有应用列表；响应 shape 仍按内置契约区分。"),
             "|operationId|Preset|Target / distinct endpoint|HTTP200|", "|---|---|---|---|", *aliases, "",
             "### Request profiles" if en else "### 请求参数 P", ""]
    lines += ["- " + label + ": `" + _cell(body) + "`" for body, label in profiles.items()]
    lines += _nested_inputs(en, specs)
    lines += ["", "### Response shapes" if en else "### 响应 shape", "",
              ("Synthetic partial examples, not production captures or lifecycle-state guarantees. E+S means replace E.data with S; bare+S is the entire unwrapped response. +recorded_credits? and +usage? denote an optional top-level nonnegative number and usage object, not fields in E.data. Optional fields need not appear together; an array has at most one representative element here. Successful code is commonly success or 200; nullable/error branches can differ. These shapes intentionally show core results, not every optional field."
               if en else "合成局部示例，非生产抓包或生命周期状态保证。E+S 即用 S 替换 E.data；bare+S 为整个未包装响应。+recorded_credits?、+usage? 分别表示顶层可选非负数值和用量对象，不在 E.data 内。可选字段不保证同时出现，数组只展示一个代表元素。成功 code 常为 success/200；null、失败分支可能不同。仅列核心结果，非全部可选字段。"), "",
              "```json", '{"E":{"code":"success","message":"","tips":null,"data":{}}}', "```",
              ("Shared item shapes: doc_recognize_result → Page; ordinary extraction_result/output_result → Field; grouped results keep object_values and its extraction_result uses Field. Table cells use the table correction example above. Empty collections below indicate item shape reuse, not a guarantee of empty output."
               if en else "共用元素：doc_recognize_result→Page；普通extraction_result/output_result→Field；分组结果保留object_values，其extraction_result也用Field。表格单元格见上方修正例。下方空集合表示复用元素结构，并非保证没有结果。"),
              "```json", '{"Page":{"page_num":1,"recognition_status":"success","document_content":"INV-001","document_details":[{"text":"INV-001","position":[]}]},"Field":{"field_key":"invoice_number","field_name":"Invoice number","field_values":[{"field_value":"INV-001","references":[]}],"table_values":[]}}', "```", "```json", "{"]
    entries = list(shapes.items())
    lines += ["  " + _json(name) + ":" + key[1] + ("," if index + 1 < len(entries) else "")
              for index, (key, name) in enumerate(entries)]
    return [*lines, "}", "```", ""]
