---
title: "ADP agent guide"
description: "A self-contained reference for connection, routing, request parameters, response shapes and error handling."
---

> Generated from the published OpenAPI files by `scripts/generate-agent-guide.py`.

This single Markdown file contains the integration essentials and the complete operation index. Parameters and response shapes below are generated from the English OpenAPI specification. Type strings in response shapes describe structure; they are not literal response values.

## Choose an integration

| Situation | Entry point | Scope |
| --- | --- | --- |
| Application code or a complete workflow integration | REST OpenAPI; send `X-API-KEY` | Public document, application, workflow and collaboration APIs |
| Desktop processing with local files | ADP CLI after installing it and configuring the matching region | Parsing, extraction, custom apps, webhooks and human review; no workflow or classification command in the verified CLI release |
| An agent with remote MCP support | Configure the hosted ADP MCP connection in the host | Only tools actually advertised by that connection; the host must upload local attachments |
| An agent needing local MCP file access | Configure `npx -y @laiye-adp/mcp` with its environment variables | Node.js 20+; local means the MCP process filesystem, not the user browser filesystem |

Installing a Skill does not install a CLI or connect an MCP server. These integrations do not share every feature or automatically share credentials. Use the exposed tool schema or `adp schema` for the installed version.

## Connection and authentication

| Region | Base URL | Credential |
| --- | --- | --- |
| Mainland China | `https://adp.laiye.com` | API Key issued in that environment |
| Global | `https://adp-global.laiye.com` | API Key issued in that environment |

Get the Key from the matching ADP account. REST uses `X-API-KEY`, not an assumed Bearer replacement. Keep the Key out of source control and logs. For public-cloud document APIs, use the documented `tenant_name=laiye`; a dedicated deployment must use its assigned host and tenant. Language and tenant are not region selectors. Hosted MCP uses its configured host; the current Node MCP uses `ADP_ACCEPT_LANGUAGE` / `accept_language` to select its documented regional endpoint. OAuth MCP connections are authorized through the host and do not require copying an API Key into the Skill.

## First document smoke test

The fixed public sample is `https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf`. It is a one-page plain-text PDF for testing parsing, not an invoice or a model-quality benchmark. Fetching the sample does not call ADP; submitting it to ADP may consume credits.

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

## Routing and result handling

- Use the matching preset for invoices, receipts, cards and purchase orders; prefer a documented fast mode when available. Custom extraction uses an owned `app_id`.
- Parsing does not require an extraction app. For custom extraction, obtain the intended application ID; do not enumerate unrelated applications for a known preset.
- Do not list custom applications or workflows by default. Enumerate them only when the user explicitly requests it.
- Official workflows include accounts payable, expense reimbursement and financial reporting. Create/publish from a template and run its account application ID, or use a documented fixed template ID where supported. A fixed template ID is not an account application ID for application-scoped upload.
- Workflow files are uploaded as binary multipart data. Use the successful upload response URL in the documented run input; a local path, upload authorization URL or arbitrary file ID is not a document URL.
- Check HTTP status first, then the actual business envelope, then task status. Not all endpoints share an envelope: `/user/payment` returns the account object directly.
- Extraction/parsing task status values: `0` unknown, `1` ready, `2` running, `4` success, `5` failure, `6` cancelled/rejected. Classification, routed extraction and workflows have separate contracts; only workflow `succeeded` is workflow success.
- Keep document `task_id`, workflow `run_id`, and collaboration task IDs distinct. Query the endpoint matching the operation that created the task.
- A timed-out or disconnected POST may already have been accepted. Preserve IDs and query existing work; do not resubmit automatically.

## Integration pitfalls and current limits

