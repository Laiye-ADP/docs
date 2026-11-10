---
title: "ADP Agent 接入指南"
description: "单文件说明接入选择、能力路由、核心参数、响应结构与错误处理。"
---

> 由 `scripts/generate-agent-guide.py` 从公开 OpenAPI 自动生成。

本文件独立包含接入所需的说明和全部操作索引，无需逐页跳转。下方参数与响应结构由中文 OpenAPI 生成。响应 shape 中的类型字符串表示结构，不是服务实际返回的字面值。

## 选择接入方式

| 场景 | 第一入口 | 能力范围 |
| --- | --- | --- |
| 应用代码或完整业务集成 | REST OpenAPI，请求携带 `X-API-KEY` | 已公开的文档、应用、工作流与人机协同 API |
| 本地文件批处理 | 安装 ADP CLI 并配置匹配环境的凭据 | 解析、抽取、自定义应用、Webhook 与人工复核；已核验 CLI 版本没有工作流或分类命令 |
| 支持远程工具的 Agent | 在宿主配置托管 ADP MCP 连接 | 以当前连接实际暴露的工具为准；本地附件由宿主上传 |
| 需要本地 MCP 文件访问的 Agent | 配置 `npx -y @laiye-adp/mcp` 及环境变量 | Node.js 20+；“本地”指 MCP 进程所在文件系统，不是用户浏览器文件系统 |

安装 Skill 不等于安装 CLI，也不等于建立了 MCP 连接。三种入口的能力并不完全等价，凭据也不会自动互通。以实际暴露的工具 Schema 或已安装 CLI 的 `adp schema` 为准。

## 环境与鉴权

| 环境 | Base URL | 凭据 |
| --- | --- | --- |
| 国内 | `https://adp.laiye.com` | 在该环境签发的 API Key |
| 海外 | `https://adp-global.laiye.com` | 在该环境签发的 API Key |

在对应 ADP 账号获取 Key。REST 使用 `X-API-KEY`，不能假定替换成 Bearer。Key 不进入源码与日志。公共云文档接口按示例传 `tenant_name=laiye`；专属部署使用实际分配的地址与租户名称。语言和租户参数都不是区域选择器。托管 MCP 按连接域名接入；当前 Node MCP 根据其文档中的 `ADP_ACCEPT_LANGUAGE` / `accept_language` 选择区域。OAuth MCP 由宿主授权，不要求把 API Key 写进 Skill。

## 首次文档连通性样本

统一公开样本为 `https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf`。这是用于验证解析链路的一页纯文字 PDF，不是票据样本或效果评测集。获取样本本身不调用 ADP；提交 ADP 处理可能消耗积分。

```bash
export ADP_BASE_URL="https://adp.laiye.com"
export ADP_TENANT="laiye"
# Set ADP_API_KEY in your shell or secret manager first.
curl --silent --show-error --request POST \
  "$ADP_BASE_URL/open/agentic_doc_processor/$ADP_TENANT/v1/app/doc/recognize" \
  --header "X-API-KEY: $ADP_API_KEY" \
  --header "Content-Type: application/json" \
  --data '{"file_url":"https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"}'
```

```python
import json, os, urllib.request, urllib.error
base = os.environ.get("ADP_BASE_URL", "https://adp.laiye.com")
tenant = os.environ.get("ADP_TENANT", "laiye")
payload = {"file_url": "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"}
request = urllib.request.Request(
    f"{base}/open/agentic_doc_processor/{tenant}/v1/app/doc/recognize",
    data=json.dumps(payload).encode(),
    headers={"X-API-KEY": os.environ["ADP_API_KEY"], "Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.load(response)
except urllib.error.HTTPError as error:
    raise RuntimeError(f"HTTP {error.code}: {error.read().decode()}") from error
except (urllib.error.URLError, TimeoutError) as error:
    raise RuntimeError("Submission outcome unknown; do not blindly resubmit the POST") from error
if result.get("code", "success") not in ("success", 200):
    raise RuntimeError(f"Business failure: {result.get('message')} {result.get('tips')}")
data = result.get("data") or {}
if data.get("status") != 4:
    raise RuntimeError(f"Document not successful: {data.get('status')}; preserve any task_id")
print(json.dumps(data, ensure_ascii=False))
```

