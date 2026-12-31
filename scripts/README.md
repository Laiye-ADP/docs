# 文档维护与离线校验工具

从仓库根目录执行以下命令。建议使用独立 Python 虚拟环境；下文的 `python` 指向该环境。

```bash
python -m pip install -r scripts/requirements-docs.txt
python scripts/validate-docs-contract.py
python scripts/test-docs-contract.py -v
python scripts/test-sdk-probe-inputs.py -v
python scripts/generate-agent-guide.py --check
python scripts/generate-error-codes.py --check
```

这些命令检查规范、导航、公开示例和匿名合成数据，不调用 ADP 业务接口，不需要 API Key。通过检查不代表领导清单中的各项已经完成生产验收。

## Agent 指南

`generate-agent-guide.py` 从中英文公开 OpenAPI 生成对应的 `agent-guide.md`，并从 `docs.json` 导航生成根目录 `llms.txt`。`agent_guide_examples.py` 维护任务编排与可执行示例，`agent_guide_reference.py` 生成核心参数表及明确标注为合成数据的响应 shape。修改规范、导航或上述模块后运行生成，再用 `--check` 检查是否同步；不要直接编辑生成内容。

```bash
python scripts/generate-agent-guide.py
python scripts/generate-agent-guide.py --check
```

指南保留全部操作的核心参数、去重请求/响应形状及常用嵌套输入，不把整套 OpenAPI 模型复制进正文。维护时检查单页体积，行数不等于模型上下文占用。`llms.txt` 是覆盖 Mintlify 自动索引的自定义文件，因此必须保留全部可见导航页面（包括分组 `root`），不能只列两篇指南。

## 错误码参考页

使用与 CI 一致的 Python 3.13 维护。`generate-error-codes.py` 从已审核的 `data/error-code-catalog.json` 分别生成中英文 HTTP 参考表、外层业务码表和文档处理的嵌套 `error.code` 表，并核对公开规范的嵌套枚举。HTTP 标准名称来自标准库 `HTTPStatus`。积分不足等跨层级场景、特定接口的错误格式和脱敏响应示例直接维护在中英文 `error-codes.mdx` 的生成标记之外。

```bash
python scripts/generate-error-codes.py
python scripts/generate-error-codes.py --check
python scripts/generate-error-codes.py --check-source --backend-root /path/to/backend
```

默认生成和 `--check` 不需要后端仓库或 API Key，只检查审核快照与页面同步，不代表已经核对最新服务端。显式 `--check-source` 通过 AST 比对已登记源码常量和公开返回映射的摘要，不导入或运行后端模块；仅当选定节点的值或语义发生变化时失败，注释和格式变化不影响摘要。它不监控整个后端，也不自动发现新增错误码或确认线上部署版本。

嵌套细码登记三项公开字符串常量，以及已审核的映射、响应投影、专用处理器注册与 DTO 定义。`module_assignment` 选择器只读取指定的顶层赋值节点，用于验证映射字典摘要，不执行字典或表达式。新增分支仍需人工确认适用端点与实际返回；登记常量或通过 AST 校验本身不能证明线上已支持。旧服务缺少 `error` 的兼容性、未覆盖分支的原始行为和客户端停止自动重提，需另外验收。

确认公开返回语义后，用 `--refresh-source --backend-root /path/to/backend` 刷新审核快照并生成页面。代码值来自实际定义，中英文解释与处理建议由维护者审核；当前没有全接口统一枚举，不把内部分类或未验证的值扩成公共清单。维护元数据中的源码路径和符号不得渲染到公开文档。

## MCP 工具目录

`generate-mcp-tool-catalog.mjs` 从 Node.js 工具定义读取工具名和必填参数，维护中文 `mcp/tools.mdx` 与英文 `en/mcp/tools.mdx` 标记区中的工具表。表格列出两个区域和两种连接共有的 15 个业务工具。`upload_file` 和 `prepare_file_upload` 的上传差异在工具页中另行说明，不纳入生成表格。用途说明由文档维护者审核。

默认读取仓库下的 `laiye-adp-mcp-nodejs-v2` 源码。也可指定另一个源码目录或已解包的 npm 包目录。