- `file_url` and `file_base64` are alternative document inputs; use an accessible HTTP(S) URL, not `file://`.
- Request switches such as `enable_highlight` belong at the documented top level, not arbitrarily inside `model_params`. Preserve false, null and omitted values.
- Route by the known API operation. There is no universal returned `response_type` discriminator in the current contract.
- `spreadsheet_billing` reports spreadsheet processing units. It is not `usage.credits_consumed`, nor a per-request credit breakdown.
- A missing Key, an invalid Key, a wrong host and permission errors can have different HTTP/body shapes. A 404 is not by itself proof that the Key is invalid.
- Error bodies are not universally `{error:{name,retryable,fix}}`. Inspect the actual response; validation may use `detail[]`, while other failures use `code/message/tips` or `detail`.
- No public `/whoami` or version response shape is promised here. If needed, use the documented read-only Webhook event catalog for authentication diagnostics; do not add a balance precheck before every processing call.
- Concurrency, request rate and client timeout are different controls. Do not assume concurrency excess always queues, invent plan limits, or automatically retry processing POSTs after 429/timeouts.

## Generated operation reference

`*` marks a required field; `=value` is the documented default and `=…` omits a long default (see the OpenAPI schema for its value). `body[n]` denotes alternative request shapes, not simultaneously required inputs. Fields inside nested objects remain governed by their schema. All operations below use the selected Base URL and `X-API-KEY`.

### Create an application from a workflow template

`POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`

Inputs: `body.template_key*: string {"finance_payable","expense_reimbursement","financial_report_extraction"}`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"template_key":"string","template_version":"string","application_id":"string","application_name":"string","release_version_id":"string","application_status":"string {\"published\"}","can_run":"boolean"},"null"]}}
```

### Extract document (sync)

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.app_id: string / null`; `body.file_url: string / null`; `body.file_name: string`; `body.with_rec_result: boolean=false`; `body.model_params: object / null`; `body.enable_cross_page_enhancement: boolean / null`; `body.enable_highlight: boolean / null`; `body.enable_field_value_translation: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`; `body.enable_multi_ticket: boolean / null=true`; `body.card_type: string / null`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","collaboration_result":"array[object]","output_result":"array[object]","metadata":"object / null","aigc":{"oneOf":["object","null"]},"spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","spreadsheet_billing":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null","classify_result":{"anyOf":["object","null"]},"document_classification_detail":"object / null"},"null"]}}
```

### Create document extraction task

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.app_id: string / null`; `body.file_url: string / null`; `body.file_name: string`; `body.with_rec_result: boolean=false`; `body.model_params: object / null`; `body.enable_cross_page_enhancement: boolean / null`; `body.enable_highlight: boolean / null`; `body.enable_field_value_translation: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`; `body.enable_multi_ticket: boolean / null=true`; `body.card_type: string / null`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

### Query document extraction result

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","extraction_result":"array[object]","extract_config_version":"string","collaboration_result":"array[object]","output_result":"array[object]","metadata":"object / null","aigc":{"oneOf":["object","null"]},"spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","spreadsheet_billing":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null","classify_result":{"anyOf":["object","null"]},"document_classification_detail":"object / null"},"null"]}}
```

### Recognize document (sync)

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].app_id*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].model_params: object`; `body[2].app_id*: string`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","metadata":"object","aigc":{"oneOf":["object","null"]},"convert_result":"object","spreadsheet":"object"},"null"]}}
```

### Create document recognition task

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize/create/task`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].app_id*: string`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].model_params: object`; `body[2].app_id*: string`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

### Query document recognition result

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/recognize/query/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`; `header.accept-language: string="en" {"zh","en"}`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","message":"string","status":"integer {0,1,2,4,5,6}","doc_recognize_result":"array[object]","metadata":"object","aigc":{"oneOf":["object","null"]},"convert_result":"object","spreadsheet":"object"},"null"]}}
```

### Convert document (sync)

`POST /open/agentic_doc_processor/{tenant_name}/v1/doc/convert`

Inputs: `path.tenant_name*: string`; `body*: any`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string","img_detail_list":"array[object]","total_num":"integer","metadata":"object","file_type":"string","source_file_type":"string","spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","view_type":"string","page_count":"integer","sheet_count":"integer","logical_unit_count":"integer","document_contents":"array[string]","document_details":"array[any]","warnings":"array[object]","billing":"object"},"null"]}}
```

### Create asynchronous document conversion task

`POST /open/agentic_doc_processor/{tenant_name}/v1/doc/convert/create/task`

Inputs: `path.tenant_name*: string`; `body*: any`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string"},"null"]}}
```