```javascript
const base = process.env.ADP_BASE_URL ?? "https://adp.laiye.com";
const tenant = process.env.ADP_TENANT ?? "laiye";
let response;
try {
  response = await fetch(`${base}/open/agentic_doc_processor/${tenant}/v1/app/doc/recognize`, {
    method: "POST",
    headers: { "X-API-KEY": process.env.ADP_API_KEY, "Content-Type": "application/json" },
    body: JSON.stringify({ file_url: "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf" }),
    signal: AbortSignal.timeout(120000),
  });
} catch (error) {
  throw new Error("Submission outcome unknown; do not blindly resubmit the POST", { cause: error });
}
const text = await response.text();
if (!response.ok) throw new Error(`HTTP ${response.status}: ${text}`);
const result = JSON.parse(text);
if (result.code !== undefined && !["success", 200].includes(result.code)) {
  throw new Error(`${result.message ?? "Business failure"}: ${result.tips ?? ""}`);
}
if (result.data?.status !== 4) throw new Error("Document not successful; preserve any task_id");
console.log(result.data);
```

## 路由与结果判断

- 票据、收据、卡证和采购订单选择对应内置能力；有明确高速版本时优先高速。自定义抽取使用所属账号的 `app_id`。
- 文档解析不要求抽取应用。自定义抽取先确定目标应用；已知内置能力无需遍历无关应用列表。
- 默认不查询自定义应用列表或工作流列表；仅在用户明确要求时列举。
- 官方工作流包括财务应付、费用报销、金融财报。可从模板创建并发布后运行账号应用 ID，也可在文档支持时使用固定模板 ID。固定模板 ID 不能作为应用范围上传的账号应用 ID。
- 工作流文件使用二进制 multipart 上传，再使用上传成功响应中的文件 URL 组织运行输入。本地路径、上传授权 URL、任意文件 ID 都不等价于文档 URL。
- 先判断 HTTP 状态，再判断实际业务响应，最后判断任务状态。不是所有接口都套统一信封：`/user/payment` 直接返回账号对象。
- 抽取/解析任务状态：`0` 未知、`1` 就绪、`2` 运行中、`4` 成功、`5` 失败、`6` 取消或拒绝。分类、路由抽取与工作流另有契约；工作流仅 `succeeded` 表示成功。
- 文档 `task_id`、工作流 `run_id`、协同任务 ID 分别保存，按创建来源选择查询接口。
- POST 超时或断线时可能已经受理。保存已有 ID 并续查，不自动重发。

## 易误用点与当前边界

- 文档输入 `file_url` 与 `file_base64` 二选一；URL 必须是可访问的 HTTP(S) 地址，不能使用 `file://`。
- `enable_highlight` 等请求开关按文档放顶层，不能随意放入 `model_params`。保留 false、null 和省略三种语义。
- 按已知调用接口确定结果类型；当前契约没有统一返回的 `response_type` 判别字段。
- `spreadsheet_billing` 是电子表格处理单位，不是 `usage.credits_consumed` 或每次实际扣费明细。
- 缺 Key、无效 Key、域名不匹配和权限错误可能有不同 HTTP/body；不能仅凭 404 断定 Key 错误。
- 当前不存在所有接口统一返回的 `{error:{name,retryable,fix}}`。参数校验可返回 `detail[]`，其他错误可为 `code/message/tips` 或 `detail`，应按实际结构处理。
- 不承诺未公开的 `/whoami` 或版本响应结构。需要时通过已公开只读 Webhook 事件目录诊断鉴权，不在每次文档处理前增加余额预检。
- 并发、请求频率、客户端超时是不同机制。不要假定超并发必然排队，不编造套餐限额，也不要在 429 或超时后自动重发处理 POST。

## 自动生成的接口索引

