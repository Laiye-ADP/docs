# API 文档写法与实例

## 先判断是否应新增页面

在 `docs.json`、现有接口页的 `openapi` 和公开规范的 `paths` 中，按 HTTP 方法和实际路径查找。先确认这次是否增加了对外可调用的操作。

| 研发变更 | 文档动作 |
| --- | --- |
| 新增海运提单或合同模板，仍向同一抽取接口传 `app_id` | 在指南新增模板页，链接统一抽取接口。API 导航不动 |
| 新增工作流模板，仍向运行接口传 `application_id` | 在指南新增工作流页，链接已有运行及查询接口 |
| 海外发票新增模式或预定义字段，请求与通用响应结构不变 | 更新海外发票指南的模式、字段和适用范围 |
| 已有接口新增可选参数、必填条件、状态或响应结构 | 更新原接口的规范、示例和读取说明。若涉及用户配置，同步指南 |
| 新增对外的独立操作，例如单独执行发票验真 | 增加对应接口页和导航，链接关联指南。新增同步、异步、查询操作时按实际提供的操作分别成页 |

## 新接口如何落到仓库

1. **确定接口定义**。找到所属的中英文 YAML，核实方法、路径、鉴权、请求格式、参数、响应和错误。核对 `$ref`、`allOf`、`oneOf` 等组合后的实际约束，检查公共模型修改会影响哪些接口。以正式契约确定 GET 或 POST。
2. **绑定页面**。在对应功能目录下新增中英文 MDX。`openapi` 填写该语言的规范路径、HTTP 方法、接口路径。沿用同级页面的标题和文件名风格，例如“文档抽取（同步）”“文档抽取（异步）”“查询抽取结果”。新增接口才在 `docs.json` 的两个语言分支添加对应入口。
3. **写清调用过程**。一两句写明输入、动作、输出。链接鉴权、获取应用 ID、文件上传等真实前提。用一份最小请求说明必传内容、参数位置和取值来源。参数类型、枚举、默认值、条件必填、互斥关系与生效范围优先写在 OpenAPI 中，确保调试弹窗也能看到。
4. **给出返回示例并教读者取值**。展示与请求对应的脱敏或合成响应，标明删节。说明怎样判断成功、从哪条路径取结果、失败后如何处理。异步操作还要写明任务 ID 路径、查询接口、终态和异常。共用错误链接到 `/api-reference/error-codes`。
5. **核对读者入口**。按需在 `api-reference/choose-api.mdx` 链接真实操作页。关联指南也链接操作页。接口页需要解释业务选型时，直接链接指南中的相应章节。

## 写作样例取自文档抽取（同步）

以下内容示范已有接口该如何写。新增送货单等模板时复用该页。示例中的字段和状态仅适用于此处展示的响应分支。

**页面绑定**。现有页面位于 `api-reference/adp-api/document-extraction/extract-document.mdx`。英文页面的规范路径为 `/en/api-reference/adp-api.yaml`。

```mdx
---
title: "文档抽取（同步）"
sidebarTitle: "文档抽取（同步）"
openapi: "/api-reference/adp-api.yaml POST /open/agentic_doc_processor/{tenant_name}/v1/app/doc/extract"
description: "使用一个指定应用同步抽取文档字段。"
---

向接口提交一份文件和抽取应用 ID，在本次请求中获取抽取结果。
调用前请[获取应用 ID](/guide/get-application-id)，并准备符合[文件要求](/guide/file-limits)的文件。
```

**最小请求体**。将 `YOUR_APP_ID` 替换为可用的送货单抽取应用 ID，将示例 URL 替换为 ADP 可访问的文件地址。请求头按“API 认证”配置，站内链接写作 `[API 认证](/products/adp-api)`。

```json
{
  "app_id": "YOUR_APP_ID",
  "file_url": "https://files.example.com/delivery-note.pdf"
}
```

**调用示例**。将替换后的请求体保存为 `request.json`，在本地设置环境变量 `ADP_API_KEY`。下面的 Bash 示例使用中国区服务。全球区账号应使用对应的全球区地址和凭证。

```bash
curl --request POST 'https://adp.laiye.com/open/agentic_doc_processor/laiye/v1/app/doc/extract' \
  --header "X-API-KEY: $ADP_API_KEY" \
  --header 'Content-Type: application/json' \
  --data-binary @request.json
```

**成功响应节选**。以下示例使用虚构单号，仅展示读取普通字段的相关内容。

```json
{
  "code": "success",
  "message": "",
  "data": {
    "status": 4,
    "extraction_result": [
      {
        "field_key": "delivery_note_number",
        "field_name": "送货单号",
        "field_values": [{ "field_value": "DN-001" }]
      }
    ]
  }
}
```

**如何读取**。先核对 HTTP 状态、顶层 `code` 和 `data.status`。示例中 `code` 为 `success` 且 `data.status` 为 `4`，表示处理成功。在 `data.extraction_result` 中按 `field_key` 找到 `delivery_note_number`，再读取 `field_values` 中的 `field_value`，本例得到 `DN-001`。不要依赖数组位置或中文显示名称。需读取表格时核实对应的 `table_values` 结构。

## 合并前常见核对点

- 单应用抽取、智能匹配抽取、运行工作流分别使用 `app_id`、`app_ids`、`application_id`。模板标识、应用 ID 和任务 ID 各有用途，按实际接口传递。
- 同名参数在不同接口的层级可能不同。例如单应用抽取的 `enable_highlight` 在请求体顶层，智能匹配抽取的该开关位于 `model_params`。按各自规范检查，不能整段复制。
- 提交异步任务成功只表示已受理。把创建返回的标识传给查询接口，再根据该接口状态判断是否完成。工作流与抽取各自定义状态，不能共用一张状态表。
- 只复用示例的结构。发布前确认调试面板、示例、参数文案和真实契约一致。未发布的内部地址、测试凭证或真实客户文件不进入示例。