### Query asynchronous document conversion task

`GET /open/agentic_doc_processor/{tenant_name}/v1/doc/convert/query/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"task_id":"string","img_detail_list":"array[object]","total_num":"integer","metadata":"object","file_type":"string","source_file_type":"string","spreadsheet_manifest_file_id":"string","spreadsheet_manifest_url":"string","view_type":"string","page_count":"integer","sheet_count":"integer","logical_unit_count":"integer","document_contents":"array[string]","document_details":"array[any]","warnings":"array[object]","billing":"object"},"null"]}}
```

### List Webhook event catalog

`GET /open/agentic_doc_processor/{tenant_name}/v1/webhook/events`

Inputs: `path.tenant_name*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"events":"array[object]"},"null"]}}
```

### Create Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/create`

Inputs: `path.tenant_name*: string`; `body.webhook_url*: string`; `body.event_types*: array[string]`; `body.app_id: array / null`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"webhook_id":"string"},"null"]}}
```

### List Webhook configurations

`GET /open/agentic_doc_processor/{tenant_name}/v1/webhook/list`

Inputs: `path.tenant_name*: string`; `query.app_id: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"webhook_list":"array[object]"},"null"]}}
```

### Update Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/update`

Inputs: `path.tenant_name*: string`; `body*: any`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"webhook_id":"string"},"null"]}}
```

### Delete Webhook

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/delete`

Inputs: `path.tenant_name*: string`; `body.webhook_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### Query Webhook delivery logs

`POST /open/agentic_doc_processor/{tenant_name}/v1/webhook/logs`

Inputs: `path.tenant_name*: string`; `body.webhook_id: string / null`; `body.start_time: string / null`; `body.end_time: string / null`; `body.page: integer=1`; `body.page_size: integer=20`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"logs":"array[object]","total":"integer","page":"integer","page_size":"integer"},"null"]}}
```