`*` 表示必填，`=值` 表示契约默认值，`=…` 表示省略长默认值（完整值见 OpenAPI Schema）。`body[n]` 表示请求结构分支，不表示同时提交。嵌套对象的完整规则由其 Schema 约束。下列操作统一使用选定 Base URL 与 `X-API-KEY`。

### 从工作流模板创建应用

`POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`

输入：`body.template_key*: string {"finance_payable","expense_reimbursement","financial_report_extraction"}`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"template_key":"string","template_version":"string","application_id":"string","application_name":"string","release_version_id":"string","application_status":"string {\"published\"}","can_run":"boolean"},"null"]}}
```

### 文档抽取（同步接口）

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.app_id: string / null`; `body.file_url: string / null`; `body.file_name: string`; `body.with_rec_result: boolean=false`; `body.model_params: object / null`; `body.enable_cross_page_enhancement: boolean / null`; `body.enable_highlight: boolean / null`; `body.enable_field_value_translation: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`; `body.enable_multi_ticket: boolean / null=true`; `body.card_type: string / null`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","collaboration_result":"array[object]","output_result":"array[object]","metadata":"object / null","aigc":{"oneOf":["object","null"]},"spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","spreadsheet_billing":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null","classify_result":{"anyOf":["object","null"]},"document_classification_detail":"object / null"},"null"]}}
```

### 创建文档抽取异步任务

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.app_id: string / null`; `body.file_url: string / null`; `body.file_name: string`; `body.with_rec_result: boolean=false`; `body.model_params: object / null`; `body.enable_cross_page_enhancement: boolean / null`; `body.enable_highlight: boolean / null`; `body.enable_field_value_translation: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`; `body.enable_multi_ticket: boolean / null=true`; `body.card_type: string / null`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

### 查询文档抽取任务结果

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","collaboration_result":"array[object]","output_result":"array[object]","metadata":"object / null","aigc":{"oneOf":["object","null"]},"spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","spreadsheet_billing":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null","classify_result":{"anyOf":["object","null"]},"document_classification_detail":"object / null"},"null"]}}
```

### 文档解析（同步接口）

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].app_id*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].model_params: object`; `body[2].app_id*: string`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","metadata":"object","aigc":{"oneOf":["object","null"]},"convert_result":"object","spreadsheet":"object"},"null"]}}
```

### 创建文档解析异步任务

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize/create/task`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].app_id*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].model_params: object`; `body[2].app_id*: string`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

### 查询文档解析任务结果

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize/query/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`; `header.accept-language: string="zh" {"zh","en"}`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","metadata":"object","aigc":{"oneOf":["object","null"]},"convert_result":"object","spreadsheet":"object"},"null"]}}
```

### 文档转换（同步）

`POST /open/agentic_doc_processor/{tenant_name}/v1/doc/convert`

输入：`path.tenant_name*: string`; `body*: any`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string","img_detail_list":"array[object]","total_num":"integer","metadata":"object","file_type":"string","source_file_type":"string","spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","view_type":"string","page_count":"integer","sheet_count":"integer","logical_unit_count":"integer","document_contents":"array[string]","document_details":"array[any]","warnings":"array[object]","billing":"object"},"null"]}}
```

### 创建文档转换异步任务

`POST /open/agentic_doc_processor/{tenant_name}/v1/doc/convert/create/task`

输入：`path.tenant_name*: string`; `body*: any`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string"},"null"]}}
```

### 查询文档转换异步任务

`GET /open/agentic_doc_processor/{tenant_name}/v1/doc/convert/query/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string","img_detail_list":"array[object]","total_num":"integer","metadata":"object","file_type":"string","source_file_type":"string","spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","view_type":"string","page_count":"integer","sheet_count":"integer","logical_unit_count":"integer","document_contents":"array[string]","document_details":"array[any]","warnings":"array[object]","billing":"object"},"null"]}}
```

### 查询 Webhook 事件目录

`GET /open/agentic_doc_processor/{tenant_name}/v1/webhook/events`

输入：`path.tenant_name*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"events":"array[object]"},"null"]}}
```

### 创建 Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/create`

