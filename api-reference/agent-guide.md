---
title: "ADP Agent 接入指南"
description: "单文件接入决策、典型调用链、核心参数与响应结构。"
---

> 从公开契约生成，不读取私有应用。

本页含接入、五类流程、全部接口核心参数/响应及关键嵌套输入；完整 Schema 见 OpenAPI。

## 先选接入方式

| 需求 | 入口 | 第一步 |
| --- | --- | --- |
| 本地文件/批处理 | CLI | 安装并执行下方 `adp --help` |
| Agent 工具调用 | MCP | 保存下方宿主配置并连接 |
| 应用集成 | REST | 配对 Key/host，选下方一个样例 |

CLI（需要 Node.js 20+、Python 3.10+，选用时才安装）：
```bash
npm install -g @laiye-adp/cli@2.0.0
adp --help
adp config set
adp config set --region cn --lang zh
```
按提示在终端输入 API Key；已有安全环境变量也可复用。示例固定账号区域，使用前按账号实际区域调整。连接设置统一由 `config set` 保存，业务命令不接受 `--lang` 等连接参数。按需用 `adp config check` 检查连接。完整说明见 [CLI](/products/adp-cli)。

在支持 Streamable HTTP 的客户端中配置托管 MCP。
```json
{"mcpServers":{"adp":{"url":"https://adp.laiye.com/mcp/v2","transport":"streamable-http","headers":{"X-API-KEY":"<your-china-key>"}}}}
```
本地接入需要 Node.js 20 或以上版本。
```json
{"mcpServers":{"adp":{"command":"npx","args":["-y","@laiye-adp/mcp@2.0.0"],"env":{"ADP_API_KEY":"<your-china-key>","ADP_ACCEPT_LANGUAGE":"zh"}}}}
```
将 API Key 保存到客户端的凭据配置。OAuth 2.0 和文件上传的接入步骤见 [ADP MCP](/products/adp-mcp)。

### 三端能力矩阵

| 能力 | REST | CLI | 托管 MCP | Node.js MCP |
| --- | --- | --- | --- | --- |
| 解析/抽取 | 支持 | `parse`/`extract` | `parse_document`、`extract_document` | 同左 |
| 文档分类 | 支持 | `classify` | `classify_document` | 同左 |
| 智能匹配抽取 | 支持 | 无专用命令 | `extract_document_auto_match` | 同左 |
| 运行已发布的工作流 | 支持 | 无 | `run_workflow` | 同左 |
| 人机协同 | 支持 | 无专用命令 | 无专用工具，用 REST | 同左 |
| Webhook 管理 | 支持 | `webhook` | 无专用工具，用 REST | 同左 |
| 本地文件 | 客户端读 Base64/上传 | 进程文件系统 | 不可读本地，由宿主上传 | 进程文件系统 |
| 文件上传 | multipart | 处理本地输入时自动上传 | `prepare_file_upload` 批量获取授权，按 client_ref 对应文件，由宿主分别上传 | `upload_file` 批量上传，按 file_path/file_name 对应逐项结果 |
| 创建自定义应用 | 支持 | `apps create` | `create_app` | 同左 |

多份本地文件尽量放入一次 `upload_file` 的 `files` 数组，工具会并行发起上传并逐项返回结果。Node.js 返回的每项保留 index、原样输入的 file_path 和原本地文件名 file_name，便于区分同名不同路径的文件。无法确定文件名时 file_name 可为空，仍可用 file_path 和 index 定位。按 status 读取成功项的 data.download_url，继续后续处理；只对失败项按 error 处理，acceptance_unknown=true 时先核实是否已受理，不盲目重试整批。托管连接仍用 client_ref 对应文件与授权，通过 `prepare_file_upload` 一次准备 1～20 份独立授权，超过 20 份时由宿主分批准备；宿主可并行发起每份文件的 HTTP 上传，但必须分别使用对应授权的 headers 和 form_fields。自动并行调度取决于宿主支持。上传不占用解析、抽取的处理并发额度，也没有单独的上传并发业务额度，仍受文件大小、存储容量、文件数量、连接与服务资源约束。

MCP 的文档解析、抽取和分类仅通过 `file_url` 提供文件。本地文件先上传，再将成功项的 `data.download_url` 作为 `file_url`；已有可下载的 HTTP(S) 文件地址时可直接使用。

