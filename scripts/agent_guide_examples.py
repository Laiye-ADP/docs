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
        tr("CLI（需要 Node.js/npm，选用时才安装）：", "CLI (Node.js/npm required; install only if chosen):"),
        "```bash",
        f'export ADP_BASE_URL="{base_url}"',
        "npm install -g @laiye-adp/agentic-doc-parse-and-extract-cli",
        "adp --help",
        'case "${ADP_API_KEY:-}" in *[![:space:]]*) ;; *) printf \'%s\\n\' \'Missing ADP_API_KEY\' >&2; exit 1 ;; esac',
        'adp config set --api-key "$ADP_API_KEY" --api-base-url "$ADP_BASE_URL"',
        "```",
        tr("config 可能检查连通性；切区同时改 Key/host，`--lang` 不切区。", "Config may check connectivity; change Key/host together. `--lang` does not switch regions."),
        "",
        tr("托管 MCP（宿主支持 Streamable HTTP；按其格式配置）：", "Hosted MCP (a Streamable HTTP host is required; adapt its format):"),
        "```json",
        json.dumps({"mcpServers": {"adp": {"url": base_url + "/mcp", "transport": "streamable-http", "headers": {"X-API-KEY": key_placeholder}}}}, separators=(",", ":")),
        "```",
        tr("Node.js MCP（Node.js 20+；宿主启动时注入 env）：", "Node.js MCP (Node.js 20+; the host injects env at startup):"),
        "```json",
        json.dumps({"mcpServers": {"adp": {"command": "npx", "args": ["-y", "@laiye-adp/mcp"], "env": {"ADP_API_KEY": key_placeholder, "ADP_ACCEPT_LANGUAGE": mcp_language}}}}, separators=(",", ":")),
        "```",
        tr("安全替换 Key，不假定 JSON 展开 env。Skill ≠ CLI安装/MCP连接，凭据不共享。",
           "Set Keys securely; JSON need not expand env. Skills do not install CLI/connect MCP; credentials are separate."),
        "",
        tr("### 三端能力矩阵", "### Capability matrix"), "",
        tr("| 能力 | REST | CLI | 托管 MCP | Node.js MCP |", "| Capability | REST | CLI | Hosted MCP | Node.js MCP |"),
        "| --- | --- | --- | --- | --- |",
        tr("| 解析/抽取 | 支持 | `parse`/`extract` | `parse_document`/预置工具/`execute_custom_extract_app` | 同左 |",
           "| Parse/extract | Yes | `parse`/`extract` | `parse_document`/presets/`execute_custom_extract_app` | Same |"),
        tr("| 分类/路由 | 支持 | 无 | `classify_document`/`extract_routed_document`及查询 | 同左 |",
           "| Classify/route | Yes | No | `classify_document`/`extract_routed_document` and queries | Same |"),
        tr("| 工作流 | 支持 | 无 | `create_workflow_application_from_template`/`execute_workflow_app`/`query_workflow_run` | 同左 |",
           "| Workflows | Yes | No | `create_workflow_application_from_template`/`execute_workflow_app`/`query_workflow_run` | Same |"),
        tr("| 协同/Webhook | 支持 | `human-review`/`webhook` | 无专用工具，用 REST | 同左 |",
           "| Review/Webhooks | Yes | `human-review`/`webhook` | No dedicated tools; use REST | Same |"),
        tr("| 本地文件 | 客户端读 Base64/上传 | 进程文件系统 | 不可读本地，由宿主上传 | 进程文件系统 |",
           "| Local files | Client reads Base64/uploads | Process filesystem | No local access; host uploads | Process filesystem |"),
        tr("| 工作流上传 | multipart | 无 | `prepare_file_upload`仅授权，宿主上传 | `upload_temporary_file`上传 |",
           "| Workflow upload | Multipart | No | `prepare_file_upload` authorizes; host uploads | `upload_temporary_file` uploads |"),
        tr("| 创建自定义应用 | 支持 | `custom-app create` | `create_high_speed_extract_app` | 无，用 REST/CLI |",
           "| Create custom app | Yes | `custom-app create` | `create_high_speed_extract_app` | No; use REST/CLI |"),
        tr("版本/账号/筛选可能改变能力；以完整分页 `tools/list` 或已安装 `adp schema` 为准。",
           "Version/account/filters vary; inspect paginated `tools/list` or installed `adp schema`."),
        "",
        tr("## 区域、凭据与调用前检查", "## Region and credentials"), "",
        tr("| 区域 | 获取 Key | REST Base URL / 托管 MCP |", "| Region | Get a Key | REST Base URL / hosted MCP |"),
        "| --- | --- | --- |",
        tr("| 中国区 | [获取 API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp` |",
           "| Mainland China | [Get an API Key](https://adp.laiye.com?from=getkey) | `https://adp.laiye.com` / `/mcp` |"),
        tr("| 全球区 | [获取 API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp` |",
           "| Global | [Get an API Key](https://adp-global.laiye.com?from=getkey) | `https://adp-global.laiye.com` / `/mcp` |"),
        "",
        tr("请求前拒绝空/纯空白 `ADP_API_KEY`，引导上表获取并保存到宿主凭据/env。勿打印/提交/追踪Key。REST用 `X-API-KEY` 非Bearer；公共云显式 `tenant_name=laiye`，专属用分配值。",
           "Reject absent/blank `ADP_API_KEY` before requests; obtain above, save in host credentials/env. Never print/commit/trace Keys. REST: `X-API-KEY`, not Bearer; public `tenant_name=laiye`, dedicated assigned values."),
        tr("语言/tenant不切换REST/托管区域。Node `ADP_ACCEPT_LANGUAGE`/`accept_language`同时选语言/区域（zh中国/en全球），不换Key。勿跨区试探；404不等于无效Key。",
           "Language/tenant do not switch REST/hosted regions. Node `ADP_ACCEPT_LANGUAGE`/`accept_language` selects language/region (zh China/en global), not Key. No cross-region probing; 404 alone is inconclusive."),
        tr("不每次预查积分或验证 Key。诊断可选只读 `GET /open/agentic_doc_processor/laiye/v1/webhook/events`；实际返回积分不足才停止重提并引导同区域平台补充。",
           "No per-call credit/auth precheck. Optional diagnostics: read-only `GET /open/agentic_doc_processor/laiye/v1/webhook/events`. On an actual insufficient-credit error, stop resubmitting and use the matching platform."),
        tr("首次接入或排障可查看[连通性与鉴权自检](/api-reference/troubleshooting)。",
           "For initial setup or troubleshooting, see [connectivity and authentication checks](/en/api-reference/troubleshooting)."),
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
        tr("### 1. 票据、卡证与采购订单", "### 1. Invoices, cards and purchase orders"), "",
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
        tr("### 2. 金融财报及官方工作流", "### 2. Official workflows"), "",
        tr("财务应付 `finance_payable`、费用报销 `expense_reimbursement`、金融财报 `financial_report_extraction`；直接 `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`：",
           "Accounts payable `finance_payable`, expenses `expense_reimbursement`, financial reports `financial_report_extraction`; call `POST /open/agentic_engine/laiye/v1/app/applications/create-from-template`:"),
        '`{"template_key":"financial_report_extraction"}` → `data.application_id` + `data.release_version_id`.',
        tr("创建发布或复用应用，返回账号应用 ID 记为 A；模板固定 ID 不能用于应用范围上传。",
           "Creates/publishes or reuses an account app; call its returned ID A. Fixed template IDs cannot scope uploads."),
        '`POST /open/agentic_engine/laiye/files/upload` (`multipart/form-data`): `chunk=@report.pdf`, `application_id=A`, `sharing_scope=application`.',
        tr("上传成功映射 `data.download_url/file_name/content_type` → `files[].url/name/mime_type`；由客户端设 boundary。公网文件可直接填 files。",
           "Map successful `data.download_url/file_name/content_type` → `files[].url/name/mime_type`; let the client set boundary. Public URLs can populate files directly."),
        '`POST /open/agentic_engine/laiye/v1/app/run/create/task`: `{"application_id":"A","files":[{"url":"<download_url>","name":"report.pdf","mime_type":"application/pdf"}]}`.',
        tr("`inputs` 按已发布配置，无额外参数可省略；版本 ID 可省略。`data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`；仅 `succeeded` 读 `output`，失败读 `error`，`paused` 非成功。",
           "Optional: published `inputs`, version ID. `data.run_id` → `GET /open/agentic_engine/laiye/v1/app/run/query/task/{run_id}`; only `succeeded`: consume `output`; failure: inspect `error`; `paused` is not success."),
        "",
        tr("### 3. 自定义抽取与临时开关", "### 3. Custom extraction"), "",
        tr("仅新建时用例 `{" + '"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]' + "}`；表格 `field_type=table` 需 `sub_fields`。返回 `config_version` 不等于发布，可按需发布。",
           "Create only when requested: `{" + '"ai_function":1425,"app_name":"Invoice","extract_fields":[{"field_key":"no","field_name":"Number","field_type":"string"}]' + "}`. Tables require `field_type=table` plus `sub_fields`. A returned `config_version` is not publication; publish as needed."),
        tr("单应用 `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement` 放顶层：省略/null 继承，false 关闭，仅本次生效。跨页增强需同时关闭 highlight/confidence。高速不支持协同，`with_rec_result=true` 也不返回解析。",
           "Single-app top-level `enable_highlight/enable_confidence/enable_field_value_translation/enable_cross_page_enhancement`: omitted/null inherit, false disables; one call. Cross-page requires highlight/confidence=false. Fast: no review/parsing output, even `with_rec_result=true`."),
        "",
        tr("### 4. 人机协同", "### 4. Human review"), "",
        tr("需已发布标准版+异步抽取；标准创建 `ai_function=1406`，必填 app_name/extract_fields/parse_mode，非高速1425。规则 `rule_dimension` 用实际字段名，`rule_setting` 为转人工条件；`rule_logic`:1 OR/2 AND。启停用新文档核验。",
           "Published standard app + async only. Create: `ai_function=1406`, app_name/extract_fields/parse_mode required, not fast1425. `rule_dimension`:actual field; `rule_setting`:review trigger; `rule_logic`:1 OR/2 AND. Verify toggles with new files."),
        tr("保存抽取 `data.task_id` 和 `data.metadata.collaboration_task_id`。后者查询 `/collaboration/task/{task_id}`，并作为修正 `file_task_id`，非抽取ID/task_number/data_id。`task_state`:1等待/2待审核/3自动通过/4人工完成/5失败/6取消，仅2可提交。",
           "Save extraction `data.task_id` and `data.metadata.collaboration_task_id`. The latter goes in `/collaboration/task/{task_id}` and correction `file_task_id`, not extraction ID/task_number/data_id. `task_state`:1 waiting/2 review/3 auto-pass/4 reviewed/5 failed/6 cancelled; submit only at2."),
        tr("修正例 `{" + '"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]' + "}`。表格 `table_values`:行→单元格，值用 `[{\"field_value\":\"corrected\",\"references\":[]}]`。整表替换需保留全部行/field_key/references；提交即完成，错误也先回查。用原抽取ID读最终 `output_result`。",
           "Correction: `{" + '"file_task_id":"<review-id>","collaboration_result":[{"field_name":"Number","field_type":"string","field_values":["corrected"]}]' + "}`. Table `table_values`:rows→cells, values `[{\"field_value\":\"corrected\",\"references\":[]}]`; replaces whole table, preserve rows/field_key/references. Submission completes review; re-query even on error. Extract ID gives final `output_result`."),
        "",
        tr("### 5. 独立分类与自动路由", "### 5. Classify/route"), "",
        tr("分类创建 `{" + '"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]' + "}`。`/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`；读 `segments[].category_key/category_name/pages`、`unclassified_pages`。",
           "Classification app: `{" + '"ai_function":1426,"app_name":"Classify","classify_types":[{"category_key":"contract","type_name":"Contract","description":"Signed contract"}]' + "}`. `/app/doc/classify/create/task` → task_id → `/app/doc/classify/query/task/{task_id}`; read `segments[].category_key/category_name/pages`, `unclassified_pages`."),
        tr("路由 `/app/doc/extract/routed/create/task`: `app_ids`=1～10个1425/1423/1424，名称trim后不区分大小写唯一，按名/描述选择；查询 `/app/doc/extract/routed/query/task/{task_id}`。三个临时开关位于 `model_params`，不是顶层。`extraction_result[].object_values[]` 按应用分组；`partial_success` 逐实例核对。",
           "Routing `/app/doc/extract/routed/create/task`: `app_ids`=1–10 types1425/1423/1424; trimmed names case-insensitively unique, used with descriptions for selection. Query `/app/doc/extract/routed/query/task/{task_id}`. Switches in `model_params`, not top-level. App-grouped `extraction_result[].object_values[]`; inspect `partial_success` instances."),
        tr("两者仅 PDF/PNG/JPEG，≤100 MB/260原页；文件来源严格二选一，页码从1起。分类状态pending/running/success/failed，路由另有partial_success。分类同步task_id不能异步查询。",
           "Both: PDF/PNG/JPEG, ≤100 MB/260 original pages; exactly one file source, pages start at1. Classification states pending/running/success/failed; routing adds partial_success. Sync classification task_id cannot be queried asynchronously."),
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
        tr("批量调用、退避和轮询建议见[速率、并发与超时](/api-reference/rate-limits)。",
           "For batch submission, backoff, and polling, see [rate limits, concurrency, and timeouts](/en/api-reference/rate-limits)."),
        "",
    ]
    return lines