输入：`path.tenant_name*: string`; `body.webhook_url*: string`; `body.event_types*: array[string]`; `body.app_id: array / null`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"webhook_id":"string"},"null"]}}
```

### 查询 Webhook 配置

`GET /open/agentic_doc_processor/{tenant_name}/v1/webhook/list`

输入：`path.tenant_name*: string`; `query.app_id: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"webhook_list":"array[object]"},"null"]}}
```

### 修改 Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/update`

输入：`path.tenant_name*: string`; `body*: any`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"webhook_id":"string"},"null"]}}
```

### 删除 Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/delete`

输入：`path.tenant_name*: string`; `body.webhook_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### 查询 Webhook 投递日志

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/logs`

输入：`path.tenant_name*: string`; `body.webhook_id: string / null`; `body.start_time: string / null`; `body.end_time: string / null`; `body.page: integer=1`; `body.page_size: integer=20`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"logs":"array[object]","total":"integer","page":"integer","page_size":"integer"},"null"]}}
```

### 创建应用

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/create`

输入：`path.tenant_name*: string`; `body[1].ai_function*: integer=1425 {1425}`; `body[1].app_name*: string`; `body[1].app_label: array[string]`; `body[1].extract_fields*: array[object]`; `body[1].enable_field_value_translation: boolean=false`; `body[1].description: string / null`; `body[1].app_code: string / null`; `body[1].enable_highlight: boolean=false`; `body[1].enable_confidence: boolean=false`; `body[2].ai_function: integer=1406 {1406}`; `body[2].app_name*: string`; `body[2].app_label: array[string]`; `body[2].extract_fields*: array[object]`; `body[2].parse_mode*: string {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `body[2].enable_highlight: boolean / integer`; `body[2].remove_header_footer: boolean=false`; `body[2].enable_pdf_parse: boolean=false`; `body[2].pdf_pic_second_parsing: boolean=false`; `body[2].enable_stamp_recognition: boolean=false`; `body[2].enable_field_value_translation: boolean=false`; `body[2].enable_long_doc: boolean=false`; `body[2].long_doc_config: array[object]`; `body[2].description: string / null`; `body[2].app_code: string / null`; `body[3].ai_function*: integer`; `body[3].app_name*: string`; `body[3].description: string=""`; `body[3].classify_types*: array[object]`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","app_name":"string","app_label":"array / null","config_version":"string","description":"string / null","app_code":"string / null"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### 删除抽取应用

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/delete`

输入：`path.tenant_name*: string`; `body.app_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"success":"boolean","message":"string"},"null"]}}
```

