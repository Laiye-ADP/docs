---
title: "ADP agent guide"
description: "ADP setup, recipes and API quick reference."
---

> Generated from public contracts, not private apps.

Setup, five recipes, all operations' core inputs/responses and essential nested inputs are here; full schemas remain in OpenAPI.

## Connection

| Need | Entry point | First step |
| --- | --- | --- |
| Local files/batches | CLI | Install, run `adp --help` below |
| Agent tools | MCP | Save the host configuration below and connect |
| Application integration | REST | Match Key/host; choose one example below |

CLI (Node.js 20+ and Python 3.10+ required; install only if chosen):
```bash
npm install -g @laiye-adp/cli@2.0.0
adp --help
adp config set
adp config set --region global --lang en
```
Enter the API Key in the terminal when prompted, or reuse a securely configured environment variable. Adjust the example region to match your account. Save connection settings through `config set`; business commands do not accept connection flags such as `--lang`. Use `adp config check` when needed. See the [CLI guide](/en/products/adp-cli).

Configure hosted MCP in a client that supports Streamable HTTP.
```json
{"mcpServers":{"adp":{"url":"https://adp-global.laiye.com/mcp/v2","transport":"streamable-http","headers":{"X-API-KEY":"<your-global-key>"}}}}
```
Local MCP access requires Node.js 20 or later.
```json
{"mcpServers":{"adp":{"command":"npx","args":["-y","@laiye-adp/mcp@2.0.0"],"env":{"ADP_API_KEY":"<your-global-key>","ADP_ACCEPT_LANGUAGE":"en"}}}}
```
Store your API Key in the client's credential settings. For OAuth 2.0 and file upload setup, see [ADP MCP](/en/products/adp-mcp).

### Capability matrix

| Capability | REST | CLI | Hosted MCP | Node.js MCP |
| --- | --- | --- | --- | --- |
| Parse/extract | Yes | `parse`/`extract` | `parse_document`, `extract_document` | Same |
| Document classification | Yes | `classify` | `classify_document` | Same |
| Routed extraction | Yes | No dedicated command | `extract_document_auto_match` | Same |
| Run a published workflow | Yes | No | `run_workflow` | Same |
| Human review | Yes | No dedicated command | No dedicated tools; use REST | Same |
| Webhook management | Yes | `webhook` | No dedicated tools; use REST | Same |
| Local files | Client reads Base64/uploads | Process filesystem | No local access; host uploads | Process filesystem |
| File upload | Multipart | Automatic for local processing inputs | `prepare_file_upload` prepares grants in batches; the host maps files by client_ref and uploads each one | `upload_file` uploads a batch and identifies each result by file_path/file_name |
| Create a custom app | Yes | `apps create` | `create_app` | Same |

For multiple local files, include them in one `upload_file` files array when practical. The tool starts their uploads concurrently and returns individual results. Each Node.js result retains index, the original input file_path, and the original local file_name so files with the same name in different directories remain distinguishable. If the filename cannot be determined, file_name may be empty; locate the item by file_path and index. Use status to read each successful item's data.download_url and continue processing. Handle only failed items according to error; when acceptance_unknown=true, first confirm whether the item was accepted instead of blindly retrying the batch. Hosted connections still map files and grants by client_ref. Prepare 1–20 independent grants per `prepare_file_upload` call and split larger sets into preparation batches. The host may start each file's HTTP upload concurrently but must use that file's own headers and form_fields. Automatic concurrent scheduling depends on host support. Uploads do not consume parsing or extraction processing slots and have no separate upload-concurrency business allowance; file-size, storage-capacity, file-count, connection, and service-resource constraints still apply.

MCP parsing, extraction, and classification take files through `file_url` only. Upload local files first, then pass each successful item's `data.download_url` as `file_url`. Use an existing downloadable HTTP(S) address directly when available.

In MCP, use `create_app` to save reusable rules. For an extraction app, pass `app_name` and `extract_fields`. The default `engine_type` is `extract`. Use the returned `app_id` with `extract_document`. To identify document types and their pages, reuse a suitable classification app owned by the current account. To create one, pass `app_name`, `engine_type=classify`, and `classify_types` with a `category_key` and `type_name` for each category.

Pass the classification app's `app_id` and one file's `file_url` to `classify_document`. Results list each document type and its original page numbers, along with unclassified pages. For multiple files, call once per file and group the results by input file. With `wait=false`, pass the returned `task_ref` to `get_task` to query the background task.

