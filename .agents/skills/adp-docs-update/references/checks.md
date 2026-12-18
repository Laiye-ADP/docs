# 验证与交付清单

在包含 `docs.json` 的仓库根目录执行。以 `scripts/README.md` 和当前 CI 为准，使用项目已有环境，缺少依赖时可在独立虚拟环境中运行 `python -m pip install -r scripts/requirements-docs.txt`。

## 先核对改动范围

- [ ] **模板变更**。新增抽取或工作流模板可从「指南 → 功能全览」找到，相关概览顺序一致。API 目录没有新增同名模板页。指南链接指向已有操作。
- [ ] **已有入口**。检查 `guide/introduction.mdx` 的快速开始、`guide/extraction.mdx` 或 `guide/workflows.mdx` 的概览。若原抽取接口页列出了相关指南，检查“功能与配置指南”链接。需要补入口时只加链接，不在接口页展开模板介绍。
- [ ] **接口变更**。每个新增接口页能对应到真实的方法和路径。原接口改动已覆盖相应的规范、请求体、返回示例和受影响的同步或异步操作。
- [ ] **中英文**。核对 `docs.json` 两个语言分支、同名页面、站内链接、字段键、请求路径及默认值。正文不泄露客户、账号或内部信息。
- [ ] **模板索引**。若本次包含可直接调用的预置模板清单变更，检查 `api-reference/template-market.mdx` 及英文页。模板名链接到指南，模板类型正确，`<code>` 展示值和 `data-copy-app-id` 完全一致。缺少正式 ID 时先报告，避免填入猜测值。

## 处理生成内容

先确认相关文件是否有同事未提交的修改。只执行本次需要的生成步骤，执行后检查差异。生成文件中有冲突时先保留既有修改并定位来源。

| 改动 | 操作 |
| --- | --- |
| 创建应用共用请求结构 | 修改中英文源规范，再运行 `python scripts/generate-creation-schemas.py`，核对抽取和分类各自的请求分支 |
| 错误码清单或示例 | 按 `scripts/README.md` 更新已审核的数据和示例源，运行 `python scripts/generate-error-codes.py` 和对应的 `--check` |
| MCP 工具 | 核对工具定义，按脚本说明指定对应包或源码，运行 `node scripts/generate-mcp-tool-catalog.mjs --check`。需要更新时使用相同来源去掉 `--check` 生成，再复查 |
| 导航、标题、摘要、公开规范、Agent 示例 | 最后运行 `python scripts/generate-agent-guide.py`，核对 `llms.txt`、`api-reference/agent-guide.md` 和 `en/api-reference/agent-guide.md`，不要手改生成内容 |

## 运行检查

```bash
git status --short
git diff --check
python scripts/generate-agent-guide.py --check
python scripts/validate-docs-contract.py
python scripts/test-docs-contract.py -q
mint validate
mint broken-links
```

涉及错误码或 SDK 时分别补跑 `python scripts/generate-error-codes.py --check`、`python scripts/test-sdk-probe-inputs.py -q`。核对新增文件和已暂存的差异，区分本次引入和原有的问题。缺少依赖或检查未运行时如实说明。

## 从读者入口走一遍

复用本项目已有的本地预览。没有启动时在项目根目录运行 `mint dev`，通常使用 `http://localhost:3000`。按实际服务地址核对以下项目。

1. 从左侧目录打开页面，确认前后顺序、标题、右侧目录、表格和中英文切换。多模式逐个切换，查看字段差异。
2. 点击指南底部的接口链接，在接口页核对实际显示的请求方法、路径、请求示例、返回示例及参数。检查调试弹窗里的字段和说明，避免正文更新后弹窗仍显示旧值。无需发送真实业务请求。
3. 若涉及模板市场，点击模板名和复制图标，核对目标页面及复制值。若涉及 SDK、MCP 或 CLI，核对命令、参数和工具示例。
4. 在交付说明里给出预览入口、验证结果和仍需确认的事项。只在本次要求更新离线包时，按 `scripts/README.md` 使用 `python scripts/export-offline.py`。