### 修改应用

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/update`

输入：`path.tenant_name*: string`; `body[1].app_id*: string`; `body[1].app_name: string`; `body[1].config_version: string=""`; `body[1].app_label: array[string]`; `body[1].extract_fields: array[object]`; `body[1].enable_field_value_translation: boolean / null=null`; `body[1].description: string / null`; `body[1].app_code: string / null`; `body[1].enable_highlight: boolean / null=null`; `body[1].enable_confidence: boolean / null=null`; `body[2].app_id*: string`; `body[2].app_name: string`; `body[2].config_version: string`; `body[2].app_label: array[string]`; `body[2].extract_fields*: array[object]`; `body[2].parse_mode*: string {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `body[2].enable_highlight: boolean / integer`; `body[2].remove_header_footer: boolean=false`; `body[2].enable_pdf_parse: boolean=false`; `body[2].pdf_pic_second_parsing: boolean=false`; `body[2].enable_stamp_recognition: boolean=false`; `body[2].enable_field_value_translation: boolean=false`; `body[2].enable_long_doc: boolean=false`; `body[2].long_doc_config: array[object]`; `body[2].description: string / null`; `body[2].app_code: string / null`; `body[3].app_id*: string`; `body[3].ai_function: integer=1426`; `body[3].app_name: string`; `body[3].description: string`; `body[3].classify_types: array[object]`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"config_version":"string / null","description":"string / null","app_code":"string / null","app_id":"string","app_name":"string"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### 查询应用配置

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/config`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.config_version: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","app_name":"string","app_label":"array / null","config_version":"string","extract_fields":"array[object]","parse_mode":"string / null","enable_highlight":{"anyOf":["boolean","integer {0,1}","null"]},"remove_header_footer":"boolean / null","enable_pdf_parse":"boolean / null","pdf_pic_second_parsing":"boolean / null","enable_stamp_recognition":"boolean / null","enable_field_value_translation":"boolean / null","enable_long_doc":"boolean","long_doc_config":"array / null","description":"string / null","app_code":"string / null","enable_confidence":"boolean / null"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### 查询应用列表

`GET /open/agentic_doc_processor/{tenant_name}/v1/app-list`

输入：`path.tenant_name*: string`; `query.app_name: string`; `query.ai_function: integer`; `query.app_type: integer {0,1}`; `query.with_extra: integer=1 {0,1}`; `query.sort[]: array[string]`; `query.offset: integer=0`; `query.limit: integer=20`; `query.owner_only: boolean=false`; `query.published_only: boolean=false`; `query.with_output_schema: boolean=false`; `query.active_template_only: boolean=false`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":{"anyOf":["object","null"]},"list":"array[object]"},"null"]}}
```

### 删除抽取应用的配置

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/version/delete`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.config_version*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"success":"boolean","message":"string"},"null"]}}
```

### 根据样例文件生成抽取字段配置

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/field-config/generate`

输入：`path.tenant_name*: string`; `body.file_base64: string`; `body.file_url: string`; `body.prompt: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"extract_fields":"array[object]"},"null"]}}
```

### 查看用户积分使用情况

`GET /open/agentic_doc_processor/{tenant_name}/v1/user/payment`

输入：`path.tenant_name*: string`

响应（`application/json`）：

```json
{"user_id":"string","payment_type":"string {\"paid\",\"free\"}","concurrency":"integer","total_credits":"number","used_credits":"number","expired_credits":"number","remaining_credits":"number"}
```

### 查询业务工作流模板

`GET /open/agentic_engine/laiye/v1/app/templates`

输入：`query.search: string`; `query.offset: integer=0`; `query.size: integer=20`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":"object / null","list":"array[object]"},"null"]}}
```

### 查询可运行的工作流应用

`GET /open/agentic_engine/laiye/v1/app/applications`

输入：`query.search: string`; `query.offset: integer=0`; `query.size: integer=20`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":"object / null","list":"array[object]"},"null"]}}
```

### 查询工作流应用详情（受限预览）

`GET /open/agentic_engine/laiye/v1/app/applications/{application_id}`

输入：`path.application_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"id":"string","name":"string","description":"string / null","status":"string","tags":"array / null"},"null"]}}
```

### 运行应用（同步接口）

`POST /open/agentic_engine/laiye/v1/app/run`

输入：`body.application_id*: string`; `body.release_version_id: string`; `body.session_id: string`; `body.files: array[object]`; `body.inputs: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### 创建运行应用异步任务

`POST /open/agentic_engine/laiye/v1/app/run/create/task`

输入：`body.application_id*: string`; `body.release_version_id: string`; `body.session_id: string`; `body.files: array[object]`; `body.inputs: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### 查询运行结果

`GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`

输入：`path.run_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### 重新运行工作流

`POST /open/agentic_engine/laiye/v1/app/run/{run_id}/rerun`

输入：`path.run_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### 取消工作流运行

`POST /open/agentic_engine/laiye/v1/app/run/{run_id}/cancel`

输入：`path.run_id*: string`; `body.reason: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### 导出工作流运行记录（受限预览）

`POST /open/agentic_engine/laiye/v1/app/runs/export`