### Create application

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/create`

Inputs: `path.tenant_name*: string`; `body[1].ai_function*: integer=1425 {1425}`; `body[1].app_name*: string`; `body[1].app_label: array[string]`; `body[1].extract_fields*: array[object]`; `body[1].enable_field_value_translation: boolean=false`; `body[1].description: string / null`; `body[1].app_code: string / null`; `body[1].enable_highlight: boolean=false`; `body[1].enable_confidence: boolean=false`; `body[2].ai_function: integer=1406 {1406}`; `body[2].app_name*: string`; `body[2].app_label: array[string]`; `body[2].extract_fields*: array[object]`; `body[2].parse_mode*: string {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `body[2].enable_highlight: boolean / integer`; `body[2].remove_header_footer: boolean=false`; `body[2].enable_pdf_parse: boolean=false`; `body[2].pdf_pic_second_parsing: boolean=false`; `body[2].enable_stamp_recognition: boolean=false`; `body[2].enable_field_value_translation: boolean=false`; `body[2].enable_long_doc: boolean=false`; `body[2].long_doc_config: array[object]`; `body[2].description: string / null`; `body[2].app_code: string / null`; `body[3].ai_function*: integer`; `body[3].app_name*: string`; `body[3].description: string=""`; `body[3].classify_types*: array[object]`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","app_name":"string","app_label":"array / null","config_version":"string","description":"string / null","app_code":"string / null"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### Delete extraction application

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/delete`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"success":"boolean","message":"string"},"null"]}}
```

### Update application

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/update`

Inputs: `path.tenant_name*: string`; `body[1].app_id*: string`; `body[1].app_name: string`; `body[1].config_version: string=""`; `body[1].app_label: array[string]`; `body[1].extract_fields: array[object]`; `body[1].enable_field_value_translation: boolean / null=null`; `body[1].description: string / null`; `body[1].app_code: string / null`; `body[1].enable_highlight: boolean / null=null`; `body[1].enable_confidence: boolean / null=null`; `body[2].app_id*: string`; `body[2].app_name: string`; `body[2].config_version: string`; `body[2].app_label: array[string]`; `body[2].extract_fields*: array[object]`; `body[2].parse_mode*: string {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `body[2].enable_highlight: boolean / integer`; `body[2].remove_header_footer: boolean=false`; `body[2].enable_pdf_parse: boolean=false`; `body[2].pdf_pic_second_parsing: boolean=false`; `body[2].enable_stamp_recognition: boolean=false`; `body[2].enable_field_value_translation: boolean=false`; `body[2].enable_long_doc: boolean=false`; `body[2].long_doc_config: array[object]`; `body[2].description: string / null`; `body[2].app_code: string / null`; `body[3].app_id*: string`; `body[3].ai_function: integer=1426`; `body[3].app_name: string`; `body[3].description: string`; `body[3].classify_types: array[object]`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"config_version":"string / null","description":"string / null","app_code":"string / null","app_id":"string","app_name":"string"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### Get application configuration

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/config`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.config_version: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","app_name":"string","app_label":"array / null","config_version":"string","extract_fields":"array[object]","parse_mode":"string / null","enable_highlight":{"anyOf":["boolean","integer {0,1}","null"]},"remove_header_footer":"boolean / null","enable_pdf_parse":"boolean / null","pdf_pic_second_parsing":"boolean / null","enable_stamp_recognition":"boolean / null","enable_field_value_translation":"boolean / null","enable_long_doc":"boolean","long_doc_config":"array / null","description":"string / null","app_code":"string / null","enable_confidence":"boolean / null"},{"app_id":"string","ai_function":"integer","app_name":"string","description":"string","config_version":"string","classify_types":"array[object]"},"null"]}}
```

### List applications

`GET /open/agentic_doc_processor/{tenant_name}/v1/app-list`

Inputs: `path.tenant_name*: string`; `query.app_name: string`; `query.ai_function: integer`; `query.app_type: integer {0,1}`; `query.with_extra: integer=1 {0,1}`; `query.sort[]: array[string]`; `query.offset: integer=0`; `query.limit: integer=20`; `query.owner_only: boolean=false`; `query.published_only: boolean=false`; `query.with_output_schema: boolean=false`; `query.active_template_only: boolean=false`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":{"anyOf":["object","null"]},"list":"array[object]"},"null"]}}
```

### Delete extraction application configuration

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/version/delete`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.config_version*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"success":"boolean","message":"string"},"null"]}}
```

### Generate extraction field configuration from a sample file

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/field-config/generate`

Inputs: `path.tenant_name*: string`; `body.file_base64: string`; `body.file_url: string`; `body.prompt: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"extract_fields":"array[object]"},"null"]}}
```

### Get credit usage

`GET /open/agentic_doc_processor/{tenant_name}/v1/user/payment`

Inputs: `path.tenant_name*: string`

Response (`application/json`):

```json
{"user_id":"string","payment_type":"string {\"paid\",\"free\"}","concurrency":"integer","total_credits":"number","used_credits":"number","expired_credits":"number","remaining_credits":"number"}
```

### List business workflow templates

`GET /open/agentic_engine/laiye/v1/app/templates`

Inputs: `query.search: string`; `query.offset: integer=0`; `query.size: integer=20`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":"object / null","list":"array[object]"},"null"]}}
```

### List runnable workflow applications

`GET /open/agentic_engine/laiye/v1/app/applications`

Inputs: `query.search: string`; `query.offset: integer=0`; `query.size: integer=20`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"range":"object / null","list":"array[object]"},"null"]}}
```

### Get workflow application details (Limited preview)

`GET /open/agentic_engine/laiye/v1/app/applications/{application_id}`

Inputs: `path.application_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"id":"string","name":"string","description":"string / null","status":"string","tags":"array / null"},"null"]}}
```

### Run workflow application (sync)

`POST /open/agentic_engine/laiye/v1/app/run`

Inputs: `body.application_id*: string`; `body.release_version_id: string`; `body.session_id: string`; `body.files: array[object]`; `body.inputs: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### Create workflow run task

`POST /open/agentic_engine/laiye/v1/app/run/create/task`

Inputs: `body.application_id*: string`; `body.release_version_id: string`; `body.session_id: string`; `body.files: array[object]`; `body.inputs: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### Query workflow run result

`GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`

Inputs: `path.run_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### Rerun workflow

`POST /open/agentic_engine/laiye/v1/app/run/{run_id}/rerun`

Inputs: `path.run_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### Cancel workflow run

`POST /open/agentic_engine/laiye/v1/app/run/{run_id}/cancel`

Inputs: `path.run_id*: string`; `body.reason: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"run_id":"string","status":"string {\"pending\",\"running\",\"succeeded\",\"failed\",\"cancelled\",\"paused\",\"timeout\"}","output":"object / null","error":"string / null","started_at":"string / null","ended_at":"string / null"},"null"]}}
```

### Export workflow runs (Limited preview)

`POST /open/agentic_engine/laiye/v1/app/runs/export`

Inputs: `body.application_id*: string`; `body.run_ids: array / null`; `body.node_ids: array / null`; `body.format: string="excel" {"excel","word","markdown","html","json"}`; `body.report_mode: string="merged" {"merged","per_run","task_data","task_package"}`; `body.include_failed_runs: boolean=false`; `body.primary_key_variable: string / null`; `body.max_text_length: integer / null=10000`; `body.locale: string / null {"zh-CN","en-US",null}`; `body.node_types: array / null`; `body.variable_filters: object / null`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"oneOf":[{"file_id":"string","download_url":"string","filename":"string","file_size":"integer","format":"string {\"excel\",\"word\",\"markdown\",\"html\",\"json\"}","report_mode":"string {\"merged\",\"per_run\",\"task_data\",\"task_package\"}","total_runs":"integer","included_runs":"integer","skipped_runs":"integer","run_summaries":"array[object]","export_time":"string"},"null"]}}
```

### Upload file

`POST /open/agentic_engine/laiye/files/upload`

Inputs: `body.chunk*: string`; `body.application_id: string`; `body.sharing_scope: string="application" {"user","application"}`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","file_name":"string","file_size":"integer","content_type":"string / null","download_url":"string / null"},"null"]}}
```

### Get file information

`GET /open/agentic_engine/laiye/files/{file_id}`

Inputs: `path.file_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","file_name":"string","file_size":"integer","content_type":"string / null","status":"string"},"null"]}}
```

### Create collaboration rule

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/create`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.rule_name*: string`; `body.rule_status: boolean=true`; `body.rule*: array[object]`; `body.rule_logic: integer=1 {1,2}`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### Get collaboration rule

`GET /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/{app_id}`

Inputs: `path.tenant_name*: string`; `path.app_id*: string`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"rule_name":"string","app_id":"string","rule_status":"boolean","rule":"array[object]","rule_logic":"integer","created_at":"string / null","updated_at":"string / null"},"null"]}}
```

### Update collaboration rule

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/update`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.rule_name*: string`; `body.rule_status: boolean=true`; `body.rule*: array[object]`; `body.rule_logic: integer=1 {1,2}`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### Delete collaboration rule

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/rules/delete`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":["object","null"]}}
```

### Get collaboration task

`GET /open/agentic_doc_processor/{tenant_name}/v1/collaboration/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"id":"string","task_number":"string","app_id":"string","app_name":"string / null","rule_id":"string / null","rule_name":"string / null","rule_logic_operator":"string / null","file_id":"string / null","file_name":"string / null","data_id":"string / null","data_name":"string / null","message":"string / null","task_state":"integer","task_state_name":"string / null","completed_time":"string / null","created_at":"string","updated_at":"string","thumbnail_file_url":"string / null","converted_file_url_result":"array / null","extraction_result":"array[object]","collaboration_result":"array[object]","output_result":"array[object]"},"null"]}}
```

### Update collaboration result

`POST /open/agentic_doc_processor/{tenant_name}/v1/collaboration/result/update`

Inputs: `path.tenant_name*: string`; `body.file_task_id*: string`; `body.collaboration_result*: array[object]`

Response (`application/json`):

```json
{"code":"string","message":"string","tips":"string / null","data":{"anyOf":[{"file_status":"integer"},"null"]}}
```

### Query routed extraction task

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed/query/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### Create routed extraction task

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed/create/task`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.app_ids*: array[string]`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string / null=null`; `body.model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### Classify and route extraction (sync)

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/routed`