```bash
node scripts/generate-mcp-tool-catalog.mjs --check
node scripts/generate-mcp-tool-catalog.mjs --check --package-root /path/to/unpacked/package
node scripts/generate-mcp-tool-catalog.mjs --check --source-root /path/to/mcp/source
node scripts/generate-mcp-tool-catalog.mjs --check --hosted-root /path/to/agentic_doc_processor
```

省略 `--check` 会重写两页中的工具表。发布包检查需要 Node.js 20+，源码检查需要 Node.js 22.13+。默认不需要后端仓库，`--package-root` 与 `--source-root` 二选一；两者都可配合可选的 `--hosted-root` 离线执行。

默认校验 Node.js 两个区域的工具名称、区域差异及共同工具的必填参数摘要，并检查中英文表格是否同步。脚本会确认 `parse_document` 接受可选的字符串 `app_id`，`classify_document`、`create_app` 和 `update_app` 接受可选的布尔值 `enable_page_segmentation`，且可单独更新分类应用的页内拆分开关。指定 `--hosted-root` 时也会对 HTTP 版执行这些检查。公开表格保持两个区域共有工具的范围，区域专有工具及参数仍以当前连接的 `tools/list` 为准。一次性抽取使用公开的 `file_url` 与 `fields`，校验同时核对按应用和一次性抽取的输入分支，不把归一化后的 `file.url` 写入公共参数表。

工作流检查覆盖 `list_apps` 和 `get_app` 的 `engine_type=workflow`、`run_workflow` 仅必填 `app_id` 以及可选的 `inputs`、`files` 和 `wait`。脚本还会检查 `get_task` 的两种标识都支持查询工作流，`cancel_task` 不接受工作流。

智能匹配抽取检查覆盖 `extract_document_auto_match` 的文件来源、1～10 个候选应用 ID、顶层开关和页码范围。`list_apps` 和 `get_app` 的 `supports_auto_match_extraction` 仅用于返回结果。`get_task` 的两种标识都支持 `routed_extract`，`cancel_task` 不支持。执行和查询均可返回 `partial_success`。目录检查还会核对页数、分类和抽取分项以及结算字段。离线测试使用中英文规范校验响应示例，分别覆盖异步提交回执、处理中、待结算与实扣结果。

`--hosted-root` 指向包含 `modules/mcp/services/` 的后端仓库根目录。脚本只读其中的 `v2_catalog.zh-CN.json` 和 `v2_input_rules.json`，核对共有业务工具的名称与必填参数摘要、托管上传使用 `prepare_file_upload` 且不含 `upload_file`，以及解析模式枚举与 Node.js 一致。脚本不导入或运行后端模块，不连接 ADP，也不验证所有可选参数、返回值或线上部署状态。托管连接实际开放的工具以当前连接的完整 `tools/list` 为准。

## 可选的 SDK 响应验证

`test-openapi-sdk-python.py` 使用 `openapi-python-client` 生成的客户端，通过本地 MockTransport 检查请求序列化与响应解析，不向 ADP 发送请求。

必须显式提供独立取得的响应样例。缺少文件、空样例集或无接口匹配会失败，不会将零用例报告为通过。

```bash
python scripts/test-openapi-sdk-python.py --generate --fixtures temp/response-fixtures.json --output temp/sdk-runtime-check
```

样例文件为包含 `cases` 数组的 JSON；每项包含 `name`、`method`、`path`、`response`，并可提供 `status_code`、`request_body`、`path_params`。已有样例中的 `operation_id` 仅作附加信息，接口匹配以方法和路径为准。`path` 使用规范中的路径模板。样例应来自独立的响应捕获或服务端测试，不能用待测文档 Schema 自动生成再自行证明正确；匿名合成数据只能作为本地冒烟测试，不能充当生产证据。

`--require-fixtures` 额外要求覆盖当前主规范的全部操作。首次使用 `--generate` 时，请选择新的输出目录，或确保其中对应的 SDK 子目录尚不存在；省略 `--generate` 可检查已有生成目录。脚本不会自动覆盖或修改生成代码。没有匹配样例的规范会列在 `specs_without_matching_fixtures` 中，不算已验证；全部规范都没有匹配时直接失败。