输入：`body.application_id*: string`; `body.run_ids: array / null`; `body.node_ids: array / null`; `body.format: string="excel" {"excel","word","markdown","html","json"}`; `body.report_mode: string="merged" {"merged","per_run","task_data","task_package"}`; `body.include_failed_runs: boolean=false`; `body.primary_key_variable: string / null`; `body.max_text_length: integer / null=10000`; `body.locale: string / null {"zh-CN","en-US",null}`; `body.node_types: array / null`; `body.variable_filters: object / null`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"file_id":"string","download_url":"string","filename":"string","file_size":"integer","format":"string {\"excel\",\"word\",\"markdown\",\"html\",\"json\"}","report_mode":"string {\"merged\",\"per_run\",\"task_data\",\"task_package\"}","total_runs":"integer","included_runs":"integer","skipped_runs":"integer","run_summaries":"array[object]","export_time":"string"},"null"]}}
```

### 文件上传

`POST /open/agentic_engine/laiye/files/upload`

输入：`body.chunk*: string`; `body.application_id: string`; `body.sharing_scope: string="application" {"user","application"}`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","file_name":"string","file_size":"integer","content_type":"string / null","download_url":"string / null"},"null"]}}
```

### 获取文件信息

`GET /open/agentic_engine/laiye/files/{file_id}`

输入：`path.file_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","file_name":"string","file_size":"integer","content_type":"string / null","status":"string"},"null"]}}
```

### 创建人机协同规则

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/create`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.rule_name*: string`; `body.rule_status: boolean=true`; `body.rule*: array[object]`; `body.rule_logic: integer=1 {1,2}`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### 查询人机协同规则

`GET /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/{app_id}`

输入：`path.tenant_name*: string`; `path.app_id*: string`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"rule_name":"string","app_id":"string","rule_status":"boolean","rule":"array[object]","rule_logic":"integer","created_at":"string / null","updated_at":"string / null"},"null"]}}
```

### 修改人机协同规则

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/update`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.rule_name*: string`; `body.rule_status: boolean=true`; `body.rule*: array[object]`; `body.rule_logic: integer=1 {1,2}`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### 删除人机协同规则

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/delete`

输入：`path.tenant_name*: string`; `body.app_id*: string`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### 查询人机协同任务

`GET /open/agentic_doc_processor/{tenant_name}/v1/collaboration/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","task_number":"string","app_id":"string","app_name":"string / null","rule_id":"string / null","rule_name":"string / null","rule_logic_operator":"string / null","file_id":"string / null","file_name":"string / null","data_id":"string / null","data_name":"string / null","message":"string / null","task_state":"integer","task_state_name":"string / null","completed_time":"string / null","created_at":"string","updated_at":"string","thumbnail_file_url":"string / null","converted_file_url_result":"array / null","extraction_result":"array[object]","collaboration_result":"array[object]","output_result":"array[object]"},"null"]}}
```

### 修改人机协同结果

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/result/update`

输入：`path.tenant_name*: string`; `body.file_task_id*: string`; `body.collaboration_result*: array[object]`

响应（`application/json`）：

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"file_status":"integer"},"null"]}}
```

### 查询自动路由抽取任务

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed/query/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### 创建自动路由抽取任务

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed/create/task`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.app_ids*: array[string]`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string / null=null`; `body.model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### 自动分类路由抽取（同步）

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed`

输入：`path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.app_ids*: array[string]`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string / null=null`; `body.model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### 查询文档分类任务

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify/query/task/{task_id}`

输入：`path.tenant_name*: string`; `path.task_id*: string`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### 创建文档分类任务

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify/create/task`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string=""`; `body.model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### 文档分类（同步）

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string=""`; `body.model_params: object`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### 发布抽取配置版本

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/version/publish`

输入：`path.tenant_name*: string`; `body.app_id*: string`; `body.config_version: string / null=null`

响应（`application/json`）：

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","config_version":"string","published":"boolean"},"null"]}}
```

## 内置抽取契约