在 MCP 中，用 `create_app` 保存要复用的规则。抽取应用传 `app_name` 和 `extract_fields`，`engine_type` 默认为 `extract`，将返回的 `app_id` 传给 `extract_document`。需要识别材料文种和页码时，先复用当前账号已有的合适分类应用。如果需要创建分类应用，传 `app_name`、`engine_type=classify` 和 `classify_types`，为每个类别填写 `category_key` 和 `type_name`。

将分类应用的 `app_id` 和一份文件的 `file_url` 传给 `classify_document`。结果列出每份材料的文种和原始页码，以及未分类页。多个文件逐份调用，按输入文件汇总。`wait=false` 提交后台任务后，用返回的 `task_ref` 调用 `get_task`。

需要为混合材料匹配应用并抽取字段时，先用 `tools/list` 确认当前连接支持 `extract_document_auto_match`。用 `list_apps` 传 `engine_type=extract`、`source=custom`，从返回结果中选取 `supports_auto_match_extraction=true` 的应用。已知 ID 时也可用 `get_app` 核对。把 1～10 个不同的实际应用 ID 放入 `app_ids`，与 `file_url` 一起传给工具。同页多张票据时在顶层传 `enable_page_segmentation=true`。传 `wait=false` 后用原 `task_ref`（`kind=routed_extract`）调用 `get_task`。逐项读取 `data.extraction_result[].object_values[]`，保留同页不同实例，检查 `partial_success` 和 `data.unclassified_pages`。用 `usage.settlement_status` 判断是否已结算，按 `usage.settled_credits` [核对实扣积分](/mcp/tools#核对智能匹配抽取积分)。见[调用示例](/mcp/examples#混合材料智能匹配抽取)。

MCP 使用 `get_task` 查询、`cancel_task` 取消文档任务，每次选择 `task_ref` 或 `task_id` 加 `task_type` 一组标识。仅支持取消尚未被领取的排队解析、单应用抽取或分类任务。CLI 在对应业务组使用 `query`、`cancel`，例如 `adp extract query --file tasks.json --watch --json`。一次性字段抽取同步返回，不能查询或取消。

用 `tools/list` 确认当前 MCP 连接提供 `run_workflow`。调用 `list_apps` 时传 `engine_type=workflow`，将已发布工作流的 `data.list[].app_id` 作为 `app_id` 传给 `run_workflow`。按应用要求提供 `inputs` 和 `files[].url`。仅支持运行已有工作流，不能用模板 ID 或历史 `run_id` 发起运行。异步提交时传 `wait=false`，将返回的 `task_ref` 传给 `get_task`。工作流不支持 `cancel_task`。提交结果不明时先查运行记录，避免重复执行。见[运行已有工作流](/mcp/examples#运行已有工作流)。

## 区域、凭据与调用前检查

| 区域 | 获取 Key | REST Base URL / 托管 MCP |
| --- | --- | --- |
| 中国区 | [获取 API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp/v2` |
| 全球区 | [获取 API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp/v2` |

请求前拒绝空/纯空白 `ADP_API_KEY`，引导上表获取并保存到宿主凭据/env。勿打印/提交/追踪Key。REST用 `X-API-KEY` 非Bearer；公共云显式 `tenant_name=laiye`，专属用分配值。
REST 和托管 MCP 按连接地址选择区域。手动排障时，请在 Key 的签发区域检查，单凭 404 无法确定原因。

Node.js MCP 可识别公有云 API Key 的所属区域，也可使用指定的区域、API 地址或 CLI 凭据。`ADP_ACCEPT_LANGUAGE` 独立设置响应语言。
不每次预查积分或验证 Key。诊断可选只读 `GET /open/agentic_doc_processor/laiye/v1/webhook/events`；实际返回积分不足才停止重提并引导同区域平台补充。
首次接入或排障可查看[连通性与鉴权自检](/api-reference/troubleshooting)。

## 一次可选的文档连通性样本

固定样本：`https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf`，一页纯文字 PDF，非票据评测。处理可能扣积分，只在用户同意后选一种语言运行一次，不自动试跑。官方解析 app_id 已填写，无需创建自定义应用。
Bash 需 `curl`/`jq`，Python 仅标准库，JS 需 Node.js 20+。先安全设置 Key；本页默认中国区，切区同时替换 Key/`ADP_BASE_URL`。
```bash
case "${ADP_API_KEY:-}" in *[![:space:]]*) ;; *) echo 'Missing ADP_API_KEY' >&2; exit 1 ;; esac
command -v jq >/dev/null || { echo 'Install jq' >&2; exit 1; }
ADP_BASE_URL="${ADP_BASE_URL:-https://adp.laiye.com}"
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

Python 仅标准库：
```python
import json, os, urllib.request, urllib.error
key = os.environ.get("ADP_API_KEY", "")
if not key.strip():
    raise SystemExit("Missing ADP_API_KEY")
base = os.environ.get("ADP_BASE_URL", "https://adp.laiye.com")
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

JavaScript：Node.js 20+：
```javascript
const key = process.env.ADP_API_KEY;
if (!key?.trim()) throw new Error("Missing ADP_API_KEY");
const base = process.env.ADP_BASE_URL ?? "https://adp.laiye.com";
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

## 按任务选择最短调用链

优先已公开高速版，不编造高速 ID。默认不列自定义应用/工作流；仅用户要求时列举，已知自有 `app_id` 直接用。

### 1. 票据、卡证、采购订单、送货单与收货单

公开预置 `app_id`，无需查私有列表：
| 能力 | `app_id` | 选择规则 |
| --- | --- | --- |
| 国内通用票据 | `ootb_v9x2y5z8a1b4c7d0e3f6h9j1k4m7` | 内置 |
| 采购订单 | `ootb_m9n2p5q8r1t4v7w0x3y6z9a2b5` | 内置 |
| [送货单](/guide/extraction/delivery-notes) | `ootb_q6v8k2m4t7p9r3w5x1n0z8c2h6j4` | 内置 |
| 文档解析 | `ootb_k7m2x9p4v1n8w3q6r5t0y2b4` | 内置 |
| [收货单](/guide/extraction/receiving-notes) | `ootb_s4y7b1f9n2d5k8w3m6p0t7r2v9x5` | 内置 |
| [海外发票（国际通用）](/guide/extraction/overseas-invoices) | `ootb_r3s6t9u2v5w8x1y4z7a0b3c6d9e2` | 内置 |
| [海外发票（东南亚）](/guide/extraction/overseas-invoices) | `ootb_u2v5w8x1y4z7a0b3c6d9e2f5g8` | 内置 |
| 银行卡 | `ootb_c2h5k8n1p4q7r0t3v6w9x2y5z8` | 内置 |
| 港澳通行证 | `ootb_n2m5n8p1q4r7t0v3w6x9y2z5a8b1c` | 内置 |
| 组织机构代码证 | `ootb_k8m2n5p1q4r7t0v3w6x9y2z5a8b4` | 内置 |
| 身份证 | `ootb_b7k2m5n8p1q4r7t0v3w6x9y2z5` | 内置 |
| 户口本 | `ootb_l5k8n1p4q7r0t3v6w9x2y5z8a1b7` | 内置 |
| 护照-中国 | `ootb_h5m8n1p4q7r0t3v6w9x2y5z8a1b4` | 内置 |
| 行驶证 | `ootb_j2k5n8p1q4r7t0v3w6x9y2z5a8b1` | 内置 |
| 开户许可证 | `ootb_e5k8n1p4q7r0t3v6w9x2y5z8a1b` | 内置 |
| 驾驶证 | `ootb_f2m5n8p1q4r7t0v3w6x9y2z5a8b` | 内置 |
| 营业执照 | `ootb_g8k2n5p1q4r7t0v3w6x9y2z5a8b` | 内置 |
| 车辆合格证 | `ootb_d9m2p5q8r1t4v7w0x3y6z9a2b5c` | 内置 |

`app_id` + HTTP(S) `file_url` 或 `file_base64` → `createDocumentExtractTask` → `data.task_id` → `queryDocumentExtractTask` → `status=4` 读 `extraction_result`。无需先上传；本地路径/上传授权/file_id 都不是文件 URL。卡证按表选 ID，`card_type` 仅支持该提示的应用可用，勿猜值。

### 2. 通过 OpenAPI 运行官方工作流

财务应付 `finance_payable`、费用报销 `expense_reimbursement`、金融财报 `financial_report_extraction`；直接 `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`：
`{"template_key":"financial_report_extraction"}` → `data.application_id` + `data.release_version_id`.
创建发布或复用应用，返回账号应用 ID 记为 A；模板固定 ID 不能用于应用范围上传。
`POST /open/agentic_engine/laiye/files/upload` (`multipart/form-data`): `chunk=@report.pdf`, `application_id=A`, `sharing_scope=application`.
上传时由客户端设置 boundary。同步和异步运行时，`files[].url` 可填上传返回的 `data.download_url` 或可访问的公网文件地址。需要准确的文件名或 MIME 类型时，可将 `data.file_name` 填入 `name`，将 `data.content_type` 填入 `mime_type`。
`POST /open/agentic_engine/laiye/v1/app/run/create/task`: `{"application_id":"A","files":[{"url":"<download_url>"}]}`.
`inputs` 按已发布配置，无额外参数可省略；版本 ID 可省略。`data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`；仅 `succeeded` 读 `output`，失败读 `error`，`paused` 非成功。
工作流同步结果和终态查询中的 `usage.credits_consumed` 是已记录积分。仅当 `usage.settlement_status=settled` 时，用 `usage.settled_credits` 核对实扣。待结算时用原 `run_id` 查询，MCP v2 用原 `task_ref` 调用 `get_task`。缺失金额不能按 0 计算。

### 3. 自定义抽取与临时开关

只处理本次指定的字段时，调用[文档抽取](/api-reference/adp-api/document-extraction/extract-document-direct-fast)。直接提交一个 `file` 和 1–20 个 `fields`，使用 `data.extraction_result` 读取同步结果。
能从用户要求确定类型时，填写 `fields[].field_type`。已知表格列时，列在 `sub_fields` 中，每列只填 `name` 时默认按 `string` 处理。不确定的类型和列交给服务推断。仅在有具体取值要求时填写 `prompt`。
仅新建时用例 `{"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]}`；表格 `field_type=table` 需 `sub_fields`。返回 `config_version` 不等于发布，可按需发布。
单应用 `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement` 放顶层：省略/null 继承，false 关闭，仅本次生效。跨页增强需同时关闭 highlight/confidence。高速版即使传 `with_rec_result=true` 也不返回解析结果。

采购订单和卡证的同步抽取或异步任务创建请求支持顶层 `enable_field_value_translation`。传 `true` 开启翻译。字段和表格单元格的 `field_values` 保留原文 `field_value`，译文见 `field_value_translation`。译文缺失或为空时使用原文。

海外发票及收据（1423、1424）的单应用同步抽取和异步创建任务支持顶层 `enable_field_post_processing`。`true` 开启字段后处理，`false` 关闭，省略或传 `null` 沿用应用配置，仅本次生效。
### 4. 人机协同

高速版（`ai_function=1425`）和经典版（`1406`）自定义抽取均支持人机协同。在已发布的应用上启用规则。`model_params.disable_collaboration` 为 `0` 时按规则处理（异步默认），为 `1` 时跳过协同（同步默认）。建议使用异步抽取跟踪审核进度。
规则 `rule_dimension` 用实际字段名，`rule_setting` 为转人工条件；`rule_logic`:1 OR/2 AND。启停用新文档核验。
保存抽取 `data.task_id` 和 `data.metadata.collaboration_task_id`。后者查询 `/collaboration/task/{task_id}`，并作为修正 `file_task_id`，非抽取ID/task_number/data_id。`task_state`:1等待/2待审核/3自动通过/4人工完成/5失败/6取消，仅2可提交。
修正例 `{"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]}`。表格 `table_values`:行→单元格，值用 `[{"field_value":"corrected","references":[]}]`。整表替换需保留全部行/field_key/references；提交即完成，错误也先回查。用原抽取ID读最终 `output_result`。

### 5. 独立分类与智能匹配抽取

分类创建 `{"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]}`。`/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`；读 `segments[].category_key/category_name/pages`、`unclassified_pages`。在支持页内拆分的环境中，创建或更新应用时可在顶层设置 `enable_page_segmentation`。默认关闭，更新时省略则保留原值。同步分类和异步提交可在顶层传布尔值 `enable_page_segmentation` 仅覆盖本次请求，省略时沿用应用配置。若 `granularity=mixed`，逐项读取 `segments[].page_regions` 的 `page` 和 `bbox_2d`，无区域的按整页处理。同页同类的不同实例分别保留。支持分类版本发布的环境中，优先运行已发布版，核对 `data.config_version`。
智能匹配抽取 `/app/doc/extract/routed` 或 `/app/doc/extract/routed/create/task` 接受 1～10 个 1425/1423/1424 应用 ID（`app_ids`）。名称去除首尾空格后忽略大小写判重，按名称和描述匹配。异步查询 `/app/doc/extract/routed/query/task/{task_id}`。同页多份材料可传 `model_params.enable_page_segmentation=true`。按应用遍历 `extraction_result[].object_values[]`，`granularity=mixed` 时逐项检查 `page_regions`，保留页码相同的不同实例。`partial_success` 时逐份检查 `status`。
智能匹配抽取同步结果及异步终态查询可在顶层 `usage` 返回原始处理页数 `num_pages`、已记录积分 `credits_consumed` 和分项 `billing_breakdown`（`split_classification`、`extraction`）。仅当 `settlement_status=settled` 时，用 `settled_credits` 核对实扣合计。`pending` 时可稍后查原异步任务，`unknown` 或金额缺失不能按 0 计算。未匹配也可能有分类费用。不要为查积分重新提交文件。
两者仅支持 PDF、PNG、JPEG，原文件不超过 100 MiB、260 页。文件来源严格二选一，页码从 1 起。分类状态pending/running/success/failed/cancelled；路由状态pending/running/success/partial_success/failed。分类同步task_id不能异步查询。

## 通用结果、重试与 SDK 规则

依次验HTTP、业务code、任务状态，缺code非成功；抽取/解析0未知/1就绪/2运行/4成功/5失败/6取消，勿套字符串状态。`/user/payment` 无code/data。转换即使HTTP200/code=success也可能data=null。
支持该字段的服务版本在data返回固定 `response_type`：抽取/四类预制=extract、解析=recognize、独立分类=classify、路由=routed_extract；转换暂无统一标签。旧响应可缺省，仍按调用接口识别；勿补造标签或以标签代替状态。创建回执的标签不表示完成，保留ID续查。POST超时可能已受理，不自动重发；429/并发/超时不同且不保证排队。错误按实际detail[]/detail/code/message/tips处理。`spreadsheet_billing`及`billing`仅为处理单位，缺失/null/{}不代表0积分；无统一usage，不用账号余额差算单次费用，也不每次预查积分。
支持版本的应用抽取（含预制）和文档解析，在普通同步 POST 或对应异步 GET 的成功结果中可返回顶层 `usage`。`usage.num_pages` 是可靠的处理范围页数，不是计费数量；`usage.credits_consumed` 是已记录积分合计，与可用的 `usage.billing_breakdown` 分项之和一致。合计可能不完整，也可不带分项，不是预估或最终扣费。支持此行为的同步抽取限时等待本次直接关联的积分记录保存，不等待最终扣费确认；超时或保存失败仍可成功但缺积分合计和分项。同步解析不额外等待记录。顶层 `recorded_credits` 仅用于异步 GET，与嵌套合计同时返回时两者一致。缺失不等于0，不重提或加轮询。
待上线的文档Open错误增强仅覆盖抽取/解析/分类/路由12条端点中的已审核分支（预制抽取复用原端点），可选顶层 `error={code,retryable:false,fix}`，不替换原业务code。细码FILE_SOURCE_REQUIRED修正文件来源、APPLICATION_NOT_AVAILABLE核对应用/账号/区域、TASK_NOT_AVAILABLE核对原任务/对应查询；按本地化fix处理，不原样重试或重建收费任务。旧部署/其他失败可缺error，缺失不证明成功；非空error停止成功路径。鉴权/422、转换/工作流、未知异常、任务终态及积分不足不保证返回该对象；无新增SDK自动重试。
`operationId`不保证是官方SDK方法；生成后看实际签名，如Python常将 `createDocumentExtractTask` 转为 `create_document_extract_task`。
每份上传文件最大 200 MiB，部分旧版服务可能限制为 64 MiB。上传前按目标能力核对[文件格式与处理限制](/guide/file-limits)。
批量调用、退避和轮询建议见[速率、并发与超时](/guide/rate-limits)。

## 核心接口速查

D=`/open/agentic_doc_processor/{tenant_name}/v1`，W=`/open/agentic_engine/laiye`。路径占位符均为必填 string；公有云 tenant_name=laiye。所有请求带 X-API-KEY；可选 accept-language 为 zh/en（CN默认zh、EN默认en）。P 是 JSON body，标注 multipart 除外，q 是查询参数。*为所有分支必填，联合分支另须满足；=为声明默认，多个值依分支选择，不推断默认。未列高级可选输入应省略，不得猜填。

|operationId|Method/path|Input|HTTP200|Group|
|---|---|---|---|---|
|createWorkflowApplicationFromTemplate|POST W/v1/app/applications/create-from-template|P1|E+S1|应用管理|
|extractDocument|POST D/app/doc/extract|P2|E+S2+usage?|文档抽取|
|createDocumentExtractTask|POST D/app/doc/extract/create/task|P2|E+S3|文档抽取|
|queryDocumentExtractTask|GET D/app/doc/extract/query/task/{task_id}|—|E+S2+recorded_credits?+usage?|文档抽取|
|submitCalibrationDocument|POST D/app/calibration/documents|P3|E+S4|文档抽取|
|getCalibrationImport|GET D/app/calibration/imports/{import_id}|—|E+S4|文档抽取|
|cancelDocumentExtractTask|POST D/app/doc/extract/cancel/task/{task_id}|—|E+S5|文档抽取|
|recognizeDocument|POST D/app/doc/recognize|P4|E+S6+usage?|文档解析|
|createDocumentRecognizeTask|POST D/app/doc/recognize/create/task|P4|E+S7|文档解析|
|queryDocumentRecognizeTask|GET D/app/doc/recognize/query/task/{task_id}|—|E+S6+recorded_credits?+usage?|文档解析|
|cancelDocumentRecognizeTask|POST D/app/doc/recognize/cancel/task/{task_id}|—|E+S5|文档解析|
|extractDocumentDirectFast|POST D/app/doc/extract/direct-fast|P5|E+S8|文档抽取|
|convertDocument|POST D/doc/convert|P6|E+S9|文档转换|
|createDocumentConvertTask|POST D/doc/convert/create/task|P7|E+S10|文档转换|
|queryDocumentConvertTask|GET D/doc/convert/query/task/{task_id}|—|E+S9|文档转换|
|listWebhookEvents|GET D/webhook/events|—|E+S11|Webhook|
|createWebhook|POST D/webhook/create|P8|E+S12|Webhook|
|listWebhooks|GET D/webhook/list|—;q:app_id:str|E+S13|Webhook|
|updateWebhook|POST D/webhook/update|P9|E+S12|Webhook|
|deleteWebhook|POST D/webhook/delete|P10|E+S14|Webhook|
|queryWebhookLogs|POST D/webhook/logs|P11|E+S15|Webhook|
|listExtractionTemplates|GET D/app-manage/templates|—;q:template_type:"all"/"extract"/"workflow"="all";with_output_schema:bool=false|E+S16|app-manage|
|getAppTemplate|GET D/app-manage/templates/{template_key}|—|E+S17|app-manage|
|createExtractionApp|POST D/app-manage/create|P12|E+S18|应用管理|
|deleteExtractionApp|POST D/app-manage/delete|P13|E+S19|应用管理|
|updateExtractionApp|POST D/app-manage/update|P14|E+S20|应用管理|
|getExtractionAppConfig|POST D/app-manage/config|P15|E+S21|应用管理|
|deleteExtractionAppVersion|POST D/app-manage/version/delete|P16|E+S19|应用管理|
|generateExtractionFieldConfig|POST D/app-manage/field-config/generate|P17|E+S22|应用管理|
|generateClassificationFieldConfig|POST D/app-manage/classify-config/generate|P18|E+S23|应用管理|
|getUserPayment|GET D/user/payment|—|bare+S24|账户|
|listBusinessWorkflowTemplates|GET W/v1/app/templates|—;q:search:str;offset:int=0;size:int=20|E+S25|应用管理|
|listWorkflowApplications|GET W/v1/app/applications|—;q:search:str;offset:int=0;size:int=20|E+S26|工作流|
|getWorkflowApplication|GET W/v1/app/applications/{application_id}|—|E+S27|工作流|
|runDocFlowApp|POST W/v1/app/run|P19|E+S28+usage?|工作流|
|createDocFlowRunTask|POST W/v1/app/run/create/task|P19|E+S28|工作流|
|queryDocFlowRunTask|GET W/v1/app/run/query/task/{run_id}|—|E+S28+usage?|工作流|
|rerunDocFlowRunTask|POST W/v1/app/run/{run_id}/rerun|—|E+S28|工作流|
|cancelDocFlowRunTask|POST W/v1/app/run/{run_id}/cancel|P20|E+S28|工作流|
|exportWorkflowRuns|POST W/v1/app/runs/export|P21|E+S29|工作流|
|uploadDocFlowFile|POST W/files/upload|P22|E+S30|工作流文件|
|getDocFlowFile|GET W/files/{file_id}|—|E+S31|工作流文件|
|createCollaborationRule|POST D/collaboration/rules/create|P23|E+S14|人机协同|
|getCollaborationRule|GET D/collaboration/rules/{app_id}|—|E+S32|人机协同|
|updateCollaborationRule|POST D/collaboration/rules/update|P23|E+S14|人机协同|
|deleteCollaborationRule|POST D/collaboration/rules/delete|P13|E+S14|人机协同|
|getCollaborationTask|GET D/collaboration/task/{task_id}|—|E+S33|人机协同|
|updateCollaborationResult|POST D/collaboration/result/update|P24|E+S34|人机协同|
|queryRoutedExtractionTask|GET D/app/doc/extract/routed/query/task/{task_id}|—|E+S35+usage?|文档抽取|
|createRoutedExtractionTask|POST D/app/doc/extract/routed/create/task|P25|E+S35|文档抽取|
|extractRoutedDocument|POST D/app/doc/extract/routed|P25|E+S35+usage?|文档抽取|
|queryClassificationTask|GET D/app/doc/classify/query/task/{task_id}|—|E+S36|文档抽取|
|cancelDocumentClassifyTask|POST D/app/doc/classify/cancel/task/{task_id}|—|E+S5|文档抽取|
|createClassificationTask|POST D/app/doc/classify/create/task|P26|E+S36|文档抽取|
|classifyDocument|POST D/app/doc/classify|P26|E+S36|文档抽取|
|listApplicationVersions|POST D/app-manage/version/list|P13|E+S37|应用管理|
|publishApplicationVersion|POST D/app-manage/version/publish|P27|E+S38|应用管理|
|listAppCatalog|GET D/app-catalog|—;q:engine_type:"extract"/"parse"/"classify"/"workflow"/"document";source:"all"/"preset"/"custom"="all";app_name:str;document_type:str;with_output_schema:bool=false;offset:int=0;limit:int=20|E+S39|应用管理|
|getParsingApplicationConfiguration|GET D/app-catalog/detail|—;q:app_id*:str|E+S40|应用管理|
|updateParsingApplication|POST D/app-catalog/parse/update|P28|E+S40|应用管理|

### 内置操作变体

复用目标操作路径与输入 P，app_id 选择上方内置目录，不查私有应用列表；响应 shape 仍按内置契约区分。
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

### 请求参数 P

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
- P19: `application_id*:str;release_version_id:str;session_id:str;files:[DocFlowInputFile];inputs:obj`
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

### 必要嵌套参数

以下为合成的最小构造例；替换实际 ID、URL、字段名和值。P 中的模型名在这里定义，不依赖其他页面。
```json
{
  "CalibrationIdentifier":"order_031",
  "CalibrationAnnotation":{"fields":{"order_no":["PO-031"],"note":[]},"tables":{"items":[{"sku":["A-17"],"quantity":["12"]}]}},
  "DocumentRecognizeModelParams":{"pages":[1],"recognize_config":{"recognize_mode":"standard","enable_highlight":1}},
  "HighSpeedExtractionFieldConfig":{"field_key":"items","field_name":"Items","field_type":"table","sub_fields":[{"field_key":"item_name","field_name":"Item","field_type":"string"}]},
  "ExtractionFieldConfig":{"field_name":"Invoice number","field_type":"string"},
  "ClassificationCategory":{"category_key":"contract","type_name":"Contract","description":"Signed contract"},
  "RoutedExtractionModelParams":{"pages":[1],"enable_page_segmentation":true,"enable_highlight":false,"enable_field_value_translation":false,"enable_confidence":false},
  "DocFlowInputFile":{"url":"https://example.com/report.pdf"},
  "CollaborationRuleItem":{"rule_dimension":"Invoice number","rule_setting":"equals INV-001"},
  "CollaborationResultField":{"field_name":"Invoice number","field_type":"string","field_values":["INV-001"]},
  "CollaborationResultField.table":{"field_name":"Items","field_type":"table","table_values":[[{"field_key":"item_name","field_name":"Item","field_values":[{"field_value":"Paper","references":[]}]}]]}
}
```
`DocumentRecognizeConfig` 即上例 recognize_config 对象。recognize_mode 可选 standard/advance/agentic/fast_vlm/agentic_v2/thai_ocr。省略时先用应用配置，未配置则采用所在环境的默认模式。enable_highlight 为 0/1。remove_header_footer、enable_pdf_parse、enable_stamp_recognition 为布尔值，均放在 model_params.recognize_config 内。
位置回标仅 standard/agentic/fast_vlm/agentic_v2；去页眉页脚仅 standard/agentic/agentic_v2。pdf_pic_second_parsing 仅供旧请求兼容。指定 PDF 页码时建议关闭 enable_pdf_parse，按 page_num 核对结果。
高速字段必填 field_key/field_name/field_type，类型string/number/date/table；table的sub_fields为1～30列，列必填field_key/field_name，field_type默认string，可选string/number/date。extract_fields 至少 1 项，普通字段最多 100 个，表格最多 10 张。key匹配`[A-Za-z0-9][A-Za-z0-9_]{0,63}`，全应用字段/表格/列不区分大小写唯一。标准版ai_function=1406（非0）；ExtractionFieldConfig用string/date/table，field_key可选。高级format/long_doc_config省略，不猜填。
ClassificationCategory 必填 category_key/type_name：key 字母开头、字母数字下划线共 1～64 字符；名称去空白后 1～100 字符，应用内不区分大小写唯一且不能为 UNCLASSIFIED。ClassificationModelParams 仅可选 pages（从1开始）；RoutedExtractionModelParams.enable_page_segmentation 仅接受布尔值，默认 false。其余三个抽取开关省略或传 null 时沿用应用设置。
标准创建显式ai_function=1406（省略默认1406），必填app_name/extract_fields/parse_mode；parse_mode使用上方recognize_mode的六个值，例如standard。ExtractionFieldConfig必填field_name/field_type；表格sub_fields必填field_name，列类型string/date、默认string。高速/分类创建显式1425/1426，P里的默认值分支内生效，不是接口统一默认。
每个 `DocFlowInputFile` 只需提供 `url`。`name`、`mime_type`、`size` 和 `metadata` 均为可选字段。
规则项必填rule_dimension/rule_setting，rule_setting是触发复核的自然语言条件，不是已发布表达式语言。修正项必填field_name/field_type（string/date/table，与原字段一致），加普通field_values或完整table_values；用已有字段名/key。references为可选定位数组，可为空。
WebhookEventType：doc_parse_completed/doc_extract_completed/collaboration_start/collaboration_success/collaboration_failed/collaboration_completed/collaboration_timeout；仅公网HTTPS。更新必填webhook_id，且webhook_url/event_types/app_id至少一个；app_id省略保留、null/[]清空。转换URL须HTTPS且≤2048字符，文件上限按Base64解码后的字节数校验；scale>0默认1；起止页≥1且末页≥起始页。导出task_data/task_package恰好一个run_id，无节点/变量筛选；task_data格式excel/json，task_package显式word/markdown/html。
转换创建只返回task_id；转换查询没有数字任务status：data=null不能当成功，结果对象按img_detail_list或电子表格file_type/view_type/spreadsheet_manifest_url读取。检查HTTP/业务错误，并设客户端轮询截止时间；始终无可用结果则报告未确认，不编造失败状态、不重提处理POST。

### 响应 shape

合成局部示例，非生产抓包或生命周期状态保证。E+S 即用 S 替换 E.data；bare+S 为整个未包装响应。+recorded_credits?、+usage? 分别表示顶层可选非负数值和用量对象，不在 E.data 内。可选字段不保证同时出现，数组只展示一个代表元素。成功 code 常为 success/200；null、失败分支可能不同。仅列核心结果，非全部可选字段。

```json
{"E":{"code":"success","message":"","tips":null,"data":{}}}
```
共用元素：doc_recognize_result→Page；普通extraction_result/output_result→Field；分组结果保留object_values，其extraction_result也用Field。表格单元格见上方修正例。下方空集合表示复用元素结构，并非保证没有结果。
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
  "S39":{"range":{"offset":0,"size":20,"total":1},"list":[{"app_id":"ootb_m9n2p5q8r1t4v7w0x3y6z9a2b5","app_name":"采购订单","source":"preset","engine_type":"extract","ai_function":1409,"template_key":"purchase-order","description":"多语种采购订单智能提取字段"}]},
  "S40":{"app_id":"id1","app_name":"X","source":"custom","ai_function":1407,"config_version":"v1","allowed_parse_modes":["standard"],"stamp_recognition_available":true},
  "S41":{"response_type":"extract","task_id":"id1","message":"","status":4,"doc_recognize_result":[],"extraction_result":[{"field_key":"invoice_no","field_name":"X","object_values":[{"pages":[1],"extraction_result":[]}]}],"metadata":{}},
  "S42":{"response_type":"extract","task_id":"id1","metadata":{}},
  "S43":{"result":{},"metadata":{"trace_id":"id1","attempt_verify_page_count":0,"actual_consume_page_count":0,"billable_pages":[1]}},
  "S44":{"response_type":"extract","task_id":"id1","status":4,"message":"","metadata":{},"doc_recognize_result":[],"extraction_result":[]},
  "S45":{"response_type":"extract","task_id":"id1","status":4,"message":"","metadata":{},"doc_recognize_result":[],"extraction_result":[],"ticket_count":1,"tickets":[{"ticket_id":"id1","ticket_index":1,"doc_type":"invoice","pages":[1],"extraction_result":[]}],"page_labels":[{}]}
}
```