响应样例及报告可能包含敏感数据，只保存在忽略目录或受控的外部目录，不提交 API Key、业务文件、私有响应或临时下载地址。默认 CI 只检查该工具的输入校验，不依赖本地私有样例，也不宣称生产响应已验证。

## 生成免安装阅读版

在文档仓库根目录用 Python 3.11 或更高版本运行以下命令。首次安装依赖后即可断网生成，无需启动 Mintlify，也不依赖之前生成的 ZIP。

```bash
python -m pip install -r scripts/requirements-readable.txt
python scripts/export-readable.py
```

默认在 `output/adp-readable/` 下分别生成中文和英文手册。客户按需接收以下任一格式即可，阅读时无需安装 Python 或 Node.js。

| 格式 | 使用方式 |
| --- | --- |
| HTML | 用浏览器双击打开单个文件。左侧按标题筛选，按 Ctrl+F 或 ⌘F 搜索全文。禁用脚本后仍可阅读和跳转。 |
| DOCX | 用 Word 打开，点击章节目录或使用导航窗格查找主题。图片和表格包含在文档中。 |
| Markdown ZIP | 完整解压并打开 `README.md`，保留相邻目录以便加载图片和跳转到其他页面。 |

只生成中文 HTML 和 Word 时，可运行 `python scripts/export-readable.py --lang cn --formats html docx`。英文使用 `--lang en`，Markdown 使用 `--formats md`。用 `--output` 指定其他输出目录。

转换沿用现有离线包的页面清单，将选项卡和字段选择器展开为正文。API 页面从公开规范补充参数、主要响应字段及示例，字段表最多展开三层，请求和响应各选取一条已有示例。完整主规范随 Markdown 包提供，也可在 HTML 的版本策略页下载。外部指南保留在线入口，调用 API 和访问外部网站仍需连通目标服务。

## 自动发布离线文档

每次推送到 `main` 后，GitHub Actions 的 **Publish offline documentation** 会生成并检查中英文各三份文件。如果需要重新生成，在 Actions 中选择该工作流，点击 **Run workflow** 并选择 `main`。其他分支不会发布。工作流使用仓库自带的 `GITHUB_TOKEN`，需要 `contents: write` 权限。

每次发布创建一条带有北京时间的 GitHub Release，标签格式为 `offline-<run_id>-<run_attempt>`。如果构建期间 `main` 已有新提交，旧任务会跳过发布。生成或校验失败时，原下载链接仍指向上次成功发布的版本。可修复后重新运行，不需要手动提交压缩包、更新日期或修改文件大小。

`guide/offline.mdx` 和 `en/guide/offline.mdx` 使用固定的 `releases/latest/download/<文件名>` 链接。请将本仓库的 Latest 保留给离线文档，发布其他类型的 Release 时关闭 **Set as the latest release**。首次部署后，检查最新 Release 的 6 个附件及两页下载链接。

本地复现构建和校验时，安装上面的 Python 依赖后运行以下命令。

```bash
python scripts/export-readable.py --prepare-downloads
python scripts/check-offline-downloads.py
```

脚本在独立临时目录中处理导航页、正文链接到的页面及其依赖，跳过下载页。它只把本次生成的指定文件打包到 `downloads/`，不会遍历输出目录。中文使用 `adp-docs-zh-cn` 前缀，英文使用 `adp-docs-en` 前缀。每种语言提供 `-html.zip`（内含一个网页）、`.docx` 和 `-markdown.zip`。旧的 `export-offline.py` 只供本地调试，产物保存在 `output/mintlify-local/`。

校验脚本核对页面链接、文档数量、文件完整性和六份文件的更新时间。修改转换逻辑时，另行断网检查 HTML 的目录和图片、Word 的章节跳转和 Markdown 的相对链接。修改页面描述后重新运行 `python scripts/generate-agent-guide.py`。

## 文档构建

安装 Mintlify CLI 后运行：

```bash
mint validate
mint broken-links
```

仓库内 `internal/`、`temp/` 为本机诊断与生成产物，不属于可分发脚本或公开文档。