### 国内通用票据

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].enable_invoice_verify: boolean`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].enable_invoice_verify: boolean`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","metadata":"object / null","aigc":"object / null","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].enable_invoice_verify: boolean`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].enable_invoice_verify: boolean`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","metadata":"object / null","aigc":"object / null","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/invoice/verify`: `path.tenant_name*: string`; `body[1].fpNumber*: string`; `body[1].fpDate*: string`; `body[1].fpAmount*: string`; `body[2].type_key*: string="vat_special_invoice"`; `body[2].fpCode*: string`; `body[2].fpNumber*: string`; `body[2].fpDate*: string`; `body[2].fpNoTaxAmount*: string`; `body[3].type_key*: string="vat_electronic_special_invoice"`; `body[3].fpCode*: string`; `body[3].fpNumber*: string`; `body[3].fpDate*: string`; `body[3].fpNoTaxAmount*: string`; `body[4].type_key*: string="vat_common_invoice"`; `body[4].fpCode*: string`; `body[4].fpNumber*: string`; `body[4].fpDate*: string`; `body[4].fpCRC*: string`; `body[5].type_key*: string="vat_electronic_invoice"`; `body[5].fpCode*: string`; `body[5].fpNumber*: string`; `body[5].fpDate*: string`; `body[5].fpCRC*: string`; `body[6].type_key*: string="vat_roll_invoice"`; `body[6].fpCode*: string`; `body[6].fpNumber*: string`; `body[6].fpDate*: string`; `body[6].fpCRC*: string`; `body[7].type_key*: string="vat_electronic_special_invoice_new"`; `body[7].fpNumber*: string`; `body[7].fpDate*: string`; `body[7].fpAmount*: string`; `body[8].type_key*: string="vat_electronic_invoice_new"`; `body[8].fpNumber*: string`; `body[8].fpDate*: string`; `body[8].fpAmount*: string`; `body[9].type_key*: string="motor_vehicle_sale_invoice"`; `body[9].fpCode*: string`; `body[9].fpNumber*: string`; `body[9].fpDate*: string`; `body[9].fpNoTaxAmount*: string`; `body[10].type_key*: string="used_car_purchase_invoice"`; `body[10].fpCode*: string`; `body[10].fpNumber*: string`; `body[10].fpDate*: string`; `body[10].fpAmount*: string`; `body[11].type_key*: string="electronic_air_transport"`; `body[11].fpNumber*: string`; `body[11].fpDate*: string`; `body[11].fpAmount*: string`; `body[12].type_key*: string="electronic_train_ticket"`; `body[12].fpNumber*: string`; `body[12].fpDate*: string`; `body[12].fpAmount*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"result":"object","metadata":"object"},"null"]}}
```


### 卡证

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```


### 采购订单

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```


### 海外发票和收据

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.file_url: string / null`; `body.file_name: string`; `body.enable_multi_ticket: boolean=true`; `body.enable_field_value_translation: boolean / null`; `body.app_id: string / null`; `body.enable_highlight: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null"},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="zh" {"zh","en"}`; `body.file_url: string / null`; `body.file_name: string`; `body.enable_multi_ticket: boolean=true`; `body.enable_field_value_translation: boolean / null`; `body.app_id: string / null`; `body.enable_highlight: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null"},"null"]}}
```


## 常用嵌套参数

### `DocumentRecognizeModelParams`

`recognize_config: object`

### `DocumentRecognizeConfig`

`recognize_mode: string="standard" {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `enable_highlight: integer=1 {0,1}`; `remove_header_footer: boolean=false`; `enable_pdf_parse: boolean=false`; `pdf_pic_second_parsing: boolean=false`; `enable_stamp_recognition: boolean=false`

### `RoutedExtractionModelParams`

`pages: array[integer] / null=null`; `enable_highlight: boolean / null=null`; `enable_field_value_translation: boolean / null=null`; `enable_confidence: boolean / null=null`

### `ClassificationModelParams`

`pages: array[integer] / null=null`

### `DocFlowInputFile`

`url*: string`; `name*: string`; `mime_type*: string`; `size: integer`; `metadata: object / null`

### `CollaborationRuleItem`

`rule_dimension*: string`; `rule_setting*: string`