For mixed files, check `tools/list` for `extract_document_auto_match`. Call `list_apps` with `engine_type=extract` and `source=custom`, then select results with `supports_auto_match_extraction=true`. For known IDs, check `get_app`. Pass 1–10 distinct app IDs in `app_ids` alongside `file_url`. Set top-level `enable_page_segmentation=true` for multiple receipts per page. With `wait=false`, pass the original `task_ref` (`kind=routed_extract`) to `get_task`. Read each entry in `data.extraction_result[].object_values[]`, keep separate documents on the same page, and check for `partial_success` and `data.unclassified_pages`. Check `usage.settlement_status` and [verify the debit](/en/mcp/tools#check-routed-extraction-charges) with `usage.settled_credits` after settlement. See the [example](/en/mcp/examples#extract-from-a-mixed-file).

MCP uses `get_task` to query and `cancel_task` to cancel document tasks. Pass either `task_ref` or `task_id` plus `task_type`. Cancellation is limited to unclaimed queue entries for parsing, single-app extraction, or classification. The CLI uses `query` and `cancel` in the matching document group, for example `adp extract query --file tasks.json --watch --json`. One-off field extraction is synchronous and cannot be queried or cancelled.

Check `tools/list` for `run_workflow` on the current MCP connection. Call `list_apps` with `engine_type=workflow` and pass the published workflow’s `data.list[].app_id` as `app_id` to `run_workflow`. Provide `inputs` and `files[].url` as required by the app. Only existing workflows can run. Template IDs and past `run_id` values cannot start a run. For background runs, set `wait=false` and pass the returned `task_ref` to `get_task`. Workflows do not support `cancel_task`. If submission is uncertain, check the run history to avoid duplicate execution. See [Run an existing workflow](/en/mcp/examples#run-an-existing-workflow).

## Region and credentials

| Region | Get a Key | REST Base URL / hosted MCP |
| --- | --- | --- |
| Mainland China | [Get an API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp/v2` |
| Global | [Get an API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp/v2` |

Reject absent/blank `ADP_API_KEY` before requests; obtain above, save in host credentials/env. Never print/commit/trace Keys. REST: `X-API-KEY`, not Bearer; public `tenant_name=laiye`, dedicated assigned values.
The connection address selects the region for REST and hosted MCP. When troubleshooting manually, check the Key in its issuing region. A 404 alone does not identify the cause.

Node.js MCP can detect the public cloud region of an API Key or use an explicit region, API address, or saved CLI credentials. Set `ADP_ACCEPT_LANGUAGE` to choose the response language independently.
No per-call credit/auth precheck. Optional diagnostics: read-only `GET /open/agentic_doc_processor/laiye/v1/webhook/events`. On an actual insufficient-credit error, stop resubmitting and use the matching platform.
For initial setup or troubleshooting, see [connectivity and authentication checks](/en/api-reference/request-guide).

## Optional paid smoke test

Sample: `https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf`, one plain-text PDF page, not an invoice benchmark. Processing may cost credits: choose one language, run once with user consent, never automatically. The official parsing app_id is supplied; no custom app is needed.
Requires Bash+curl+jq, Python stdlib, or Node.js 20+. Set the Key securely; examples default to global. Change Key/`ADP_BASE_URL` together to switch regions.
```bash
case "${ADP_API_KEY:-}" in *[![:space:]]*) ;; *) echo 'Missing ADP_API_KEY' >&2; exit 1 ;; esac
command -v jq >/dev/null || { echo 'Install jq' >&2; exit 1; }
ADP_BASE_URL="${ADP_BASE_URL:-https://adp-global.laiye.com}"
ADP_TENANT="${ADP_TENANT:-laiye}"
response_file=$(mktemp) || exit 1
trap 'rm -f "$response_file"' EXIT
if ! http=$(curl --silent --show-error --max-time 120 --output "$response_file" --write-out '%{http_code}' \
  "$ADP_BASE_URL/open/agentic_doc_processor/$ADP_TENANT/v1/app/doc/recognize" \
  --header "X-API-KEY: $ADP_API_KEY" --header 'Content-Type: application/json' \
  --data '{"app_id":"ootb_k7m2x9p4v1n8w3q6r5t0y2b4","file_url":"https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"}'); then
  echo 'POST outcome unknown; preserve task_id; do not resend' >&2; exit 1
fi
case "$http" in 2??) ;; *) echo "HTTP $http" >&2; exit 1 ;; esac
jq -e 'has("code") and (.code == "success" or .code == 200)' "$response_file" >/dev/null || { echo 'Business failure' >&2; exit 1; }
jq -e '.data.status == 4' "$response_file" >/dev/null || { jq '{task_id:.data.task_id,status:.data.status}' "$response_file"; exit 1; }
jq '.data' "$response_file"
```

Python stdlib:
```python
import json, os, urllib.request, urllib.error
key = os.environ.get("ADP_API_KEY", "")
if not key.strip():
    raise SystemExit("Missing ADP_API_KEY")
base = os.environ.get("ADP_BASE_URL", "https://adp-global.laiye.com")
tenant = os.environ.get("ADP_TENANT", "laiye")
payload = {"app_id":"ootb_k7m2x9p4v1n8w3q6r5t0y2b4","file_url":"https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"}
request = urllib.request.Request(
    f"{base}/open/agentic_doc_processor/{tenant}/v1/app/doc/recognize",
    data=json.dumps(payload).encode(),
    headers={"X-API-KEY": key, "Content-Type": "application/json"}, method="POST")
try:
    with urllib.request.urlopen(request, timeout=120) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError(f"HTTP {response.status}")
        result = json.load(response)
except urllib.error.HTTPError as error:
    raise RuntimeError(f"HTTP {error.code}") from error
except (urllib.error.URLError, TimeoutError) as error:
    raise RuntimeError("POST outcome unknown; preserve task_id; do not resend") from error
if not isinstance(result, dict) or result.get("code") not in ("success", 200):
    raise RuntimeError("Business failure; inspect code/message/tips")
data = result.get("data")
data = data if isinstance(data, dict) else {}
if data.get("status") != 4:
    raise RuntimeError(f"Preserve task_id={data.get('task_id')}, status={data.get('status')}")
print(json.dumps(data, ensure_ascii=False))
```

JavaScript: Node.js 20+:
```javascript
const key = process.env.ADP_API_KEY;
if (!key?.trim()) throw new Error("Missing ADP_API_KEY");
const base = process.env.ADP_BASE_URL ?? "https://adp-global.laiye.com";
const tenant = process.env.ADP_TENANT ?? "laiye";
let response;
try {
  response = await fetch(`${base}/open/agentic_doc_processor/${tenant}/v1/app/doc/recognize`, {
    method: "POST", headers: { "X-API-KEY": key, "Content-Type": "application/json" },
    body: JSON.stringify({"app_id":"ootb_k7m2x9p4v1n8w3q6r5t0y2b4","file_url":"https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"}), signal: AbortSignal.timeout(120000),
  });
} catch (error) {
  throw new Error("POST outcome unknown; preserve task_id; do not resend", { cause: error });
}
if (!response.ok) throw new Error(`HTTP ${response.status}`);
const result = await response.json();
if (!result || !Object.hasOwn(result, "code") || !["success", 200].includes(result.code)) {
  throw new Error("Business failure; inspect code/message/tips");
}
if (result.data?.status !== 4) {
  throw new Error(`Preserve task_id/status: ${result.data?.task_id}/${result.data?.status}`);
}
console.log(result.data);
```

## Task recipes

Prefer published fast options; never invent fast IDs. Do not list custom apps/workflows unless requested; use known owned `app_id` directly.

### 1. Invoices, cards, purchase orders, delivery notes, and goods receipt notes

Public preset `app_id` values; no private inventory needed:
| Capability | `app_id` | Selection |
| --- | --- | --- |
| Domestic bills | `ootb_v9x2y5z8a1b4c7d0e3f6h9j1k4m7` | preset |
| Purchase orders | `ootb_m9n2p5q8r1t4v7w0x3y6z9a2b5` | preset |
| [Delivery notes](/en/guide/extraction/delivery-notes) | `ootb_q6v8k2m4t7p9r3w5x1n0z8c2h6j4` | preset |
| Document parsing | `ootb_k7m2x9p4v1n8w3q6r5t0y2b4` | preset |
| [Goods receipt notes](/en/guide/extraction/receiving-notes) | `ootb_s4y7b1f9n2d5k8w3m6p0t7r2v9x5` | preset |
| [Global invoices and receipts (international)](/en/guide/extraction/overseas-invoices) | `ootb_r3s6t9u2v5w8x1y4z7a0b3c6d9e2` | preset |
| [Global invoices and receipts (Southeast Asia)](/en/guide/extraction/overseas-invoices) | `ootb_u2v5w8x1y4z7a0b3c6d9e2f5g8` | preset |
| Bank card | `ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8` | preset |
| Exit-entry permit for Hong Kong and Macao | `ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c` | preset |
| Organization code certificate | `ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4` | preset |
| ID card | `ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5` | preset |
| Household register | `ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7` | preset |
| Chinese passport | `ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4` | preset |
| Vehicle license | `ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1` | preset |
| Account opening permit | `ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b` | preset |
| Driver license | `ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b` | preset |
| Business license | `ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b` | preset |
| Vehicle certificate of conformity | `ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c` | preset |

`app_id` + HTTP(S) `file_url` or `file_base64` → `createDocumentExtractTask` → `data.task_id` → `queryDocumentExtractTask` → `status=4`: `extraction_result`. Upload optional; paths/authorizations/file_id are not URLs. Use the listed card ID; never guess `card_type`.

### 2. Run official workflows through OpenAPI

Accounts payable `finance_payable`, expenses `expense_reimbursement`, financial reports `financial_report_extraction`; call `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`:
`{"template_key":"financial_report_extraction"}` → `data.application_id` + `data.release_version_id`.
Creates/publishes or reuses an account app; call its returned ID A. Fixed template IDs cannot scope uploads.
`POST /open/agentic_engine/laiye/files/upload` (`multipart/form-data`): `chunk=@report.pdf`, `application_id=A`, `sharing_scope=application`.
Let the client set the upload boundary. For sync and async runs, set `files[].url` to the returned `data.download_url` or an accessible public file URL. For an exact filename or MIME type, use `data.file_name` for `name` and `data.content_type` for `mime_type`.
`POST /open/agentic_engine/laiye/v1/app/run/create/task`: `{"application_id":"A","files":[{"url":"<download_url>"}]}`.
Optional: published `inputs`, version ID. `data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`; only `succeeded`: consume `output`; failure: inspect `error`; `paused` is not success.
For synchronous workflow results and terminal queries, `usage.credits_consumed` is the recorded total. Check `usage.settled_credits` only when `usage.settlement_status=settled`. For pending charges, query the same `run_id` or call MCP v2 `get_task` with the original `task_ref`. Treat missing amounts as unavailable.

### 3. Custom extraction

To extract fields defined for a single request, use [Extract document](/en/api-reference/adp-api/document-extraction/extract-document-direct-fast). Pass one `file` and 1–20 `fields`, then read the synchronous result in `data.extraction_result`.
Set `fields[].field_type` when the user's request makes the type clear. List known table columns in `sub_fields`. Columns with only a `name` default to `string`. Let the service infer uncertain types and missing column lists. Add a `prompt` only for specific requirements.
Create only when requested: `{"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]}`. Tables require `field_type=table` plus `sub_fields`. A returned `config_version` is not publication; publish as needed.
Single-app top-level `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement`: omitted/null inherit, false disables; one call. Cross-page requires highlight/confidence=false. High-speed extraction omits parsing results even with `with_rec_result=true`.

For purchase orders, cards, and certificates, set top-level `enable_field_value_translation` to `true` in a sync request or when creating an async task. In each field or table cell, read `field_value_translation` in `field_values`. Use the original `field_value` if the translation is missing or empty.

For global invoices and receipts (1423, 1424), set top-level `enable_field_post_processing` on a single-app sync request or when creating an async task. Use `true` to enable or `false` to disable field post-processing for this call only. Omit or pass `null` to inherit the app setting.
### 4. Human review

High-speed (`ai_function=1425`) and standard (`1406`) custom extraction both support human review. Enable review rules on a published app. Set `model_params.disable_collaboration` to `0` to apply the rules (async default) or `1` to skip review (sync default). Use async extraction to track progress.
Use the actual field name for `rule_dimension` and the review trigger for `rule_setting`. Set `rule_logic` to 1 for OR or 2 for AND. Verify rule changes with new files.
Save extraction `data.task_id` and `data.metadata.collaboration_task_id`. The latter goes in `/collaboration/task/{task_id}` and correction `file_task_id`, not extraction ID/task_number/data_id. `task_state`:1 waiting/2 review/3 auto-pass/4 reviewed/5 failed/6 cancelled; submit only at2.
Correction: `{"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]}`. Table `table_values`:rows→cells, values `[{"field_value":"corrected","references":[]}]`; replaces whole table, preserve rows/field_key/references. Submission completes review; re-query even on error. Extract ID gives final `output_result`.

### 5. Classification and classify-and-extract

Classification app: `{"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]}`. `/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`; read `segments[].category_key/category_name/pages` and `unclassified_pages`. Where supported, set `enable_page_segmentation` at the top level when creating or updating the app. It defaults to false and keeps its value if omitted on update. For synchronous or asynchronous classification, pass top-level `enable_page_segmentation` to override just that request. Omit it to inherit the app setting. For `granularity=mixed`, read `page` and `bbox_2d` for each entry in `segments[].page_regions`. Treat entries without regions as whole pages. Keep separate instances with the same category and page. Where version publishing is supported, classification uses the published version first. Check `data.config_version`.
Submit `app_ids` with 1–10 apps of types 1425/1423/1424 to `/app/doc/extract/routed` or `/app/doc/extract/routed/create/task`. Matching uses names and descriptions. Trimmed names must be unique ignoring case. Query `/app/doc/extract/routed/query/task/{task_id}` for async tasks. Set `model_params.enable_page_segmentation=true` for multiple documents on one page. Iterate `extraction_result[].object_values[]` grouped by app. For `granularity=mixed` inspect each entry for `page_regions` and keep distinct entries with the same page number. Check each `status` on `partial_success`.
For routed extraction, synchronous results and final asynchronous queries can include top-level `usage` with the original page count `num_pages`, recorded credits `credits_consumed` and `billing_breakdown` (`split_classification` and `extraction`). Check `settled_credits` only when `settlement_status=settled`. For `pending`, query the same asynchronous task later. An `unknown` status or missing amount does not imply zero. Classification may incur a charge even with no matches. Avoid resubmitting the file to check charges.
Both accept PDF, PNG, or JPEG files up to 100 MiB and 260 original pages. Choose exactly one file source. Page numbers start at 1. Classification states: pending/running/success/failed/cancelled. Routing states: pending/running/success/partial_success/failed. Sync classification task_id cannot be queried asynchronously.

## Results and SDKs

Check HTTP→business code→task state; missing code is not success. Extract/parse:0 unknown/1 ready/2 running/4 success/5 failed/6 cancelled, not string states. `/user/payment` has no code/data. Conversion may return HTTP200/code=success/data=null.
Supporting service versions return fixed data.response_type tags: extraction/four presets=extract, recognition=recognize, classification=classify, routing=routed_extract; conversion has no common tag. Older responses may omit it: identify by operation, never insert a tag or treat it as task success. A creation tag is not completion; keep IDs/query. Timed-out POSTs may be accepted: never auto-resubmit. Rate/concurrency/timeouts differ; no queue guarantee. Inspect actual detail[]/detail/code/message/tips. `spreadsheet_billing`/`billing` measure processing units; missing/null/{} does not establish zero credits. No unified usage: do not infer per-call cost from balance differences or preflight credits on every call.
On supporting deployments, successful app-backed extraction (including presets) and recognition results can include top-level `usage` in normal synchronous POSTs and their async GET queries. `usage.num_pages` counts reliable processing-range pages, not billed quantity. `usage.credits_consumed` is the recorded total and agrees with the sum of `usage.billing_breakdown` when available. The total may be partial or appear without subtotals; it is not an estimate or the final deduction. Supporting sync extraction waits a limited time for directly linked credit records to be saved, not for confirmation of the final deduction. A timeout or save failure can leave the extraction successful but omit the total and subtotals. Sync recognition does not add a wait for records. Top-level `recorded_credits` is async GET only and agrees with the nested total when both are present. Missing is not zero; do not resubmit or add polling.
Pending document Open error enhancement covers reviewed branches on 12 extraction/recognition/classification/routing endpoints (presets reuse extraction routes). Optional top-level `error={code,retryable:false,fix}` does not replace the outer code. FILE_SOURCE_REQUIRED: correct file input; APPLICATION_NOT_AVAILABLE: check app/account/region; TASK_NOT_AVAILABLE: verify the original task and matching query. Follow localized fix, never replay unchanged or recreate chargeable tasks. Older deployments/uncovered failures may omit error; absence is not success and non-null error stops success handling. Auth/422, conversion/workflows, unknown errors, terminal task failures and credits have no guarantee of this object. No SDK automatic retry is added.
`operationId` is not a promised official SDK method; inspect generated signatures, e.g. Python may map `createDocumentExtractTask` to `create_document_extract_task`.
Uploads support up to 200 MiB per file. Older deployments may enforce a 64 MiB limit. Check the [file formats and processing limits](/en/guide/file-limits) for the intended operation before uploading.
For batch submission, backoff, and polling, see [rate limits, concurrency, and timeouts](/en/guide/rate-limits).

## Core API reference

D=`/open/agentic_doc_processor/{tenant_name}/v1`; W=`/open/agentic_engine/laiye`. Every path placeholder is a required string; public-cloud tenant_name=laiye. Send X-API-KEY on every request; optional accept-language is zh/en (default zh on CN, en on EN). P profiles describe JSON body unless marked multipart; q means query. `*` is unconditionally required; union rules additionally require the stated branches. Declared defaults use `=`, vary by branch where listed, and are not inferred. Advanced optional inputs omitted from this core guide must not be invented.

|operationId|Method/path|Input|HTTP200|Group|
|---|---|---|---|---|
|createWorkflowApplicationFromTemplate|POST W/v1/app/applications/create-from-template|P1|E+S1|Application management|
|extractDocument|POST D/app/doc/extract|P2|E+S2+usage?|Document extraction|
|createDocumentExtractTask|POST D/app/doc/extract/create/task|P2|E+S3|Document extraction|
|queryDocumentExtractTask|GET D/app/doc/extract/query/task/{task_id}|—|E+S2+recorded_credits?+usage?|Document extraction|
|submitCalibrationDocument|POST D/app/calibration/documents|P3|E+S4|Document extraction|
|getCalibrationImport|GET D/app/calibration/imports/{import_id}|—|E+S4|Document extraction|
|cancelDocumentExtractTask|POST D/app/doc/extract/cancel/task/{task_id}|—|E+S5|Document Extraction|
|recognizeDocument|POST D/app/doc/recognize|P4|E+S6+usage?|Document recognition|
|createDocumentRecognizeTask|POST D/app/doc/recognize/create/task|P4|E+S7|Document recognition|
|queryDocumentRecognizeTask|GET D/app/doc/recognize/query/task/{task_id}|—|E+S6+recorded_credits?+usage?|Document recognition|
|cancelDocumentRecognizeTask|POST D/app/doc/recognize/cancel/task/{task_id}|—|E+S5|Document Parsing|
|extractDocumentDirectFast|POST D/app/doc/extract/direct-fast|P5|E+S8|Document extraction|
|convertDocument|POST D/doc/convert|P6|E+S9|Document conversion|
|createDocumentConvertTask|POST D/doc/convert/create/task|P7|E+S10|Document conversion|
|queryDocumentConvertTask|GET D/doc/convert/query/task/{task_id}|—|E+S9|Document conversion|
|listWebhookEvents|GET D/webhook/events|—|E+S11|Webhook|
|createWebhook|POST D/webhook/create|P8|E+S12|Webhook|
|listWebhooks|GET D/webhook/list|—;q:app_id:str|E+S13|Webhook|
|updateWebhook|POST D/webhook/update|P9|E+S12|Webhook|
|deleteWebhook|POST D/webhook/delete|P10|E+S14|Webhook|
|queryWebhookLogs|POST D/webhook/logs|P11|E+S15|Webhook|
|listExtractionTemplates|GET D/app-manage/templates|—;q:template_type:"all"/"extract"/"workflow"="all";with_output_schema:bool=false|E+S16|app-manage|
|getAppTemplate|GET D/app-manage/templates/{template_key}|—|E+S17|app-manage|
|createExtractionApp|POST D/app-manage/create|P12|E+S18|Application management|
|deleteExtractionApp|POST D/app-manage/delete|P13|E+S19|Application management|
|updateExtractionApp|POST D/app-manage/update|P14|E+S20|Application management|
|getExtractionAppConfig|POST D/app-manage/config|P15|E+S21|Application management|
|deleteExtractionAppVersion|POST D/app-manage/version/delete|P16|E+S19|Application management|
|generateExtractionFieldConfig|POST D/app-manage/field-config/generate|P17|E+S22|Application management|
|generateClassificationFieldConfig|POST D/app-manage/classify-config/generate|P18|E+S23|Application management|
|getUserPayment|GET D/user/payment|—|bare+S24|Account|
|listBusinessWorkflowTemplates|GET W/v1/app/templates|—;q:search:str;offset:int=0;size:int=20|E+S25|Application management|
|listWorkflowApplications|GET W/v1/app/applications|—;q:search:str;offset:int=0;size:int=20|E+S26|Workflow|
|getWorkflowApplication|GET W/v1/app/applications/{application_id}|—|E+S27|Workflow|
|runWorkflowApp|POST W/v1/app/run|P19|E+S28+usage?|Workflow|
|createWorkflowRunTask|POST W/v1/app/run/create/task|P19|E+S28|Workflow|
|queryWorkflowRunTask|GET W/v1/app/run/query/task/{run_id}|—|E+S28+usage?|Workflow|
|rerunWorkflowRunTask|POST W/v1/app/run/{run_id}/rerun|—|E+S28|Workflow|
|cancelWorkflowRunTask|POST W/v1/app/run/{run_id}/cancel|P20|E+S28|Workflow|
|exportWorkflowRuns|POST W/v1/app/runs/export|P21|E+S29|Workflow|
|uploadWorkflowFile|POST W/files/upload|P22|E+S30|Workflow files|
|getWorkflowFile|GET W/files/{file_id}|—|E+S31|Workflow files|
|createCollaborationRule|POST D/collaboration/rules/create|P23|E+S14|Human collaboration|
|getCollaborationRule|GET D/collaboration/rules/{app_id}|—|E+S32|Human collaboration|
|updateCollaborationRule|POST D/collaboration/rules/update|P23|E+S14|Human collaboration|
|deleteCollaborationRule|POST D/collaboration/rules/delete|P13|E+S14|Human collaboration|
|getCollaborationTask|GET D/collaboration/task/{task_id}|—|E+S33|Human collaboration|
|updateCollaborationResult|POST D/collaboration/result/update|P24|E+S34|Human collaboration|
|queryRoutedExtractionTask|GET D/app/doc/extract/routed/query/task/{task_id}|—|E+S35+usage?|Document extraction|
|createRoutedExtractionTask|POST D/app/doc/extract/routed/create/task|P25|E+S35|Document extraction|
|extractRoutedDocument|POST D/app/doc/extract/routed|P25|E+S35+usage?|Document extraction|
|queryClassificationTask|GET D/app/doc/classify/query/task/{task_id}|—|E+S36|Document extraction|
|cancelDocumentClassifyTask|POST D/app/doc/classify/cancel/task/{task_id}|—|E+S5|Document Extraction|
|createClassificationTask|POST D/app/doc/classify/create/task|P26|E+S36|Document extraction|
|classifyDocument|POST D/app/doc/classify|P26|E+S36|Document extraction|
|listApplicationVersions|POST D/app-manage/version/list|P13|E+S37|Application management|
|publishApplicationVersion|POST D/app-manage/version/publish|P27|E+S38|Application management|
|listAppCatalog|GET D/app-catalog|—;q:engine_type:"extract"/"parse"/"classify"/"workflow"/"document";source:"all"/"preset"/"custom"="all";app_name:str;document_type:str;with_output_schema:bool=false;offset:int=0;limit:int=20|E+S39|Application management|
|getParsingApplicationConfiguration|GET D/app-catalog/detail|—;q:app_id*:str|E+S40|Application management|
|updateParsingApplication|POST D/app-catalog/parse/update|P28|E+S40|Application management|

### Preset variants

Reuse the target operation's path and input profile with a preset app_id from the catalog above; no private app inventory is needed. Shapes remain preset-specific.
|operationId|Preset|Target / distinct endpoint|HTTP200|
|---|---|---|---|
|extractDomesticBill|domestic|extractDocument;P29|E+S41+usage?|
|createDomesticBillExtractTask|domestic|createDocumentExtractTask;P29|E+S42|
|queryDomesticBillExtractTask|domestic|queryDocumentExtractTask;—|E+S41+recorded_credits?+usage?|
|verifyDomesticInvoice|domestic|POST D/app/invoice/verify;P30|E+S43|
|extractCardDocument|cards|extractDocument;P31|E+S44+usage?|
|createCardDocumentExtractTask|cards|createDocumentExtractTask;P31|E+S42|
|queryCardDocumentExtractTask|cards|queryDocumentExtractTask;—|E+S44+recorded_credits?+usage?|
|extractPurchaseOrder|orders|extractDocument;P32|E+S44+usage?|
|createPurchaseOrderExtractTask|orders|createDocumentExtractTask;P32|E+S42|
|queryPurchaseOrderExtractTask|orders|queryDocumentExtractTask;—|E+S44+recorded_credits?+usage?|
|extractOverseasDocuments|overseas|extractDocument;P33|E+S45+usage?|
|createOverseasDocumentExtractTask|overseas|createDocumentExtractTask;P34|E+S42|
|queryOverseasDocumentExtractTask|overseas|queryDocumentExtractTask;—|E+S45+recorded_credits?+usage?|

### Request profiles

- P1: `template_key*:str`
- P2: `app_id:str/null;file_url:str/null;file_name:str;with_rec_result:bool=false;model_params:obj/null;enable_cross_page_enhancement:bool/null;enable_highlight:bool/null;enable_field_value_translation:bool/null;enable_invoice_verify:bool/null=false;enable_field_post_processing:bool/null;enable_confidence:bool/null;file_base64:str/null;app_key:str/null;app_secret:str/null;enable_multi_ticket:bool/null=true;card_type:str/null;anyOf(app_id \| app_key+app_secret);anyOf(file_url \| file_base64)`
- P3: `app_id*:CalibrationIdentifier;request_id*:CalibrationIdentifier;client_document_id:CalibrationIdentifier;annotation*:CalibrationAnnotation`
- P4: `app_id*:str;file_url:str;file_name:str;model_params:DocumentRecognizeModelParams;file_base64:str;oneOf(app_id+file_url \| app_id+file_base64)`
- P5: `file*:DirectDocumentExtractFile;fields*:[DirectDocumentExtractField]`
- P6: `file_url:str;file_base64:str;scale:number=1;first_convert_page:int;last_convert_page:int;result_mode:"url"/"base64"="url";oneOf(file_url \| file_base64)`
- P7: `file_url:str;file_base64:str;scale:number=1;first_convert_page:int;last_convert_page:int;oneOf(file_url \| file_base64)`
- P8: `webhook_url*:str;event_types*:[WebhookEventType];app_id:[str]/null`
- P9: `webhook_id*:str;webhook_url:str;event_types:[WebhookEventType];app_id:[str]/null;anyOf(webhook_url \| event_types \| app_id)`
- P10: `webhook_id*:str`
- P11: `webhook_id:str/null;start_time:str/null;end_time:str/null;page:int=1;page_size:int=20`
- P12: `ai_function:1425(default=1425)/1406(default=1406)/1426(default=1426);app_name*:str;app_label:[str];extract_fields:[HighSpeedExtractionFieldConfig]/[ExtractionFieldConfig];enable_field_value_translation:bool=false;description:str/null="";app_code:str/null;enable_highlight:bool/0/1=false;enable_confidence:bool=false;parse_mode:enum(6);remove_header_footer:bool=false;enable_pdf_parse:bool=false;pdf_pic_second_parsing:bool=false;enable_stamp_recognition:bool=false;enable_long_doc:bool=false;enable_page_segmentation:bool=false;classify_types:[ClassificationCategory];oneOf(ai_function+app_name+extract_fields \| app_name+extract_fields+parse_mode \| ai_function=1426:app_name+classify_types)`
- P13: `app_id*:str`
- P14: `app_id*:str;app_name:str;config_version:str;app_label:[str];extract_fields:[HighSpeedExtractionFieldConfig]/[ExtractionFieldConfig];enable_field_value_translation:bool/null;description:str/null;app_code:str/null;enable_highlight:bool/null/0/1;enable_confidence:bool/null;parse_mode:enum(6);remove_header_footer:bool;enable_pdf_parse:bool;pdf_pic_second_parsing:bool;enable_stamp_recognition:bool;enable_long_doc:bool;enable_page_segmentation:bool;classify_types:[ClassificationCategory];document_type:"invoice"/"receipt";reset_fields:bool;enabled_field_keys:[str];custom_fields:[PresetCustomField];custom_table_fields:[PresetTableField];enable_field_post_processing:bool;enable_multi_ticket:bool;anyOf(app_id \| app_id \| app_id \| app_id)`
- P15: `app_id*:str;document_type:"invoice"/"receipt";config_version:str`
- P16: `app_id*:str;config_version*:str`
- P17: `file_base64:str;file_url:str;prompt:str`
- P18: `file_url:str;file_base64:str;prompt:str;oneOf(file_url \| file_base64)`
- P19: `application_id*:str;release_version_id:str;session_id:str;files:[WorkflowInputFile];inputs:obj`
- P20: `reason:str`
- P21: `application_id*:str;run_ids:[str]/null;node_ids:[str]/null;format:"excel"/"word"/"markdown"/"html"/"json"="excel";report_mode:"merged"/"per_run"/"task_data"/"task_package"="merged";include_failed_runs:bool=false;primary_key_variable:str/null;max_text_length:int/null=10000;locale:"zh-CN"/"en-US"/null;node_types:[str]/null;variable_filters:obj/null`
- P22: `multipart:chunk*:binary;application_id:str;sharing_scope:"user"/"application"="application"`
- P23: `app_id*:str;rule_name*:str;rule_status:bool=true;rule*:[CollaborationRuleItem];rule_logic:1/2=1`
- P24: `file_task_id*:str;collaboration_result*:[CollaborationResultField]`
- P25: `app_ids*:[str];file_url:str/null=null;file_base64:str/null=null;file_name:str/null=null;model_params:RoutedExtractionModelParams`
- P26: `app_id*:str;file_url:str/null=null;file_base64:str/null=null;file_name:str="";enable_page_segmentation:bool;model_params:ClassificationModelParams`
- P27: `app_id*:str;config_version:str/null=null`
- P28: `app_id*:str;parse_mode:enum(6);remove_header_footer:bool;enable_highlight:bool;enable_pdf_parse:bool;enable_stamp_recognition:bool`
- P29: `file_url:str;file_name:str;app_id*:str;enable_invoice_verify:bool/null=false;file_base64:str;oneOf(app_id+file_url \| app_id+file_base64)`
- P30: `fpNumber*:str;fpDate*:str;fpAmount:str;type_key:branch-selector;fpCode:str;fpNoTaxAmount:str;fpCRC:str;oneOf(fpAmount+fpDate+fpNumber \| type_key="vat_special_invoice"/type_key="vat_electronic_special_invoice"/type_key="motor_vehicle_sale_invoice":fpCode+fpDate+fpNoTaxAmount+fpNumber \| type_key="vat_common_invoice"/type_key="vat_electronic_invoice"/type_key="vat_roll_invoice":fpCRC+fpCode+fpDate+fpNumber \| type_key="vat_electronic_special_invoice_new"/type_key="vat_electronic_invoice_new"/type_key="electronic_air_transport"/type_key="electronic_train_ticket":fpAmount+fpDate+fpNumber \| type_key="used_car_purchase_invoice":fpAmount+fpCode+fpDate+fpNumber)`
- P31: `file_url:str;file_name:str;app_id*:CardAppId;with_rec_result:bool=false;file_base64:str;oneOf(app_id+file_url \| app_id+file_base64)`
- P32: `file_url:str;file_name:str;app_id*:str;with_rec_result:bool=false;file_base64:str;oneOf(app_id+file_url \| app_id+file_base64)`
- P33: `app_id*:str;file_url:str/null;file_name:str;enable_multi_ticket:bool=true;enable_field_value_translation:bool/null;enable_highlight:bool/null;enable_confidence:bool/null;file_base64:str/null;anyOf(file_url \| file_base64)`
- P34: `app_id:str/null;app_key:str/null;app_secret:str/null;file_url:str/null;file_name:str;enable_multi_ticket:bool=true;enable_field_value_translation:bool/null;enable_highlight:bool/null;enable_confidence:bool/null;file_base64:str/null;anyOf(app_id \| app_key+app_secret);anyOf(file_url \| file_base64)`

### Nested inputs

Concrete synthetic minimum examples; replace IDs, URLs, field names and values with actual inputs. Named models in P profiles refer to these definitions, not another page.
```json
{
  "CalibrationIdentifier":"order_031",
  "CalibrationAnnotation":{"fields":{"order_no":["PO-031"],"note":[]},"tables":{"items":[{"sku":["A-17"],"quantity":["12"]}]}},
  "DocumentRecognizeModelParams":{"pages":[1],"recognize_config":{"recognize_mode":"standard","enable_highlight":1}},
  "HighSpeedExtractionFieldConfig":{"field_key":"items","field_name":"Items","field_type":"table","sub_fields":[{"field_key":"item_name","field_name":"Item","field_type":"string"}]},
  "ExtractionFieldConfig":{"field_name":"Invoice number","field_type":"string"},
  "ClassificationCategory":{"category_key":"contract","type_name":"Contract","description":"Signed contract"},
  "RoutedExtractionModelParams":{"pages":[1],"enable_page_segmentation":true,"enable_highlight":false,"enable_field_value_translation":false,"enable_confidence":false},
  "WorkflowInputFile":{"url":"https://example.com/report.pdf"},
  "CollaborationRuleItem":{"rule_dimension":"Invoice number","rule_setting":"equals INV-001"},
  "CollaborationResultField":{"field_name":"Invoice number","field_type":"string","field_values":["INV-001"]},
  "CollaborationResultField.table":{"field_name":"Items","field_type":"table","table_values":[[{"field_key":"item_name","field_name":"Item","field_values":[{"field_value":"Paper","references":[]}]}]]}
}
```
Set the following fields inside `model_params.recognize_config`. Choose `recognize_mode` from standard/advance/agentic/fast_vlm/agentic_v2/thai_ocr. If omitted, ADP uses the application setting or the environment default when none is saved. Use 0/1 for `enable_highlight` and booleans for `remove_header_footer`, `enable_pdf_parse`, and `enable_stamp_recognition`.
Source highlighting supports standard/agentic/fast_vlm/agentic_v2. Header and footer removal supports standard/agentic/agentic_v2. `pdf_pic_second_parsing` is retained for compatibility. When selecting PDF pages, disable `enable_pdf_parse` and verify `page_num`.
High-speed fields require field_key/field_name/field_type; types string/number/date/table. Table sub_fields: 1–30 columns, requiring field_key/field_name; field_type defaults to string, accepts string/number/date. Provide at least one entry in `extract_fields`, with up to 100 regular fields and 10 tables. Keys `[A-Za-z0-9][A-Za-z0-9_]{0,63}` are case-insensitively unique across fields/tables/columns. Standard ai_function=1406 (not 0); ExtractionFieldConfig uses string/date/table, field_key optional. Advanced format/long_doc_config: omit, never guess.
ClassificationCategory requires category_key/type_name: key starts with a letter and contains letters/digits/underscores (1–64); names are trimmed, 1–100 characters, case-insensitively unique and not UNCLASSIFIED. `ClassificationModelParams` contains only optional pages (1-based); `RoutedExtractionModelParams.enable_page_segmentation` accepts only a boolean and defaults to false. The other three extraction options inherit app settings if omitted or null.
Standard creation explicitly uses ai_function=1406 (omitted defaults to 1406); app_name/extract_fields/parse_mode are required. parse_mode uses the six recognize_mode choices above, for example standard. ExtractionFieldConfig requires field_name/field_type; its table sub_fields require field_name (type string/date, default string). High-speed/classification creation explicitly uses 1425/1426; defaults in P are branch-specific, never a shared API default.
Each `WorkflowInputFile` requires only `url`. The fields `name`, `mime_type`, `size`, and `metadata` are optional.
Rule items require rule_dimension/rule_setting: rule_setting is a natural-language review trigger, not a published expression language. Corrections require field_name/field_type (string/date/table, matching the original) plus ordinary field_values or full table_values; use existing names/keys. References are optional locator arrays, possibly empty.
WebhookEventType: doc_parse_completed/doc_extract_completed/collaboration_start/collaboration_success/collaboration_failed/collaboration_completed/collaboration_timeout. HTTPS only. Update requires webhook_id plus at least one of webhook_url/event_types/app_id; omitted app_id retains scope, null/[] clears it. Conversion URL: HTTPS ≤2048 chars; file limits apply to decoded Base64 bytes; scale>0, default 1; first/last pages≥1, last≥first. Export task_data/task_package requires one run_id and no node/variable filters; task_data format excel/json, task_package explicit word/markdown/html.
Conversion creation returns task_id only. Conversion queries have no numeric task status: null data is not success, and a result object uses img_detail_list or spreadsheet file_type/view_type/spreadsheet_manifest_url. Check HTTP/business errors and impose a client polling deadline; if no usable result arrives, report unresolved, never invent a failed status or resubmit the processing POST.

### Response shapes

Synthetic partial examples, not production captures or lifecycle-state guarantees. E+S means replace E.data with S; bare+S is the entire unwrapped response. +recorded_credits? and +usage? denote an optional top-level nonnegative number and usage object, not fields in E.data. Optional fields need not appear together; an array has at most one representative element here. Successful code is commonly success or 200; nullable/error branches can differ. These shapes intentionally show core results, not every optional field.

```json
{"E":{"code":"success","message":"","tips":null,"data":{}}}
```
Shared item shapes: doc_recognize_result → Page; ordinary extraction_result/output_result → Field; grouped results keep object_values and its extraction_result uses Field. Table cells use the table correction example above. Empty collections below indicate item shape reuse, not a guarantee of empty output.
```json
{"Page":{"page_num":1,"recognition_status":"success","document_content":"INV-001","document_details":[{"text":"INV-001","position":[]}]},"Field":{"field_key":"invoice_number","field_name":"Invoice number","field_values":[{"field_value":"INV-001","references":[]}],"table_values":[]}}
```
```json
{
  "S1":{"template_key":"X","template_version":"X","application_id":"id1","application_name":"X","release_version_id":"id1","application_status":"published","can_run":true},
  "S2":{"response_type":"extract","task_id":"id1","message":"","status":4,"doc_recognize_result":[],"extraction_result":[],"collaboration_result":[],"output_result":[],"metadata":{"collaboration_task_id":"review-id"},"ticket_count":1,"tickets":[{"ticket_id":"id1","ticket_index":1,"doc_type":"invoice","pages":[1],"extraction_result":[]}],"page_labels":[{"page":1,"ticket_index":1}]},
  "S3":{"task_id":"id1","response_type":"extract","metadata":{"collaboration_task_id":"review-id"}},
  "S4":{"import_id":"imp_order_031","request_id":"req_order_031","client_document_id":"order_031","data_id":"doc_order_031","app_id":"app_orders_01","import_status":"IMPORTED","reference_version_id":"ver_01","published_version_id":"ver_01","truth_status":"CONFIRMED","prediction_status":"READY","compatibility":"COMPATIBLE","issues":[],"errors":[]},
  "S5":{"task_id":"b2140f5fc6434e428caf35df0abf7862","status":"cancelled","cancelled":true,"already_cancelled":false},
  "S6":{"response_type":"recognize","task_id":"id1","message":"","status":4,"doc_recognize_result":[],"metadata":{}},
  "S7":{"task_id":"id1","response_type":"recognize","metadata":{}},
  "S8":{"extraction_result":[]},
  "S9":{"task_id":"id1","img_detail_list":[{"page_num":1,"img_base64":"X","img_url":"https://example.com/r"}],"total_num":1,"metadata":{},"document_details":[]},
  "S10":{"task_id":"id1"},
  "S11":{"events":[{"event_type":"doc_parse_completed","name":"X","description":"X"}]},
  "S12":{"webhook_id":"id1"},
  "S13":{"webhook_list":[{"webhook_id":"id1","webhook_url":"https://example.com/r","event_types":["doc_parse_completed"],"app_id":["id1"],"is_active":0}]},
  "S14":{},
  "S15":{"logs":[{"id":"id1","webhook_id":"id1","webhook_url":"https://example.com/r","event_type":"doc_parse_completed","app_id":"id1","app_name":"X","status":"success","retry_count":0}],"total":1,"page":1,"page_size":1},
  "S16":{"range":null,"list":[{"template_key":"X","template_type":"extract","title":"X","description":"X","ai_function":1425}]},
  "S17":{"template_key":"X","description":"X","ai_function":1425},
  "S18":{"app_id":"id1","app_name":"X","config_version":"v1","description":"X","app_code":"X"},
  "S19":{"success":true,"message":""},
  "S20":{"config_version":"v1","description":"X","app_code":"X","app_id":"id1","app_name":"X"},
  "S21":{"app_id":"id1","app_name":"X","config_version":"v1","extract_fields":[],"enable_long_doc":true,"description":"X","app_code":"X"},
  "S22":{"extract_fields":[]},
  "S23":{"classify_types":[]},
  "S24":{"user_id":"id1","payment_type":"paid","concurrency":0,"total_credits":0,"used_credits":0,"expired_credits":0,"remaining_credits":0},
  "S25":{"range":{"offset":0,"size":1,"total":1},"list":[{"template_key":"X","name":"X","description":"X","template_version":"X","application_id":"id1","is_added":true,"can_run":true}]},
  "S26":{"range":{"offset":0,"size":1,"total":1},"list":[{"id":"id1","name":"X","description":"X","status":"X","tags":["X"]}]},
  "S27":{"id":"id1","name":"X","description":"X","status":"X","tags":["X"]},
  "S28":{"run_id":"id1","status":"succeeded","output":{},"error":""},
  "S29":{"file_id":"id1","download_url":"https://example.com/r","filename":"X","file_size":0,"format":"excel","report_mode":"merged"},
  "S30":{"id":"id1","file_name":"X","file_size":0,"content_type":"X","download_url":"https://example.com/r"},
  "S31":{"id":"id1","file_name":"X","file_size":0,"content_type":"X","status":"X"},
  "S32":{"rule_name":"X","app_id":"id1","rule_status":true,"rule":[{"rule_dimension":"X","rule_setting":"X"}],"rule_logic":0},
  "S33":{"id":"id1","task_number":"X","app_id":"id1","app_name":"X","message":"","task_state":2,"extraction_result":[],"collaboration_result":[],"output_result":[]},
  "S34":{"file_status":0},
  "S35":{"response_type":"routed_extract","task_id":"id1","status":"success","extraction_result":[{"app_id":"id1","app_name":"X","app_code":"X","config_version":"v1","object_values":[{"doc_type":"X","pages":[1],"status":"success","extraction_result":[]}]}],"unclassified_pages":[1]},
  "S36":{"response_type":"classify","task_id":"id1","status":"success","app_id":"id1","config_version":"v1","segments":[{"category_key":"invoice_no","category_name":"X","pages":[1]}],"unclassified_pages":[1],"message":""},
  "S37":{"app_id":"id1","list":[{"config_version":"v1","published":true,"description":"X"}]},
  "S38":{"app_id":"id1","config_version":"v1","published":true},
  "S39":{"range":{"offset":0,"size":20,"total":1},"list":[{"app_id":"ootb_m9n2p5q8r1t4v7w0x3y6z9a2b5","app_name":"Purchase Order","source":"preset","engine_type":"extract","ai_function":1409,"template_key":"purchase-order","description":"Intelligently extract fields from multilingual purchase orders"}]},
  "S40":{"app_id":"id1","app_name":"X","source":"custom","ai_function":1407,"config_version":"v1","allowed_parse_modes":["standard"],"stamp_recognition_available":true},
  "S41":{"response_type":"extract","task_id":"id1","message":"","status":4,"doc_recognize_result":[],"extraction_result":[{"field_key":"invoice_no","field_name":"X","object_values":[{"pages":[1],"extraction_result":[]}]}],"metadata":{}},
  "S42":{"response_type":"extract","task_id":"id1","metadata":{}},
  "S43":{"result":{},"metadata":{"trace_id":"id1","attempt_verify_page_count":0,"actual_consume_page_count":0,"billable_pages":[1]}},
  "S44":{"response_type":"extract","task_id":"id1","status":4,"message":"","metadata":{},"doc_recognize_result":[],"extraction_result":[]},
  "S45":{"response_type":"extract","task_id":"id1","status":4,"message":"","metadata":{},"doc_recognize_result":[],"extraction_result":[],"ticket_count":1,"tickets":[{"ticket_id":"id1","ticket_index":1,"doc_type":"invoice","pages":[1],"extraction_result":[]}],"page_labels":[{}]}
}
```
