# Laiye ADP 文档

## 新增功能时如何更新文档

**先看这次有没有新增接口。** 新功能在「指南 → 功能全览」介绍。只有新增接口才在「API 文档」新建接口页。

| 本次变更 | 应该更新哪里 |
| --- | --- |
| 新增海运提单、合同等抽取模板 | 每个模板在「指南 → 功能全览 → 文档抽取」单独成页，介绍模式、字段和支持的参数。调用时复用文档抽取接口，传入对应的 `app_id` |
| 新增工作流模板 | 在「指南 → 功能全览 → 工作流」介绍业务场景、材料、运行步骤和结果，链接现有工作流接口 |
| 新增接口 | 在「API 文档」写调用前提、参数、请求示例、返回示例和结果判断。涉及新功能时补充相应指南 |
| 已有接口的参数或响应变化 | 修改原接口的 OpenAPI 和示例，核对相关指南 |
| SDK、MCP、CLI 有变化 | 按实际影响更新对应模块的接入步骤和使用示例 |

直接写文档可参考[指南写法与实例](.agents/skills/adp-docs-update/references/guide.md)、[接口写法与实例](.agents/skills/adp-docs-update/references/api.md)和[提交前检查清单](.agents/skills/adp-docs-update/references/checks.md)。

使用 Codex 时，在本仓库打开会话，调用 [ADP 文档更新 Skill](.agents/skills/adp-docs-update/SKILL.md)。按实际变更选用下面的示例，附上已确认的字段表、接口定义或脱敏样例。

**新增接口**

```text
$adp-docs-update 请按附件中的 OpenAPI 变更和脱敏请求、响应样例更新文档。
先按 HTTP 方法和路径查重。新增操作写中英文接口页，已有操作更新原页。
写清参数位置和必填条件，给出最小请求、成功返回、结果读取和失败处理。
如果还涉及新功能，在指南补充使用场景，并链接到接口。完成后检查本地预览，先不提交。
```

**新增抽取模板**

```text
$adp-docs-update 新增海运提单抽取模板，复用现有文档抽取接口。
请根据附带的字段清单和参数说明补齐中英文指南、导航和接入链接。
列出待确认项，检查本地预览，先不提交。
```

## Mintlify Starter Kit

Use the starter kit to get your docs deployed and ready to customize.

Click the green **Use this template** button at the top of this repo to copy the Mintlify starter kit. The starter kit contains examples with

- Guide pages
- Navigation
- Customizations
- API reference pages
- Use of popular components

**[Follow the full quickstart guide](https://starter.mintlify.com/quickstart)**

## AI-assisted writing

Set up your AI coding tool to work with Mintlify:

```bash
npx skills add https://mintlify.com/docs
```

This command installs Mintlify's documentation skill for your configured AI tools like Claude Code, Cursor, Windsurf, and others. The skill includes component reference, writing standards, and workflow guidance.

See the [AI tools guides](/ai-tools) for tool-specific setup.

## Development

Install the [Mintlify CLI](https://www.npmjs.com/package/mint) to preview your documentation changes locally. To install, use the following command:

```
npm i -g mint
```

Run the following command at the root of your documentation, where your `docs.json` is located:

```
mint dev
```

View your local preview at `http://localhost:3000`.

## Publishing changes

Install our GitHub app from your [dashboard](https://dashboard.mintlify.com/settings/organization/github-app) to propagate changes from your repo to your deployment. Changes are deployed to production automatically after pushing to the default branch.

## Need help?

### Troubleshooting

- If your dev environment isn't running: Run `mint update` to ensure you have the most recent version of the CLI.
- If a page loads as a 404: Make sure you are running in a folder with a valid `docs.json`.

### Resources
- [Mintlify documentation](https://mintlify.com/docs)
