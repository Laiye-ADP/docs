"""Compact, bilingual onboarding and executable examples for the agent guide.

Only the published contract is described here. The operation index and preset
catalog are supplied by generate-agent-guide.py, not copied from live accounts.
"""
from __future__ import annotations

import json
from textwrap import dedent


def _block(value: str) -> list[str]:
    return dedent(value).strip("\n").splitlines()


def _cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def intro(en: bool, sample: str, smoke: dict, catalog: list[dict]) -> list[str]:
    """Return the self-contained introduction, without the operation index."""
    def tr(zh: str, english: str) -> str:
        return english if en else zh

    base_url = "https://adp-global.laiye.com" if en else "https://adp.laiye.com"
    mcp_language = "en" if en else "zh"
    key_placeholder = "<your-global-key>" if en else "<your-china-key>"
    request_json = json.dumps(smoke, ensure_ascii=False, separators=(",", ":"))
    lines = [
        "---",
        'title: "ADP agent guide"' if en else 'title: "ADP Agent 接入指南"',
        tr('description: "单文件接入决策、典型调用链、核心参数与响应结构。"',
           'description: "ADP setup, recipes and API quick reference."'),
        "---", "",
        tr("> 从公开契约生成，不读取私有应用。", "> Generated from public contracts, not private apps."),
        "",
        tr("本页含接入、五类流程、全部接口核心参数/响应及关键嵌套输入；完整 Schema 见 OpenAPI。",
           "Setup, five recipes, all operations' core inputs/responses and essential nested inputs are here; full schemas remain in OpenAPI."),
        "",
        tr("## 先选接入方式", "## Connection"), "",
        tr("| 需求 | 入口 | 第一步 |", "| Need | Entry point | First step |"),
        "| --- | --- | --- |",
        tr("| 本地文件/批处理 | CLI | 安装并执行下方 `adp --help` |", "| Local files/batches | CLI | Install, run `adp --help` below |"),
        tr("| Agent 工具调用 | MCP | 保存下方宿主配置并连接 |", "| Agent tools | MCP | Save the host configuration below and connect |"),
        tr("| 应用集成 | REST | 配对 Key/host，选下方一个样例 |", "| Application integration | REST | Match Key/host; choose one example below |"),
        "",
        tr("CLI（需要 Node.js 20+、Python 3.10+，选用时才安装）：", "CLI (Node.js 20+ and Python 3.10+ required; install only if chosen):"),
        "```bash",
        "npm install -g @laiye-adp/cli@2.0.0",
        "adp --help",
        "adp config set",
        "adp config set --region global --lang en" if en else "adp config set --region cn --lang zh",
        "```",
        tr("按提示在终端输入 API Key；已有安全环境变量也可复用。示例固定账号区域，使用前按账号实际区域调整。连接设置统一由 `config set` 保存，业务命令不接受 `--lang` 等连接参数。按需用 `adp config check` 检查连接。完整说明见 [CLI](/products/adp-cli)。",
           "Enter the API Key in the terminal when prompted, or reuse a securely configured environment variable. Adjust the example region to match your account. Save connection settings through `config set`; business commands do not accept connection flags such as `--lang`. Use `adp config check` when needed. See the [CLI guide](/en/products/adp-cli)."),
        "",
        tr("在支持 Streamable HTTP 的客户端中配置托管 MCP。", "Configure hosted MCP in a client that supports Streamable HTTP."),
        "```json",
        json.dumps({"mcpServers": {"adp": {"url": base_url + "/mcp/v2", "transport": "streamable-http", "headers": {"X-API-KEY": key_placeholder}}}}, separators=(",", ":")),
        "```",
        tr("本地接入需要 Node.js 20 或以上版本。", "Local MCP access requires Node.js 20 or later."),
        "```json",
        json.dumps({"mcpServers": {"adp": {"command": "npx", "args": ["-y", "@laiye-adp/mcp@2.0.0"], "env": {"ADP_API_KEY": key_placeholder, "ADP_ACCEPT_LANGUAGE": mcp_language}}}}, separators=(",", ":")),
        "```",
        tr("将 API Key 保存到客户端的凭据配置。OAuth 2.0 和文件上传的接入步骤见 [ADP MCP](/products/adp-mcp)。",
           "Store your API Key in the client's credential settings. For OAuth 2.0 and file upload setup, see [ADP MCP](/en/products/adp-mcp)."),
        "",
        tr("### 三端能力矩阵", "### Capability matrix"), "",
        tr("| 能力 | REST | CLI | 托管 MCP | Node.js MCP |", "| Capability | REST | CLI | Hosted MCP | Node.js MCP |"),
        "| --- | --- | --- | --- | --- |",
        tr("| 解析/抽取 | 支持 | `parse`/`extract` | `parse_document`、`extract_document` | 同左 |",
           "| Parse/extract | Yes | `parse`/`extract` | `parse_document`, `extract_document` | Same |"),
        tr("| 文档分类 | 支持 | `classify` | `classify_document` | 同左 |",
           "| Document classification | Yes | `classify` | `classify_document` | Same |"),
        tr("| 智能匹配抽取 | 支持 | 无专用命令 | `extract_document_auto_match` | 同左 |",
           "| Routed extraction | Yes | No dedicated command | `extract_document_auto_match` | Same |"),
        tr("| 运行已发布的工作流 | 支持 | 无 | `run_workflow` | 同左 |",
           "| Run a published workflow | Yes | No | `run_workflow` | Same |"),
        tr("| 人机协同 | 支持 | 无专用命令 | 无专用工具，用 REST | 同左 |",
           "| Human review | Yes | No dedicated command | No dedicated tools; use REST | Same |"),
        tr("| Webhook 管理 | 支持 | `webhook` | 无专用工具，用 REST | 同左 |",
           "| Webhook management | Yes | `webhook` | No dedicated tools; use REST | Same |"),
        tr("| 本地文件 | 客户端读 Base64/上传 | 进程文件系统 | 不可读本地，由宿主上传 | 进程文件系统 |",
           "| Local files | Client reads Base64/uploads | Process filesystem | No local access; host uploads | Process filesystem |"),
        tr("| 文件上传 | multipart | 处理本地输入时自动上传 | `prepare_file_upload` 批量获取授权，按 client_ref 对应文件，由宿主分别上传 | `upload_file` 批量上传，按 file_path/file_name 对应逐项结果 |",
           "| File upload | Multipart | Automatic for local processing inputs | `prepare_file_upload` prepares grants in batches; the host maps files by client_ref and uploads each one | `upload_file` uploads a batch and identifies each result by file_path/file_name |"),
        tr("| 创建自定义应用 | 支持 | `apps create` | `create_app` | 同左 |",
           "| Create a custom app | Yes | `apps create` | `create_app` | Same |"),
        "",
        tr("多份本地文件尽量放入一次 `upload_file` 的 `files` 数组，工具会并行发起上传并逐项返回结果。Node.js 返回的每项保留 index、原样输入的 file_path 和原本地文件名 file_name，便于区分同名不同路径的文件。无法确定文件名时 file_name 可为空，仍可用 file_path 和 index 定位。按 status 读取成功项的 data.download_url，继续后续处理；只对失败项按 error 处理，acceptance_unknown=true 时先核实是否已受理，不盲目重试整批。托管连接仍用 client_ref 对应文件与授权，通过 `prepare_file_upload` 一次准备 1～20 份独立授权，超过 20 份时由宿主分批准备；宿主可并行发起每份文件的 HTTP 上传，但必须分别使用对应授权的 headers 和 form_fields。自动并行调度取决于宿主支持。上传不占用解析、抽取的处理并发额度，也没有单独的上传并发业务额度，仍受文件大小、存储容量、文件数量、连接与服务资源约束。",
           "For multiple local files, include them in one `upload_file` files array when practical. The tool starts their uploads concurrently and returns individual results. Each Node.js result retains index, the original input file_path, and the original local file_name so files with the same name in different directories remain distinguishable. If the filename cannot be determined, file_name may be empty; locate the item by file_path and index. Use status to read each successful item's data.download_url and continue processing. Handle only failed items according to error; when acceptance_unknown=true, first confirm whether the item was accepted instead of blindly retrying the batch. Hosted connections still map files and grants by client_ref. Prepare 1–20 independent grants per `prepare_file_upload` call and split larger sets into preparation batches. The host may start each file's HTTP upload concurrently but must use that file's own headers and form_fields. Automatic concurrent scheduling depends on host support. Uploads do not consume parsing or extraction processing slots and have no separate upload-concurrency business allowance; file-size, storage-capacity, file-count, connection, and service-resource constraints still apply."),
        "",
        tr("MCP 的文档解析、抽取和分类仅通过 `file_url` 提供文件。本地文件先上传，再将成功项的 `data.download_url` 作为 `file_url`；已有可下载的 HTTP(S) 文件地址时可直接使用。",
           "MCP parsing, extraction, and classification take files through `file_url` only. Upload local files first, then pass each successful item's `data.download_url` as `file_url`. Use an existing downloadable HTTP(S) address directly when available."),
        "",
        tr("在 MCP 中，用 `create_app` 保存要复用的规则。抽取应用传 `app_name` 和 `extract_fields`，`engine_type` 默认为 `extract`，将返回的 `app_id` 传给 `extract_document`。需要识别材料文种和页码时，先复用当前账号已有的合适分类应用。如果需要创建分类应用，传 `app_name`、`engine_type=classify` 和 `classify_types`，为每个类别填写 `category_key` 和 `type_name`。",
           "In MCP, use `create_app` to save reusable rules. For an extraction app, pass `app_name` and `extract_fields`. The default `engine_type` is `extract`. Use the returned `app_id` with `extract_document`. To identify document types and their pages, reuse a suitable classification app owned by the current account. To create one, pass `app_name`, `engine_type=classify`, and `classify_types` with a `category_key` and `type_name` for each category."),
        "",
        tr("将分类应用的 `app_id` 和一份文件的 `file_url` 传给 `classify_document`。结果列出每份材料的文种和原始页码，以及未分类页。多个文件逐份调用，按输入文件汇总。`wait=false` 提交后台任务后，用返回的 `task_ref` 调用 `get_task`。",
           "Pass the classification app's `app_id` and one file's `file_url` to `classify_document`. Results list each document type and its original page numbers, along with unclassified pages. For multiple files, call once per file and group the results by input file. With `wait=false`, pass the returned `task_ref` to `get_task` to query the background task."),
        "",
        tr("需要为混合材料匹配应用并抽取字段时，先用 `tools/list` 确认当前连接支持 `extract_document_auto_match`。用 `list_apps` 传 `engine_type=extract`、`source=custom`，从返回结果中选取 `supports_auto_match_extraction=true` 的应用。已知 ID 时也可用 `get_app` 核对。把 1～10 个不同的实际应用 ID 放入 `app_ids`，与 `file_url` 一起传给工具。同页多张票据时在顶层传 `enable_page_segmentation=true`。传 `wait=false` 后用原 `task_ref`（`kind=routed_extract`）调用 `get_task`。逐项读取 `data.extraction_result[].object_values[]`，保留同页不同实例，检查 `partial_success` 和 `data.unclassified_pages`。用 `usage.settlement_status` 判断是否已结算，按 `usage.settled_credits` [核对实扣积分](/mcp/tools#核对智能匹配抽取积分)。见[调用示例](/mcp/examples#混合材料智能匹配抽取)。",
           "For mixed files, check `tools/list` for `extract_document_auto_match`. Call `list_apps` with `engine_type=extract` and `source=custom`, then select results with `supports_auto_match_extraction=true`. For known IDs, check `get_app`. Pass 1–10 distinct app IDs in `app_ids` alongside `file_url`. Set top-level `enable_page_segmentation=true` for multiple receipts per page. With `wait=false`, pass the original `task_ref` (`kind=routed_extract`) to `get_task`. Read each entry in `data.extraction_result[].object_values[]`, keep separate documents on the same page, and check for `partial_success` and `data.unclassified_pages`. Check `usage.settlement_status` and [verify the debit](/en/mcp/tools#check-routed-extraction-charges) with `usage.settled_credits` after settlement. See the [example](/en/mcp/examples#extract-from-a-mixed-file)."),
        "",
        tr("MCP 使用 `get_task` 查询、`cancel_task` 取消文档任务，每次选择 `task_ref` 或 `task_id` 加 `task_type` 一组标识。仅支持取消尚未被领取的排队解析、单应用抽取或分类任务。CLI 在对应业务组使用 `query`、`cancel`，例如 `adp extract query --file tasks.json --watch --json`。一次性字段抽取同步返回，不能查询或取消。",
           "MCP uses `get_task` to query and `cancel_task` to cancel document tasks. Pass either `task_ref` or `task_id` plus `task_type`. Cancellation is limited to unclaimed queue entries for parsing, single-app extraction, or classification. The CLI uses `query` and `cancel` in the matching document group, for example `adp extract query --file tasks.json --watch --json`. One-off field extraction is synchronous and cannot be queried or cancelled."),
        "",
        tr("用 `tools/list` 确认当前 MCP 连接提供 `run_workflow`。调用 `list_apps` 时传 `engine_type=workflow`，将已发布工作流的 `data.list[].app_id` 作为 `app_id` 传给 `run_workflow`。按应用要求提供 `inputs` 和 `files[].url`。仅支持运行已有工作流，不能用模板 ID 或历史 `run_id` 发起运行。异步提交时传 `wait=false`，将返回的 `task_ref` 传给 `get_task`。工作流不支持 `cancel_task`。提交结果不明时先查运行记录，避免重复执行。见[运行已有工作流](/mcp/examples#运行已有工作流)。",
           "Check `tools/list` for `run_workflow` on the current MCP connection. Call `list_apps` with `engine_type=workflow` and pass the published workflow’s `data.list[].app_id` as `app_id` to `run_workflow`. Provide `inputs` and `files[].url` as required by the app. Only existing workflows can run. Template IDs and past `run_id` values cannot start a run. For background runs, set `wait=false` and pass the returned `task_ref` to `get_task`. Workflows do not support `cancel_task`. If submission is uncertain, check the run history to avoid duplicate execution. See [Run an existing workflow](/en/mcp/examples#run-an-existing-workflow)."),
        "",
        tr("## 区域、凭据与调用前检查", "## Region and credentials"), "",
        tr("| 区域 | 获取 Key | REST Base URL / 托管 MCP |", "| Region | Get a Key | REST Base URL / hosted MCP |"),
        "| --- | --- | --- |",
        tr("| 中国区 | [获取 API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp/v2` |",
           "| Mainland China | [Get an API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp/v2` |"),
        tr("| 全球区 | [获取 API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp/v2` |",
           "| Global | [Get an API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp/v2` |"),
        "",
        tr("请求前拒绝空/纯空白 `ADP_API_KEY`，引导上表获取并保存到宿主凭据/env。勿打印/提交/追踪Key。REST用 `X-API-KEY` 非Bearer；公共云显式 `tenant_name=laiye`，专属用分配值。",
           "Reject absent/blank `ADP_API_KEY` before requests; obtain above, save in host credentials/env. Never print/commit/trace Keys. REST: `X-API-KEY`, not Bearer; public `tenant_name=laiye`, dedicated assigned values."),
        tr("REST 和托管 MCP 按连接地址选择区域。手动排障时，请在 Key 的签发区域检查，单凭 404 无法确定原因。",
           "The connection address selects the region for REST and hosted MCP. When troubleshooting manually, check the Key in its issuing region. A 404 alone does not identify the cause."),
        "",
        tr("Node.js MCP 可识别公有云 API Key 的所属区域，也可使用指定的区域、API 地址或 CLI 凭据。`ADP_ACCEPT_LANGUAGE` 独立设置响应语言。",
           "Node.js MCP can detect the public cloud region of an API Key or use an explicit region, API address, or saved CLI credentials. Set `ADP_ACCEPT_LANGUAGE` to choose the response language independently."),
        tr("不每次预查积分或验证 Key。诊断可选只读 `GET /open/agentic_doc_processor/laiye/v1/webhook/events`；实际返回积分不足才停止重提并引导同区域平台补充。",
           "No per-call credit/auth precheck. Optional diagnostics: read-only `GET /open/agentic_doc_processor/laiye/v1/webhook/events`. On an actual insufficient-credit error, stop resubmitting and use the matching platform."),
        tr("首次接入或排障可查看[连通性与鉴权自检](/api-reference/troubleshooting)。",
           "For initial setup or troubleshooting, see [connectivity and authentication checks](/en/api-reference/request-guide)."),
        "",
        tr("## 一次可选的文档连通性样本", "## Optional paid smoke test"), "",
        tr(f"固定样本：`{sample}`，一页纯文字 PDF，非票据评测。处理可能扣积分，只在用户同意后选一种语言运行一次，不自动试跑。官方解析 app_id 已填写，无需创建自定义应用。",
           f"Sample: `{sample}`, one plain-text PDF page, not an invoice benchmark. Processing may cost credits: choose one language, run once with user consent, never automatically. The official parsing app_id is supplied; no custom app is needed."),
        tr("Bash 需 `curl`/`jq`，Python 仅标准库，JS 需 Node.js 20+。先安全设置 Key；本页默认中国区，切区同时替换 Key/`ADP_BASE_URL`。",
           "Requires Bash+curl+jq, Python stdlib, or Node.js 20+. Set the Key securely; examples default to global. Change Key/`ADP_BASE_URL` together to switch regions."),
    ]
    lines += _block(r'''
        ```bash
        case "${ADP_API_KEY:-}" in *[![:space:]]*) ;; *) echo 'Missing ADP_API_KEY' >&2; exit 1 ;; esac
        command -v jq >/dev/null || { echo 'Install jq' >&2; exit 1; }
        ADP_BASE_URL="${ADP_BASE_URL:-__DEFAULT_BASE__}"
        ADP_TENANT="${ADP_TENANT:-laiye}"
        response_file=$(mktemp) || exit 1
        trap 'rm -f "$response_file"' EXIT
        if ! http=$(curl --silent --show-error --max-time 120 --output "$response_file" --write-out '%{http_code}' \
          "$ADP_BASE_URL/open/agentic_doc_processor/$ADP_TENANT/v1/app/doc/recognize" \
          --header "X-API-KEY: $ADP_API_KEY" --header 'Content-Type: application/json' \
          --data '__REQUEST_JSON__'); then
          echo 'POST outcome unknown; preserve task_id; do not resend' >&2; exit 1
        fi
        case "$http" in 2??) ;; *) echo "HTTP $http" >&2; exit 1 ;; esac
        jq -e 'has("code") and (.code == "success" or .code == 200)' "$response_file" >/dev/null || { echo 'Business failure' >&2; exit 1; }
        jq -e '.data.status == 4' "$response_file" >/dev/null || { jq '{task_id:.data.task_id,status:.data.status}' "$response_file"; exit 1; }
        jq '.data' "$response_file"
        ```
    '''.replace("__REQUEST_JSON__", request_json).replace("__DEFAULT_BASE__", base_url))
    lines += ["", tr("Python 仅标准库：", "Python stdlib:")]
    lines += _block('''
        ```python
        import json, os, urllib.request, urllib.error
        key = os.environ.get("ADP_API_KEY", "")
        if not key.strip():
            raise SystemExit("Missing ADP_API_KEY")
        base = os.environ.get("ADP_BASE_URL", "__DEFAULT_BASE__")
        tenant = os.environ.get("ADP_TENANT", "laiye")
        payload = __REQUEST_JSON__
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
    '''.replace("__REQUEST_JSON__", request_json).replace("__DEFAULT_BASE__", base_url))
    lines += ["", tr("JavaScript：Node.js 20+：", "JavaScript: Node.js 20+:")]
    lines += _block('''
        ```javascript
        const key = process.env.ADP_API_KEY;
        if (!key?.trim()) throw new Error("Missing ADP_API_KEY");
        const base = process.env.ADP_BASE_URL ?? "__DEFAULT_BASE__";
        const tenant = process.env.ADP_TENANT ?? "laiye";
        let response;
        try {
          response = await fetch(`${base}/open/agentic_doc_processor/${tenant}/v1/app/doc/recognize`, {
            method: "POST", headers: { "X-API-KEY": key, "Content-Type": "application/json" },
            body: JSON.stringify(__REQUEST_JSON__), signal: AbortSignal.timeout(120000),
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
    '''.replace("__REQUEST_JSON__", request_json).replace("__DEFAULT_BASE__", base_url))
    lines += [
        "", tr("## 按任务选择最短调用链", "## Task recipes"), "",
        tr("优先已公开高速版，不编造高速 ID。默认不列自定义应用/工作流；仅用户要求时列举，已知自有 `app_id` 直接用。",
           "Prefer published fast options; never invent fast IDs. Do not list custom apps/workflows unless requested; use known owned `app_id` directly."),
        "",
        tr("### 1. 票据、卡证、采购订单、送货单与收货单", "### 1. Invoices, cards, purchase orders, delivery notes, and goods receipt notes"), "",
        tr("公开预置 `app_id`，无需查私有列表：", "Public preset `app_id` values; no private inventory needed:"),
        tr("| 能力 | `app_id` | 选择规则 |", "| Capability | `app_id` | Selection |"),
        "| --- | --- | --- |",
    ]
    lines += [f"| {_cell(item['label'])} | `{_cell(item['app_id'])}` | {_cell(item.get('mode', ''))} |" for item in catalog]
    lines += [
        "",
        tr("`app_id` + HTTP(S) `file_url` 或 `file_base64` → `createDocumentExtractTask` → `data.task_id` → `queryDocumentExtractTask` → `status=4` 读 `extraction_result`。无需先上传；本地路径/上传授权/file_id 都不是文件 URL。卡证按表选 ID，`card_type` 仅支持该提示的应用可用，勿猜值。",
           "`app_id` + HTTP(S) `file_url` or `file_base64` → `createDocumentExtractTask` → `data.task_id` → `queryDocumentExtractTask` → `status=4`: `extraction_result`. Upload optional; paths/authorizations/file_id are not URLs. Use the listed card ID; never guess `card_type`."),
        "",
        tr("### 2. 通过 OpenAPI 运行官方工作流", "### 2. Run official workflows through OpenAPI"), "",
        tr("财务应付 `finance_payable`、费用报销 `expense_reimbursement`、金融财报 `financial_report_extraction`；直接 `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`：",
           "Accounts payable `finance_payable`, expenses `expense_reimbursement`, financial reports `financial_report_extraction`; call `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`:"),
        '`{"template_key":"financial_report_extraction"}` → `data.application_id` + `data.release_version_id`.',
        tr("创建发布或复用应用，返回账号应用 ID 记为 A；模板固定 ID 不能用于应用范围上传。",
           "Creates/publishes or reuses an account app; call its returned ID A. Fixed template IDs cannot scope uploads."),
        '`POST /open/agentic_engine/laiye/files/upload` (`multipart/form-data`): `chunk=@report.pdf`, `application_id=A`, `sharing_scope=application`.',
        tr("上传时由客户端设置 boundary。同步和异步运行时，`files[].url` 可填上传返回的 `data.download_url` 或可访问的公网文件地址。需要准确的文件名或 MIME 类型时，可将 `data.file_name` 填入 `name`，将 `data.content_type` 填入 `mime_type`。",
           "Let the client set the upload boundary. For sync and async runs, set `files[].url` to the returned `data.download_url` or an accessible public file URL. For an exact filename or MIME type, use `data.file_name` for `name` and `data.content_type` for `mime_type`."),
        '`POST /open/agentic_engine/laiye/v1/app/run/create/task`: `{"application_id":"A","files":[{"url":"<download_url>"}]}`.',
        tr("`inputs` 按已发布配置，无额外参数可省略；版本 ID 可省略。`data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`；仅 `succeeded` 读 `output`，失败读 `error`，`paused` 非成功。",
           "Optional: published `inputs`, version ID. `data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`; only `succeeded`: consume `output`; failure: inspect `error`; `paused` is not success."),
        tr("工作流同步结果和终态查询中的 `usage.credits_consumed` 是已记录积分。仅当 `usage.settlement_status=settled` 时，用 `usage.settled_credits` 核对实扣。待结算时用原 `run_id` 查询，MCP v2 用原 `task_ref` 调用 `get_task`。缺失金额不能按 0 计算。",
           "For synchronous workflow results and terminal queries, `usage.credits_consumed` is the recorded total. Check `usage.settled_credits` only when `usage.settlement_status=settled`. For pending charges, query the same `run_id` or call MCP v2 `get_task` with the original `task_ref`. Treat missing amounts as unavailable."),
        "",
        tr("### 3. 自定义抽取与临时开关", "### 3. Custom extraction"), "",
        tr("只处理本次指定的字段时，调用[文档抽取](/api-reference/adp-api/document-extraction/extract-document-direct-fast)。直接提交一个 `file` 和 1–20 个 `fields`，使用 `data.extraction_result` 读取同步结果。",
           "To extract fields defined for a single request, use [Extract document](/en/api-reference/adp-api/document-extraction/extract-document-direct-fast). Pass one `file` and 1–20 `fields`, then read the synchronous result in `data.extraction_result`."),
        tr("能从用户要求确定类型时，填写 `fields[].field_type`。已知表格列时，列在 `sub_fields` 中，每列只填 `name` 时默认按 `string` 处理。不确定的类型和列交给服务推断。仅在有具体取值要求时填写 `prompt`。",
           "Set `fields[].field_type` when the user's request makes the type clear. List known table columns in `sub_fields`. Columns with only a `name` default to `string`. Let the service infer uncertain types and missing column lists. Add a `prompt` only for specific requirements."),
        tr("仅新建时用例 `{" + '"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]' + "}`；表格 `field_type=table` 需 `sub_fields`。返回 `config_version` 不等于发布，可按需发布。",
           "Create only when requested: `{" + '"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]' + "}`. Tables require `field_type=table` plus `sub_fields`. A returned `config_version` is not publication; publish as needed."),
        tr("单应用 `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement` 放顶层：省略/null 继承，false 关闭，仅本次生效。跨页增强需同时关闭 highlight/confidence。高速版即使传 `with_rec_result=true` 也不返回解析结果。",
           "Single-app top-level `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement`: omitted/null inherit, false disables; one call. Cross-page requires highlight/confidence=false. High-speed extraction omits parsing results even with `with_rec_result=true`."),
        "",
        tr("采购订单和卡证的同步抽取或异步任务创建请求支持顶层 `enable_field_value_translation`。传 `true` 开启翻译。字段和表格单元格的 `field_values` 保留原文 `field_value`，译文见 `field_value_translation`。译文缺失或为空时使用原文。",
           "For purchase orders, cards, and certificates, set top-level `enable_field_value_translation` to `true` in a sync request or when creating an async task. In each field or table cell, read `field_value_translation` in `field_values`. Use the original `field_value` if the translation is missing or empty."),
        "",
        tr("海外发票及收据（1423、1424）的单应用同步抽取和异步创建任务支持顶层 `enable_field_post_processing`。`true` 开启字段后处理，`false` 关闭，省略或传 `null` 沿用应用配置，仅本次生效。",
           "For global invoices and receipts (1423, 1424), set top-level `enable_field_post_processing` on a single-app sync request or when creating an async task. Use `true` to enable or `false` to disable field post-processing for this call only. Omit or pass `null` to inherit the app setting."),
        tr("### 4. 人机协同", "### 4. Human review"), "",
        tr("高速版（`ai_function=1425`）和经典版（`1406`）自定义抽取均支持人机协同。在已发布的应用上启用规则。`model_params.disable_collaboration` 为 `0` 时按规则处理（异步默认），为 `1` 时跳过协同（同步默认）。建议使用异步抽取跟踪审核进度。",
           "High-speed (`ai_function=1425`) and standard (`1406`) custom extraction both support human review. Enable review rules on a published app. Set `model_params.disable_collaboration` to `0` to apply the rules (async default) or `1` to skip review (sync default). Use async extraction to track progress."),
        tr("规则 `rule_dimension` 用实际字段名，`rule_setting` 为转人工条件；`rule_logic`:1 OR/2 AND。启停用新文档核验。",
           "Use the actual field name for `rule_dimension` and the review trigger for `rule_setting`. Set `rule_logic` to 1 for OR or 2 for AND. Verify rule changes with new files."),
        tr("保存抽取 `data.task_id` 和 `data.metadata.collaboration_task_id`。后者查询 `/collaboration/task/{task_id}`，并作为修正 `file_task_id`，非抽取ID/task_number/data_id。`task_state`:1等待/2待审核/3自动通过/4人工完成/5失败/6取消，仅2可提交。",
           "Save extraction `data.task_id` and `data.metadata.collaboration_task_id`. The latter goes in `/collaboration/task/{task_id}` and correction `file_task_id`, not extraction ID/task_number/data_id. `task_state`:1 waiting/2 review/3 auto-pass/4 reviewed/5 failed/6 cancelled; submit only at2."),
        tr("修正例 `{" + '"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]' + "}`。表格 `table_values`:行→单元格，值用 `[{\"field_value\":\"corrected\",\"references\":[]}]`。整表替换需保留全部行/field_key/references；提交即完成，错误也先回查。用原抽取ID读最终 `output_result`。",
           "Correction: `{" + '"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]' + "}`. Table `table_values`:rows→cells, values `[{\"field_value\":\"corrected\",\"references\":[]}]`; replaces whole table, preserve rows/field_key/references. Submission completes review; re-query even on error. Extract ID gives final `output_result`."),
        "",
        tr("### 5. 独立分类与智能匹配抽取", "### 5. Classification and classify-and-extract"), "",
        tr("分类创建 `{" + '"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]' + "}`。`/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`；读 `segments[].category_key/category_name/pages`、`unclassified_pages`。在支持页内拆分的环境中，创建或更新应用时可在顶层设置 `enable_page_segmentation`。默认关闭，更新时省略则保留原值。同步分类和异步提交可在顶层传布尔值 `enable_page_segmentation` 仅覆盖本次请求，省略时沿用应用配置。若 `granularity=mixed`，逐项读取 `segments[].page_regions` 的 `page` 和 `bbox_2d`，无区域的按整页处理。同页同类的不同实例分别保留。支持分类版本发布的环境中，优先运行已发布版，核对 `data.config_version`。",
           "Classification app: `{" + '"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]' + "}`. `/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`; read `segments[].category_key/category_name/pages` and `unclassified_pages`. Where supported, set `enable_page_segmentation` at the top level when creating or updating the app. It defaults to false and keeps its value if omitted on update. For synchronous or asynchronous classification, pass top-level `enable_page_segmentation` to override just that request. Omit it to inherit the app setting. For `granularity=mixed`, read `page` and `bbox_2d` for each entry in `segments[].page_regions`. Treat entries without regions as whole pages. Keep separate instances with the same category and page. Where version publishing is supported, classification uses the published version first. Check `data.config_version`."),
        tr("智能匹配抽取 `/app/doc/extract/routed` 或 `/app/doc/extract/routed/create/task` 接受 1～10 个 1425/1423/1424 应用 ID（`app_ids`）。名称去除首尾空格后忽略大小写判重，按名称和描述匹配。异步查询 `/app/doc/extract/routed/query/task/{task_id}`。同页多份材料可传 `model_params.enable_page_segmentation=true`。按应用遍历 `extraction_result[].object_values[]`，`granularity=mixed` 时逐项检查 `page_regions`，保留页码相同的不同实例。`partial_success` 时逐份检查 `status`。",
           "Submit `app_ids` with 1–10 apps of types 1425/1423/1424 to `/app/doc/extract/routed` or `/app/doc/extract/routed/create/task`. Matching uses names and descriptions. Trimmed names must be unique ignoring case. Query `/app/doc/extract/routed/query/task/{task_id}` for async tasks. Set `model_params.enable_page_segmentation=true` for multiple documents on one page. Iterate `extraction_result[].object_values[]` grouped by app. For `granularity=mixed` inspect each entry for `page_regions` and keep distinct entries with the same page number. Check each `status` on `partial_success`."),
        tr("智能匹配抽取同步结果及异步终态查询可在顶层 `usage` 返回原始处理页数 `num_pages`、已记录积分 `credits_consumed` 和分项 `billing_breakdown`（`split_classification`、`extraction`）。仅当 `settlement_status=settled` 时，用 `settled_credits` 核对实扣合计。`pending` 时可稍后查原异步任务，`unknown` 或金额缺失不能按 0 计算。未匹配也可能有分类费用。不要为查积分重新提交文件。",
           "For routed extraction, synchronous results and final asynchronous queries can include top-level `usage` with the original page count `num_pages`, recorded credits `credits_consumed` and `billing_breakdown` (`split_classification` and `extraction`). Check `settled_credits` only when `settlement_status=settled`. For `pending`, query the same asynchronous task later. An `unknown` status or missing amount does not imply zero. Classification may incur a charge even with no matches. Avoid resubmitting the file to check charges."),
        tr("两者仅支持 PDF、PNG、JPEG，原文件不超过 100 MiB、260 页。文件来源严格二选一，页码从 1 起。分类状态pending/running/success/failed/cancelled；路由状态pending/running/success/partial_success/failed。分类同步task_id不能异步查询。",
           "Both accept PDF, PNG, or JPEG files up to 100 MiB and 260 original pages. Choose exactly one file source. Page numbers start at 1. Classification states: pending/running/success/failed/cancelled. Routing states: pending/running/success/partial_success/failed. Sync classification task_id cannot be queried asynchronously."),
        "",
        tr("## 通用结果、重试与 SDK 规则", "## Results and SDKs"), "",
        tr("依次验HTTP、业务code、任务状态，缺code非成功；抽取/解析0未知/1就绪/2运行/4成功/5失败/6取消，勿套字符串状态。`/user/payment` 无code/data。转换即使HTTP200/code=success也可能data=null。",
           "Check HTTP→business code→task state; missing code is not success. Extract/parse:0 unknown/1 ready/2 running/4 success/5 failed/6 cancelled, not string states. `/user/payment` has no code/data. Conversion may return HTTP200/code=success/data=null."),
        tr("支持该字段的服务版本在data返回固定 `response_type`：抽取/四类预制=extract、解析=recognize、独立分类=classify、路由=routed_extract；转换暂无统一标签。旧响应可缺省，仍按调用接口识别；勿补造标签或以标签代替状态。创建回执的标签不表示完成，保留ID续查。POST超时可能已受理，不自动重发；429/并发/超时不同且不保证排队。错误按实际detail[]/detail/code/message/tips处理。`spreadsheet_billing`及`billing`仅为处理单位，缺失/null/{}不代表0积分；无统一usage，不用账号余额差算单次费用，也不每次预查积分。",
           "Supporting service versions return fixed data.response_type tags: extraction/four presets=extract, recognition=recognize, classification=classify, routing=routed_extract; conversion has no common tag. Older responses may omit it: identify by operation, never insert a tag or treat it as task success. A creation tag is not completion; keep IDs/query. Timed-out POSTs may be accepted: never auto-resubmit. Rate/concurrency/timeouts differ; no queue guarantee. Inspect actual detail[]/detail/code/message/tips. `spreadsheet_billing`/`billing` measure processing units; missing/null/{} does not establish zero credits. No unified usage: do not infer per-call cost from balance differences or preflight credits on every call."),
        tr("支持版本的应用抽取（含预制）和文档解析，在普通同步 POST 或对应异步 GET 的成功结果中可返回顶层 `usage`。`usage.num_pages` 是可靠的处理范围页数，不是计费数量；`usage.credits_consumed` 是已记录积分合计，与可用的 `usage.billing_breakdown` 分项之和一致。合计可能不完整，也可不带分项，不是预估或最终扣费。支持此行为的同步抽取限时等待本次直接关联的积分记录保存，不等待最终扣费确认；超时或保存失败仍可成功但缺积分合计和分项。同步解析不额外等待记录。顶层 `recorded_credits` 仅用于异步 GET，与嵌套合计同时返回时两者一致。缺失不等于0，不重提或加轮询。",
           "On supporting deployments, successful app-backed extraction (including presets) and recognition results can include top-level `usage` in normal synchronous POSTs and their async GET queries. `usage.num_pages` counts reliable processing-range pages, not billed quantity. `usage.credits_consumed` is the recorded total and agrees with the sum of `usage.billing_breakdown` when available. The total may be partial or appear without subtotals; it is not an estimate or the final deduction. Supporting sync extraction waits a limited time for directly linked credit records to be saved, not for confirmation of the final deduction. A timeout or save failure can leave the extraction successful but omit the total and subtotals. Sync recognition does not add a wait for records. Top-level `recorded_credits` is async GET only and agrees with the nested total when both are present. Missing is not zero; do not resubmit or add polling."),
        tr("待上线的文档Open错误增强仅覆盖抽取/解析/分类/路由12条端点中的已审核分支（预制抽取复用原端点），可选顶层 `error={code,retryable:false,fix}`，不替换原业务code。细码FILE_SOURCE_REQUIRED修正文件来源、APPLICATION_NOT_AVAILABLE核对应用/账号/区域、TASK_NOT_AVAILABLE核对原任务/对应查询；按本地化fix处理，不原样重试或重建收费任务。旧部署/其他失败可缺error，缺失不证明成功；非空error停止成功路径。鉴权/422、转换/工作流、未知异常、任务终态及积分不足不保证返回该对象；无新增SDK自动重试。",
           "Pending document Open error enhancement covers reviewed branches on 12 extraction/recognition/classification/routing endpoints (presets reuse extraction routes). Optional top-level `error={code,retryable:false,fix}` does not replace the outer code. FILE_SOURCE_REQUIRED: correct file input; APPLICATION_NOT_AVAILABLE: check app/account/region; TASK_NOT_AVAILABLE: verify the original task and matching query. Follow localized fix, never replay unchanged or recreate chargeable tasks. Older deployments/uncovered failures may omit error; absence is not success and non-null error stops success handling. Auth/422, conversion/workflows, unknown errors, terminal task failures and credits have no guarantee of this object. No SDK automatic retry is added."),
        tr("`operationId`不保证是官方SDK方法；生成后看实际签名，如Python常将 `createDocumentExtractTask` 转为 `create_document_extract_task`。",
           "`operationId` is not a promised official SDK method; inspect generated signatures, e.g. Python may map `createDocumentExtractTask` to `create_document_extract_task`."),
        tr("每份上传文件最大 200 MiB，部分旧版服务可能限制为 64 MiB。上传前按目标能力核对[文件格式与处理限制](/guide/file-limits)。",
           "Uploads support up to 200 MiB per file. Older deployments may enforce a 64 MiB limit. Check the [file formats and processing limits](/en/guide/file-limits) for the intended operation before uploading."),
        tr("批量调用、退避和轮询建议见[速率、并发与超时](/guide/rate-limits)。",
           "For batch submission, backoff, and polling, see [rate limits, concurrency, and timeouts](/en/guide/rate-limits)."),
        "",
    ]
    return lines