Inputs: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.app_ids*: array[string]`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string / null=null`; `body.model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"partial_success\",\"failed\"}","granularity":"string","extraction_result":"array[object]","unclassified_pages":"array[integer]"},"null"]}}
```

### Query classification task

`GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify/query/task/{task_id}`

Inputs: `path.tenant_name*: string`; `path.task_id*: string`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### Create classification task

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify/create/task`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string=""`; `body.model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### Classify document (sync)

`POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/classify`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.file_url: string / null=null`; `body.file_base64: string / null=null`; `body.file_name: string=""`; `body.model_params: object`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","status":"string {\"pending\",\"running\",\"success\",\"failed\"}","app_id":"string","config_version":"string","granularity":"string","segments":"array[object]","unclassified_pages":"array[integer]","message":"string"},"null"]}}
```

### Publish extraction configuration

`POST /open/agentic_doc_processor/{tenant_name}/v1/app-manage/version/publish`

Inputs: `path.tenant_name*: string`; `body.app_id*: string`; `body.config_version: string / null=null`

Response (`application/json`):

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"app_id":"string","config_version":"string","published":"boolean"},"null"]}}
```

## Preset extraction contracts

### Domestic general bills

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


### Cards and certificates

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string {"ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8","ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c","ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4","ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5","ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7","ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4","ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1","ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b","ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b","ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b","ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c"}`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```


### Purchase orders

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body[1].file_url*: string`; `body[1].file_name: string`; `body[1].app_id*: string`; `body[1].with_rec_result: boolean=false`; `body[2].file_base64*: string`; `body[2].file_name: string`; `body[2].app_id*: string`; `body[2].with_rec_result: boolean=false`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]}},"null"]}}
```


### Global Invoices and receipts

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.file_url: string / null`; `body.file_name: string`; `body.enable_multi_ticket: boolean=true`; `body.enable_field_value_translation: boolean / null`; `body.app_id: string / null`; `body.enable_highlight: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null"},"null"]}}
```

- `POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/create/task`: `path.tenant_name*: string`; `header.accept-language: string="en" {"zh","en"}`; `body.file_url: string / null`; `body.file_name: string`; `body.enable_multi_ticket: boolean=true`; `body.enable_field_value_translation: boolean / null`; `body.app_id: string / null`; `body.enable_highlight: boolean / null`; `body.enable_confidence: boolean / null`; `body.file_base64: string / null`; `body.app_key: string / null`; `body.app_secret: string / null`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","metadata":"object"},"null"]}}
```

- `GET /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract/query/task/{task_id}`: `path.tenant_name*: string`; `path.task_id*: string`

```json
{"code":{"oneOf":["string","integer"]},"message":"string","tips":"string / null","data":{"anyOf":[{"task_id":"string","file_url":"string","status":"integer {0,1,2,4,5,6}","message":"string","extract_config_version":"string","metadata":"object / null","aigc":"object / null","doc_recognize_result":"array[object]","extraction_result":"array[object]","classify_result":{"anyOf":["object","null"]},"ticket_count":"integer / null","tickets":"array / null","page_labels":"array / null"},"null"]}}
```


## Shared nested parameters

### `DocumentRecognizeModelParams`

`recognize_config: object`

### `DocumentRecognizeConfig`

`recognize_mode: string="standard" {"standard","advance","agentic","fast_vlm","agentic_v2","thai_ocr"}`; `enable_highlight: integer=1 {0,1}`; `remove_header_footer: boolean=false`; `enable_pdf_parse: boolean=false`; `pdf_pic_second_parsing: boolean=false`; `enable_stamp_recognition: boolean=false`

### `RoutedExtractionModelParams`

`pages: array[integer] / null=null`; `enable_highlight: boolean / null=null`; `enable_field_value_translation: boolean / null=null`; `enable_confidence: boolean / null=null`

### `ClassificationModelParams`

`pages: array[integer] / null=null`

### `CollaborationRuleItem`

`rule_dimension*: string`; `rule_setting*: string`
