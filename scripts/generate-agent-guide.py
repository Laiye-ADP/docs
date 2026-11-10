"""Generate the self-contained CN/EN agent reference from the published specs.

Run with --check in CI to reject stale request/response summaries.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
SAMPLE = "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"


def resolve(spec: dict, node: dict) -> dict:
    seen = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/") or ref in seen:
            raise ValueError(f"Unresolvable local reference: {ref}")
        seen.add(ref)
        target = spec
        for part in ref[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        node = {**target, **{key: value for key, value in node.items() if key != "$ref"}}
    return node


def properties(spec: dict, node: dict) -> tuple[dict, set]:
    node = resolve(spec, node)
    props = dict(node.get("properties", {}))
    required = set(node.get("required", []))
    for part in node.get("allOf", []):
        more, needed = properties(spec, part)
        props.update(more)
        required.update(needed)
    return props, required


def kind(spec: dict, node: dict) -> str:
    node = resolve(spec, node)
    if node.get("enum") == [None]:
        return "null"
    for union in ("oneOf", "anyOf"):
        if union in node:
            return " / ".join(dict.fromkeys(kind(spec, branch) for branch in node[union]))
    types = node.get("type")
    if isinstance(types, list):
        return " / ".join(types)
    if types == "array":
        return f"array[{kind(spec, node.get('items', {}))}]"
    if types:
        return types
    if node.get("allOf") or node.get("properties"):
        return "object"
    return "any"


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def describe(spec: dict, name: str, schema: dict, required: bool = False) -> str:
    schema = resolve(spec, schema)
    suffix = "*" if required else ""
    detail = kind(spec, schema)
    if "default" in schema:
        default = json.dumps(schema["default"], ensure_ascii=False, separators=(",", ":"))
        # The full contract remains in OpenAPI. Binary samples and other long
        # defaults are not useful context in the single-file agent reference.
        detail += "=" + (default if len(default) <= 120 else "…")
    if "enum" in schema and schema["enum"] != [None]:
        detail += " {" + ",".join(json.dumps(value, ensure_ascii=False) for value in schema["enum"]) + "}"
    return f"`{name}{suffix}: {cell(detail)}`"


def shape(spec: dict, schema: dict, depth: int = 0) -> object:
    schema = resolve(spec, schema)
    props, _ = properties(spec, schema)
    if props and depth < 3:
        return {key: shape(spec, value, depth + 1) for key, value in props.items()}
    for union in ("oneOf", "anyOf"):
        if union in schema:
            return {union: [shape(spec, branch, depth + 1) for branch in schema[union]]}
    if schema.get("type") == "array" and depth < 3:
        return [shape(spec, schema.get("items", {}), depth + 1)]
    value = kind(spec, schema)
    if "enum" in schema and schema["enum"] != [None]:
        value += " {" + ",".join(json.dumps(item, ensure_ascii=False) for item in schema["enum"]) + "}"
    return value


def request_fields(spec: dict, path_item: dict, operation: dict) -> list[str]:
    rows = []
    parameters = [*path_item.get("parameters", []), *operation.get("parameters", [])]
    for parameter in parameters:
        parameter = resolve(spec, parameter)
        rows.append(describe(spec, parameter["in"] + "." + parameter["name"], parameter.get("schema", {}), parameter.get("required", False)))
    body = resolve(spec, operation.get("requestBody", {}))
    for media_type, media in body.get("content", {}).items():
        schema = resolve(spec, media.get("schema", {}))
        branches = schema.get("oneOf", schema.get("anyOf", [schema]))
        for index, branch in enumerate(branches):
            props, required = properties(spec, branch)
            prefix = f"body[{index + 1}]." if len(branches) > 1 else "body."
            rows.extend(describe(spec, prefix + name, prop, name in required) for name, prop in props.items())
        if not any(properties(spec, branch)[0] for branch in branches):
            rows.append(describe(spec, "body", schema, body.get("required", False)))
    return list(dict.fromkeys(rows))


def intro(en: bool) -> list[str]:
    if en:
        return [
            '---', 'title: "ADP agent guide"',
            'description: "A self-contained reference for connection, routing, request parameters, response shapes and error handling."', '---', '',
            '> Generated from the published OpenAPI files by `scripts/generate-agent-guide.py`.', '',
            'This single Markdown file contains the integration essentials and the complete operation index. Parameters and response shapes below are generated from the English OpenAPI specification. Type strings in response shapes describe structure; they are not literal response values.', '',
            '## Choose an integration', '',
            '| Situation | Entry point | Scope |', '| --- | --- | --- |',
            '| Application code or a complete workflow integration | REST OpenAPI; send `X-API-KEY` | Public document, application, workflow and collaboration APIs |',
            '| Desktop processing with local files | ADP CLI after installing it and configuring the matching region | Parsing, extraction, custom apps, webhooks and human review; no workflow or classification command in the verified CLI release |',
            '| An agent with remote MCP support | Configure the hosted ADP MCP connection in the host | Only tools actually advertised by that connection; the host must upload local attachments |',
            '| An agent needing local MCP file access | Configure `npx -y @laiye-adp/mcp` with its environment variables | Node.js 20+; local means the MCP process filesystem, not the user browser filesystem |', '',
            'Installing a Skill does not install a CLI or connect an MCP server. These integrations do not share every feature or automatically share credentials. Use the exposed tool schema or `adp schema` for the installed version.', '',
            '## Connection and authentication', '',
            '| Region | Base URL | Credential |', '| --- | --- | --- |',
            '| Mainland China | `https://adp.laiye.com` | API Key issued in that environment |',
            '| Global | `https://adp-global.laiye.com` | API Key issued in that environment |', '',
            'Get the Key from the matching ADP account. REST uses `X-API-KEY`, not an assumed Bearer replacement. Keep the Key out of source control and logs. For public-cloud document APIs, use the documented `tenant_name=laiye`; a dedicated deployment must use its assigned host and tenant. Language and tenant are not region selectors. Hosted MCP uses its configured host; the current Node MCP uses `ADP_ACCEPT_LANGUAGE` / `accept_language` to select its documented regional endpoint. OAuth MCP connections are authorized through the host and do not require copying an API Key into the Skill.', '',
            '## First document smoke test', '',
            f'The fixed public sample is `{SAMPLE}`. It is a one-page plain-text PDF for testing parsing, not an invoice or a model-quality benchmark. Fetching the sample does not call ADP; submitting it to ADP may consume credits.', '',
        ]
    return [
        '---', 'title: "ADP Agent 接入指南"',
        'description: "单文件说明接入选择、能力路由、核心参数、响应结构与错误处理。"', '---', '',
        '> 由 `scripts/generate-agent-guide.py` 从公开 OpenAPI 自动生成。', '',
        '本文件独立包含接入所需的说明和全部操作索引，无需逐页跳转。下方参数与响应结构由中文 OpenAPI 生成。响应 shape 中的类型字符串表示结构，不是服务实际返回的字面值。', '',
        '## 选择接入方式', '',
        '| 场景 | 第一入口 | 能力范围 |', '| --- | --- | --- |',
        '| 应用代码或完整业务集成 | REST OpenAPI，请求携带 `X-API-KEY` | 已公开的文档、应用、工作流与人机协同 API |',
        '| 本地文件批处理 | 安装 ADP CLI 并配置匹配环境的凭据 | 解析、抽取、自定义应用、Webhook 与人工复核；已核验 CLI 版本没有工作流或分类命令 |',
        '| 支持远程工具的 Agent | 在宿主配置托管 ADP MCP 连接 | 以当前连接实际暴露的工具为准；本地附件由宿主上传 |',
        '| 需要本地 MCP 文件访问的 Agent | 配置 `npx -y @laiye-adp/mcp` 及环境变量 | Node.js 20+；“本地”指 MCP 进程所在文件系统，不是用户浏览器文件系统 |', '',
        '安装 Skill 不等于安装 CLI，也不等于建立了 MCP 连接。三种入口的能力并不完全等价，凭据也不会自动互通。以实际暴露的工具 Schema 或已安装 CLI 的 `adp schema` 为准。', '',
        '## 环境与鉴权', '',
        '| 环境 | Base URL | 凭据 |', '| --- | --- | --- |',
        '| 国内 | `https://adp.laiye.com` | 在该环境签发的 API Key |',
        '| 海外 | `https://adp-global.laiye.com` | 在该环境签发的 API Key |', '',
        '在对应 ADP 账号获取 Key。REST 使用 `X-API-KEY`，不能假定替换成 Bearer。Key 不进入源码与日志。公共云文档接口按示例传 `tenant_name=laiye`；专属部署使用实际分配的地址与租户名称。语言和租户参数都不是区域选择器。托管 MCP 按连接域名接入；当前 Node MCP 根据其文档中的 `ADP_ACCEPT_LANGUAGE` / `accept_language` 选择区域。OAuth MCP 由宿主授权，不要求把 API Key 写进 Skill。', '',
        '## 首次文档连通性样本', '',
        f'统一公开样本为 `{SAMPLE}`。这是用于验证解析链路的一页纯文字 PDF，不是票据样本或效果评测集。获取样本本身不调用 ADP；提交 ADP 处理可能消耗积分。', '',
    ]


def common_examples() -> list[str]:
    return [
        '```bash', 'export ADP_BASE_URL="https://adp.laiye.com"',
        'export ADP_TENANT="laiye"', '# Set ADP_API_KEY in your shell or secret manager first.',
        'curl --silent --show-error --request POST \\',
        '  "$ADP_BASE_URL/open/agentic_doc_processor/$ADP_TENANT/v1/app/doc/recognize" \\',
        '  --header "X-API-KEY: $ADP_API_KEY" \\', '  --header "Content-Type: application/json" \\',
        f'  --data \'{{"file_url":"{SAMPLE}"}}\'', '```', '',
        '```python', 'import json, os, urllib.request, urllib.error',
        'base = os.environ.get("ADP_BASE_URL", "https://adp.laiye.com")',
        'tenant = os.environ.get("ADP_TENANT", "laiye")',
        f'payload = {{"file_url": "{SAMPLE}"}}',
        'request = urllib.request.Request(', '    f"{base}/open/agentic_doc_processor/{tenant}/v1/app/doc/recognize",',
        '    data=json.dumps(payload).encode(),',
        '    headers={"X-API-KEY": os.environ["ADP_API_KEY"], "Content-Type": "application/json"},', '    method="POST",', ')',
        'try:', '    with urllib.request.urlopen(request, timeout=120) as response:', '        result = json.load(response)',
        'except urllib.error.HTTPError as error:', '    raise RuntimeError(f"HTTP {error.code}: {error.read().decode()}") from error',
        'except (urllib.error.URLError, TimeoutError) as error:',
        '    raise RuntimeError("Submission outcome unknown; do not blindly resubmit the POST") from error',
        'if result.get("code", "success") not in ("success", 200):',
        '    raise RuntimeError(f"Business failure: {result.get(\'message\')} {result.get(\'tips\')}")',
        'data = result.get("data") or {}', 'if data.get("status") != 4:',
        '    raise RuntimeError(f"Document not successful: {data.get(\'status\')}; preserve any task_id")',
        'print(json.dumps(data, ensure_ascii=False))', '```', '',
        '```javascript', 'const base = process.env.ADP_BASE_URL ?? "https://adp.laiye.com";',
        'const tenant = process.env.ADP_TENANT ?? "laiye";',
        'let response;', 'try {',
        '  response = await fetch(`${base}/open/agentic_doc_processor/${tenant}/v1/app/doc/recognize`, {',
        '    method: "POST",', '    headers: { "X-API-KEY": process.env.ADP_API_KEY, "Content-Type": "application/json" },',
        f'    body: JSON.stringify({{ file_url: "{SAMPLE}" }}),',
        '    signal: AbortSignal.timeout(120000),', '  });', '} catch (error) {',
        '  throw new Error("Submission outcome unknown; do not blindly resubmit the POST", { cause: error });', '}',
        'const text = await response.text();', 'if (!response.ok) throw new Error(`HTTP ${response.status}: ${text}`);',
        'const result = JSON.parse(text);',
        'if (result.code !== undefined && !["success", 200].includes(result.code)) {',
        '  throw new Error(`${result.message ?? "Business failure"}: ${result.tips ?? ""}`);', '}',
        'if (result.data?.status !== 4) throw new Error("Document not successful; preserve any task_id");',
        'console.log(result.data);', '```', '',
    ]


def rules(en: bool) -> list[str]:
    if en:
        return [
            '## Routing and result handling', '',
            '- Use the matching preset for invoices, receipts, cards and purchase orders; prefer a documented fast mode when available. Custom extraction uses an owned `app_id`.',
            '- Parsing does not require an extraction app. For custom extraction, obtain the intended application ID; do not enumerate unrelated applications for a known preset.',
            '- Do not list custom applications or workflows by default. Enumerate them only when the user explicitly requests it.',
            '- Official workflows include accounts payable, expense reimbursement and financial reporting. Create/publish from a template and run its account application ID, or use a documented fixed template ID where supported. A fixed template ID is not an account application ID for application-scoped upload.',
            '- Workflow files are uploaded as binary multipart data. Use the successful upload response URL in the documented run input; a local path, upload authorization URL or arbitrary file ID is not a document URL.',
            '- Check HTTP status first, then the actual business envelope, then task status. Not all endpoints share an envelope: `/user/payment` returns the account object directly.',
            '- Extraction/parsing task status values: `0` unknown, `1` ready, `2` running, `4` success, `5` failure, `6` cancelled/rejected. Classification, routed extraction and workflows have separate contracts; only workflow `succeeded` is workflow success.',
            '- Keep document `task_id`, workflow `run_id`, and collaboration task IDs distinct. Query the endpoint matching the operation that created the task.',
            '- A timed-out or disconnected POST may already have been accepted. Preserve IDs and query existing work; do not resubmit automatically.', '',
            '## Integration pitfalls and current limits', '',
            '- `file_url` and `file_base64` are alternative document inputs; use an accessible HTTP(S) URL, not `file://`.',
            '- Request switches such as `enable_highlight` belong at the documented top level, not arbitrarily inside `model_params`. Preserve false, null and omitted values.',
            '- Route by the known API operation. There is no universal returned `response_type` discriminator in the current contract.',
            '- `spreadsheet_billing` reports spreadsheet processing units. It is not `usage.credits_consumed`, nor a per-request credit breakdown.',
            '- A missing Key, an invalid Key, a wrong host and permission errors can have different HTTP/body shapes. A 404 is not by itself proof that the Key is invalid.',
            '- Error bodies are not universally `{error:{name,retryable,fix}}`. Inspect the actual response; validation may use `detail[]`, while other failures use `code/message/tips` or `detail`.',
            '- No public `/whoami` or version response shape is promised here. If needed, use the documented read-only Webhook event catalog for authentication diagnostics; do not add a balance precheck before every processing call.',
            '- Concurrency, request rate and client timeout are different controls. Do not assume concurrency excess always queues, invent plan limits, or automatically retry processing POSTs after 429/timeouts.', '',
            '## Generated operation reference', '',
            '`*` marks a required field; `=value` is the documented default and `=…` omits a long default (see the OpenAPI schema for its value). `body[n]` denotes alternative request shapes, not simultaneously required inputs. Fields inside nested objects remain governed by their schema. All operations below use the selected Base URL and `X-API-KEY`.', '',
        ]
    return [
        '## 路由与结果判断', '',
        '- 票据、收据、卡证和采购订单选择对应内置能力；有明确高速版本时优先高速。自定义抽取使用所属账号的 `app_id`。',
        '- 文档解析不要求抽取应用。自定义抽取先确定目标应用；已知内置能力无需遍历无关应用列表。',
        '- 默认不查询自定义应用列表或工作流列表；仅在用户明确要求时列举。',
        '- 官方工作流包括财务应付、费用报销、金融财报。可从模板创建并发布后运行账号应用 ID，也可在文档支持时使用固定模板 ID。固定模板 ID 不能作为应用范围上传的账号应用 ID。',
        '- 工作流文件使用二进制 multipart 上传，再使用上传成功响应中的文件 URL 组织运行输入。本地路径、上传授权 URL、任意文件 ID 都不等价于文档 URL。',
        '- 先判断 HTTP 状态，再判断实际业务响应，最后判断任务状态。不是所有接口都套统一信封：`/user/payment` 直接返回账号对象。',
        '- 抽取/解析任务状态：`0` 未知、`1` 就绪、`2` 运行中、`4` 成功、`5` 失败、`6` 取消或拒绝。分类、路由抽取与工作流另有契约；工作流仅 `succeeded` 表示成功。',
        '- 文档 `task_id`、工作流 `run_id`、协同任务 ID 分别保存，按创建来源选择查询接口。',
        '- POST 超时或断线时可能已经受理。保存已有 ID 并续查，不自动重发。', '',
        '## 易误用点与当前边界', '',
        '- 文档输入 `file_url` 与 `file_base64` 二选一；URL 必须是可访问的 HTTP(S) 地址，不能使用 `file://`。',
        '- `enable_highlight` 等请求开关按文档放顶层，不能随意放入 `model_params`。保留 false、null 和省略三种语义。',
        '- 按已知调用接口确定结果类型；当前契约没有统一返回的 `response_type` 判别字段。',
        '- `spreadsheet_billing` 是电子表格处理单位，不是 `usage.credits_consumed` 或每次实际扣费明细。',
        '- 缺 Key、无效 Key、域名不匹配和权限错误可能有不同 HTTP/body；不能仅凭 404 断定 Key 错误。',
        '- 当前不存在所有接口统一返回的 `{error:{name,retryable,fix}}`。参数校验可返回 `detail[]`，其他错误可为 `code/message/tips` 或 `detail`，应按实际结构处理。',
        '- 不承诺未公开的 `/whoami` 或版本响应结构。需要时通过已公开只读 Webhook 事件目录诊断鉴权，不在每次文档处理前增加余额预检。',
        '- 并发、请求频率、客户端超时是不同机制。不要假定超并发必然排队，不编造套餐限额，也不要在 429 或超时后自动重发处理 POST。', '',
        '## 自动生成的接口索引', '',
        '`*` 表示必填，`=值` 表示契约默认值，`=…` 表示省略长默认值（完整值见 OpenAPI Schema）。`body[n]` 表示请求结构分支，不表示同时提交。嵌套对象的完整规则由其 Schema 约束。下列操作统一使用选定 Base URL 与 `X-API-KEY`。', '',
    ]


def generate(en: bool) -> str:
    directory = ROOT / ("en/api-reference" if en else "api-reference")
    spec = yaml.safe_load((directory / "adp-api.yaml").read_text(encoding="utf-8"))
    lines = intro(en) + common_examples() + rules(en)
    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in METHODS:
                continue
            response = resolve(spec, operation.get("responses", {}).get("200", {}))
            schemas = {mime: media["schema"] for mime, media in response.get("content", {}).items() if "schema" in media}
            lines += [f"### {operation.get('summary', operation.get('operationId', method))}", '', f"`{method.upper()} {path}`", '']
            fields = request_fields(spec, path_item, operation)
            lines += [("Inputs: " if en else "输入：") + ("; ".join(fields) if fields else ("none" if en else "无")), '']
            for mime, schema in schemas.items():
                lines += [(f"Response (`{mime}`):" if en else f"响应（`{mime}`）："), '', '```json', json.dumps(shape(spec, schema), ensure_ascii=False, separators=(",", ":")), '```', '']
    lines += [('## Preset extraction contracts' if en else '## 内置抽取契约'), '']
    for filename in ("preset-domestic-bills.yaml", "preset-cards.yaml", "preset-purchase-orders.yaml", "preset-overseas-documents.yaml"):
        preset = yaml.safe_load((directory / filename).read_text(encoding="utf-8"))
        lines += [f"### {preset['info']['title']}", '']
        for path, path_item in preset["paths"].items():
            for method, operation in path_item.items():
                if method not in METHODS:
                    continue
                lines += [f"- `{method.upper()} {path}`: " + "; ".join(request_fields(preset, path_item, operation)), '']
                response = resolve(preset, operation.get("responses", {}).get("200", {}))
                for mime, media in response.get("content", {}).items():
                    if "schema" in media:
                        lines += ['```json', json.dumps(shape(preset, media["schema"]), ensure_ascii=False, separators=(",", ":")), '```', '']
        lines.append('')
    lines += [('## Shared nested parameters' if en else '## 常用嵌套参数'), '']
    for name in ("DocumentRecognizeModelParams", "DocumentRecognizeConfig", "RoutedExtractionModelParams", "ClassificationModelParams", "DocFlowInputFile", "CollaborationRuleItem"):
        schema = spec.get("components", {}).get("schemas", {}).get(name)
        if not schema:
            continue
        props, required = properties(spec, schema)
        lines += [f"### `{name}`", '', "; ".join(describe(spec, key, value, key in required) for key, value in props.items()), '']
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    for en in (False, True):
        destination = ROOT / ("en/api-reference/agent-guide.md" if en else "api-reference/agent-guide.md")
        content = generate(en)
        if args.check:
            if not destination.exists() or destination.read_text(encoding="utf-8") != content:
                stale.append(str(destination.relative_to(ROOT)))
        else:
            destination.write_text(content, encoding="utf-8", newline="\n")
            print(f"Generated {destination.relative_to(ROOT)} ({len(content.splitlines())} lines)")
    if stale:
        print("Stale agent guides: " + ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
