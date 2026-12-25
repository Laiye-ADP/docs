#!/usr/bin/env node
// Documentation generation only. Never starts an MCP server or calls ADP APIs.
// Published-package checks require Node.js 20+; source checks require 22.13+.
import { readFile, writeFile } from 'node:fs/promises';
import * as nodeModule from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const check = args.includes('--check');
const packageArg = args.indexOf('--package-root');
const sourceArg = args.indexOf('--source-root');
const hostedArg = args.indexOf('--hosted-root');
if (packageArg >= 0 && sourceArg >= 0) throw new Error('Select --package-root or --source-root, not both');
const allowed = new Set(['--check', '--package-root', '--source-root', '--hosted-root']);
const seen = new Set();
for (let i = 0; i < args.length; i++) {
  if (!allowed.has(args[i])) throw new Error(`Unknown argument: ${args[i]}`);
  if (seen.has(args[i])) throw new Error(`Duplicate argument: ${args[i]}`);
  seen.add(args[i]);
  if (args[i] !== '--check') {
    if (!args[i + 1] || args[i + 1].startsWith('--')) throw new Error(`${args[i]} requires a directory`);
    i++;
  }
}

const definitionRoot = packageArg >= 0 ? resolve(args[packageArg + 1])
  : sourceArg >= 0 ? resolve(args[sourceArg + 1]) : resolve(root, 'laiye-adp-mcp-nodejs-v2');
const metadata = JSON.parse(await readFile(resolve(definitionRoot, 'package.json'), 'utf8'));
if (metadata.name !== '@laiye-adp/mcp') throw new Error(`Unexpected MCP package: ${metadata.name}`);
const entry = resolve(definitionRoot, packageArg >= 0 ? 'dist/tools.js' : 'src/tools.ts');

// The package loads the shared JSON catalog and applies its regional filters before exporting tools.
// Evaluate only those declarations so an unpacked npm package needs no runtime dependencies.
let source = await readFile(entry, 'utf8');
// The bundled package may re-export tools from a sibling chunk.
const chunk = packageArg >= 0 && /^import\s*\{[^}]*\btools\b[^}]*\}\s*from\s*["']\.\/(chunk-[\w-]+\.js)["']/m.exec(source);
if (chunk) source = await readFile(resolve(dirname(entry), chunk[1]), 'utf8');
const start = source.search(/^(?:const|var) cnCatalog\b/m);
const exported = /^(?:export const|var) tools\s*=\s*\{[^}]*\};/m.exec(source);
if (start < 0 || !exported || exported.index < start) {
  throw new Error(`No v2 JSON catalog export in ${entry}`);
}
let declarations = source.slice(start, exported.index + exported[0].length)
  .replace(/^var tools\s*=/m, 'export const tools =');
if (packageArg < 0) {
  if (!nodeModule.stripTypeScriptTypes) throw new Error('Source checks require Node.js 22.13+, or use --package-root with an unpacked npm package');
  declarations = nodeModule.stripTypeScriptTypes(declarations);
}
const moduleSource = "import { readFileSync } from 'node:fs';\n"
  + declarations.replaceAll('import.meta.url', JSON.stringify(pathToFileURL(entry).href));
const { tools } = await import(`data:text/javascript;base64,${Buffer.from(moduleSource).toString('base64')}`);
const rules = JSON.parse(await readFile(resolve(definitionRoot, 'catalog/input-rules.json'), 'utf8'));
const descriptions = {
  get_adp_guide: ['当前对话首次使用 ADP 时，查阅指南选择全文解析、字段抽取、文档分类或复用应用。还可了解支持的文件格式、批量任务的同步与异步处理、并发与限流、积分使用和反馈提交方式。', 'Consult the guide when first using ADP in a conversation to choose full-text parsing, field extraction, classification, or a reusable app. It also covers supported formats, synchronous and asynchronous processing, concurrency and rate limits, credits, and feedback.'],
  parse_document: ['读取正文、表格和页面结构。可传 `app_id` 复用解析应用配置，显式选项仅覆盖本次调用。', 'Read text, tables, and page structure. Pass an optional `app_id` to reuse a parsing app’s settings. Explicit options override them for this call.'],
  extract_document: ['按已有抽取应用的规则或本次指定的字段，从一份文件提取业务数据。', 'Extract business data from one file using a saved application or fields specified for this request.'],
  classify_document: ['识别材料类别和原始页码。可用 `enable_page_segmentation` 分别定位同一页上的多张票据。', 'Identify document types and original page numbers. Use `enable_page_segmentation` to locate individual receipts on the same page.'],
  extract_document_auto_match: ['[智能匹配抽取](#智能匹配抽取)根据候选应用的名称和描述为每份材料选择应用，分别抽取字段。结果可用于[核对积分](#核对智能匹配抽取积分)。', '[Routed extraction](#routed-extraction) matches each document to a candidate app by name and description, then extracts its fields. Use the result to [check charges](#check-routed-extraction-charges).'],
  run_workflow: ['用已发布工作流的应用 ID 发起一次新运行。按工作流要求提供 `inputs` 和 `files`。同步运行结束后可在 `usage` 中[核对工作流积分](#核对工作流积分)。', 'Start a new run with the app ID of a published workflow. Provide `inputs` and `files` as required. When a synchronous run ends, use `usage` to [check workflow charges](#check-workflow-charges).'],
  create_app: ['通过 `engine_type=extract`（默认）保存抽取字段，或通过 `engine_type=classify` 保存分类类别和页内拆分设置，返回应用 ID。', 'Save extraction fields with `engine_type=extract` (default) or classification categories and in-page splitting settings with `engine_type=classify`. Returns the app ID.'],
  update_app: ['修改自定义抽取应用的名称、说明或字段，或设置分类应用的页内拆分开关。', 'Edit a custom extraction app’s name, description, or fields, or change a classification app’s in-page splitting setting.'],
  delete_app: ['用实例 ID [删除应用](/api-reference/adp-api/application-management/delete-extraction-application)及其关联配置和数据。不能使用 `ootb_` 开头的模板标识。删除后无法恢复。', 'Use the instance ID to [delete an application](/en/api-reference/adp-api/application-management/delete-extraction-application) and its associated configuration and data. Template IDs starting with `ootb_` cannot be used for deletion. This action cannot be undone.'],
  list_apps: ['默认列出解析、抽取和分类应用。传 `engine_type=workflow` 查找已发布工作流的 `app_id`。', 'List parsing, extraction, and classification apps by default. Set `engine_type=workflow` to find the `app_id` of a published workflow.'],
  get_app: ['按应用 ID 核对解析模式、抽取字段等可见配置。查看工作流详情时加上 `engine_type=workflow`。', 'Check settings such as the parsing mode or extraction fields by app ID. Include `engine_type=workflow` to view workflow details.'],
  get_task: ['查询文档任务或工作流运行的状态和可用结果。用原 `task_ref` 查询智能匹配抽取或工作流的积分结算情况。', 'Get the status and available results of a document task or workflow run. Use the original `task_ref` to check settlement for routed extraction or a workflow run.'],
  cancel_task: ['取消尚未被领取的排队解析、单应用抽取或分类任务。', 'Cancel an unclaimed, queued task for parsing, single-app extraction, or classification.'],
  get_credits: ['查询当前授权账号的积分情况、账号类型和支持的并发数，积分情况包括总积分、已用积分、已过期积分和剩余积分。要查某次文档处理的用量，读取任务结果中的 `usage`，异步任务可用 `get_task` 续查。', 'Query total, used, expired, and remaining credits for the currently authorized account. Use it to answer how many credits remain. For the usage of a specific document request, read `usage` in the task result. Use `get_task` to check an asynchronous task again.'],
  submit_user_feedback: ['当用户明确要求或同意向 ADP 提交使用问题、功能需求或改进建议时调用。提交反馈类型、问题摘要和相关业务背景，返回提交状态及接口提供的反馈编号。HTTP 连接接收文字反馈。STDIO 连接仅在用户明确授权后附带指定的运行日志、抽取配置或运行文件，并可在摘要中写入用于跟进的联系方式。', 'Submit an ADP issue, feature request, or improvement suggestion when the user explicitly asks or agrees to do so. Include the feedback type, summary, and relevant business context. Returns the submission status and any feedback ID provided by the service. The hosted tool accepts text. The Node.js tool attaches specified run logs, extraction configuration, or files only with explicit user authorization. Follow-up contact details can be included in the summary.'],
};

function requiredInput(schema, lang, name, inputRules = rules) {
  const properties = schema.properties ?? {};
  const required = schema.required ?? [];
  const alternatives = inputRules[name]?.oneOf ?? inputRules[name]?.anyOf ?? [];
  const groups = alternatives.map(option => option.required);
  const joinFields = (fields, constraints = {}) => fields.map(key => {
    if (!Object.hasOwn(properties, key)) throw new Error(`Unknown advertised input: ${name}.${key}`);
    if (constraints[key]?.const !== undefined) return `\`${key}=${constraints[key].const}\``;
    return `\`${key}\``;
  }).join(' + ');
  const or = lang === 'zh' ? ' 或 ' : ' or ';
  const choose = groups => groups.map(fields => joinFields(fields)).join(or);
  if (['parse_document', 'extract_document', 'classify_document', 'extract_document_auto_match'].includes(name)
      && (!Object.hasOwn(properties, 'file_url') || Object.hasOwn(properties, 'file_base64') || Object.hasOwn(properties, 'files')
          || (name !== 'extract_document' && !required.includes('file_url')))) {
    throw new Error(`Document tools require one file_url: ${name}`);
  }
  if (name === 'parse_document' && (properties.app_id?.type !== 'string' || required.includes('app_id'))) {
    throw new Error('Parsing must accept an optional app_id');
  }
  if (name === 'extract_document') {
    // The public file_url is normalized into file.url for one-off extraction.
    // Check both branches while keeping the public input shape in the table.
    const branches = groups.map(fields => [...fields].sort().join(',')).sort();
    if (required.length || JSON.stringify(branches) !== JSON.stringify(['app_id,file_url', 'fields,file'].sort())
        || !(inputRules[name]?.properties?.file?.required ?? []).includes('url')) {
      throw new Error('Extraction requires app_id or fields, with one document source');
    }
    return `(${choose([['app_id'], ['fields']])}) + ${joinFields(['file_url'])}`;
  }
  if (name === 'classify_document' && !required.includes('app_id')) {
    throw new Error('Classification requires app_id and file_url');
  }
  if (name === 'extract_document_auto_match') {
    const ids = properties.app_ids;
    const switches = ['enable_page_segmentation', 'enable_highlight', 'enable_confidence', 'enable_field_value_translation'];
    if ([...required].sort().join(',') !== 'app_ids,file_url' || groups.length
        || ids?.type !== 'array' || ids.items?.type !== 'string' || ids.minItems !== 1 || ids.maxItems !== 10
        || ids.uniqueItems !== true || 'app_id' in properties || 'model_params' in properties
        || properties.file_url?.type !== 'string' || properties.file_name?.type !== 'string'
        || properties.pages?.minItems !== 1 || properties.pages?.maxItems !== 260
        || properties.pages.uniqueItems !== true || properties.pages.items?.type !== 'integer'
        || properties.pages.items.minimum !== 1 || properties.enable_page_segmentation?.default !== false
        || properties.context?.type !== 'string' || properties.llm_model?.type !== 'string'
        || switches.some(key => properties[key]?.type !== 'boolean')
        || properties.wait?.type !== 'boolean' || properties.wait.default !== true
        || properties.wait_timeout_seconds?.type !== 'integer') {
      throw new Error('Routed extraction requires file_url and 1–10 distinct app_ids, with optional top-level settings');
    }
    return joinFields(['app_ids', 'file_url']);
  }
  if (name === 'run_workflow') {
    const file = properties.files?.items;
    if (required.length !== 1 || required[0] !== 'app_id' || groups.length
        || properties.app_id?.type !== 'string' || properties.inputs?.type !== 'object'
        || properties.files?.type !== 'array' || file?.properties?.url?.type !== 'string'
        || file.required?.length !== 1 || file.required[0] !== 'url'
        || properties.wait?.type !== 'boolean' || properties.wait.default !== true
        || properties.wait_timeout_seconds?.type !== 'integer' || Object.keys(properties).length !== 5) {
      throw new Error('run_workflow requires app_id and accepts optional inputs, files, wait and wait_timeout_seconds');
    }
  }
  if (['list_apps', 'get_app'].includes(name) && !properties.engine_type?.enum?.includes('workflow')) {
    throw new Error(`${name} must support engine_type=workflow`);
  }
  if (['get_task', 'cancel_task'].includes(name)) {
    for (const type of [properties.task_type, properties.task_ref?.properties?.kind]) {
      for (const kind of ['workflow', 'routed_extract']) {
        if (type?.enum?.includes(kind) !== (name === 'get_task')) {
          throw new Error(`Unexpected ${kind} task type support in ${name}`);
        }
      }
    }
  }
  if (['classify_document', 'create_app', 'update_app'].includes(name)
      && (properties.enable_page_segmentation?.type !== 'boolean' || required.includes('enable_page_segmentation'))) {
    throw new Error(`${name} must accept an optional boolean enable_page_segmentation`);
  }
  if (name === 'update_app' && !groups.some(fields => fields.length === 1 && fields[0] === 'enable_page_segmentation')) {
    throw new Error('update_app must support changing enable_page_segmentation on its own');
  }
  const parts = required.map(key => joinFields([key]));
  if (groups.length) {
    const choice = alternatives.map(option => joinFields(option.required, option.properties)).join(or);
    parts.push(parts.length ? `(${choice})` : choice);
  }
  return parts.join(' + ') || (lang === 'zh' ? '无' : 'None');
}

function checkCreditSettlement(name, fields) {
  const usage = fields?.usage?.properties;
  if (!['available', 'unavailable'].every(value => fields?.usage_status?.enum?.includes(value))
      || usage?.credits_consumed?.type !== 'number' || usage.billing_breakdown?.type !== 'object'
      || !['settled', 'pending', 'unknown'].every(value => usage.settlement_status?.enum?.includes(value))
      || usage.settled_credits?.type !== 'number') {
    throw new Error(`Missing usage or settlement fields in ${name}`);
  }
  return usage;
}

function checkWorkflowUsage(definitions) {
  for (const name of ['run_workflow', 'get_task']) {
    const fields = definitions.find(tool => tool.name === name)?.outputSchema?.properties;
    const usage = checkCreditSettlement(name, fields);
    const node = usage?.nodes?.items?.properties;
    if (usage.nodes?.type !== 'array' || node?.node_type?.type !== 'string' || node.credits?.type !== 'number') {
      throw new Error(`Missing workflow node charges in ${name}`);
    }
  }
}

function checkRoutedExtraction(definitions) {
  for (const name of ['list_apps', 'get_app']) {
    const tool = definitions.find(item => item.name === name);
    const fields = tool.outputSchema?.properties?.data?.properties;
    const record = name === 'list_apps' ? fields?.list?.items?.properties : fields;
    if (record?.supports_auto_match_extraction?.type !== 'boolean'
        || 'supports_auto_match_extraction' in tool.inputSchema.properties) {
      throw new Error(`${name} must return supports_auto_match_extraction on extraction apps as an output-only boolean`);
    }
  }
  for (const name of ['extract_document_auto_match', 'get_task']) {
    const output = definitions.find(item => item.name === name).outputSchema?.properties;
    if (!output?.status?.enum?.includes('partial_success')) {
      throw new Error(`${name} must preserve partial_success for routed extraction`);
    }
    const usage = checkCreditSettlement(name, output);
    const categories = usage.billing_breakdown.properties;
    if (usage.num_pages?.type !== 'integer' || (name === 'extract_document_auto_match'
        && (!['split_classification', 'extraction'].every(key => categories?.[key]?.type === 'number')
            || 'nodes' in usage))) {
      throw new Error(`Missing or invalid routed extraction charges in ${name}`);
    }
  }
}

// Regional definitions remain fully checked; public pages list common tools only.
const commonNames = new Set(Object.keys(descriptions));
const regionalOnly = { cn: ['verify_invoice'], global: [] };
for (const region of ['cn', 'global']) {
  const expected = new Set([...commonNames, 'upload_file', ...regionalOnly[region]]);
  const names = tools[region].map(({ name }) => name);
  if (names.length !== expected.size || new Set(names).size !== names.length
      || names.some(name => !expected.has(name))) {
    throw new Error(`Unexpected ${region} tool definitions: expected ${expected.size} unique tools`);
  }
  checkWorkflowUsage(tools[region]);
  checkRoutedExtraction(tools[region]);
  const extract = tools[region].find(tool => tool.name === 'extract_document');
  if (Object.hasOwn(extract.inputSchema.properties, 'enable_invoice_verify') !== (region === 'cn')) {
    throw new Error(`Unexpected regional extraction parameters: ${region}`);
  }
}
const operations = tools.cn.filter(({ name }) => commonNames.has(name));
const globalInputs = new Map(tools.global.map(({ name, inputSchema }) => [name, requiredInput(inputSchema, 'en', name)]));
for (const { name, inputSchema } of operations) {
  if (!Object.hasOwn(descriptions, name) || globalInputs.get(name) !== requiredInput(inputSchema, 'en', name)) {
    throw new Error(`Missing public description or inconsistent required inputs: ${name}`);
  }
}

let hostedChecked = false;
if (hostedArg >= 0) {
  const hostedRoot = resolve(args[hostedArg + 1], 'modules/mcp/services');
  const [hostedTools, hostedRules] = await Promise.all([
    readFile(resolve(hostedRoot, 'v2_catalog.zh-CN.json'), 'utf8').then(JSON.parse),
    readFile(resolve(hostedRoot, 'v2_input_rules.json'), 'utf8').then(JSON.parse)
  ]);
  const expected = new Set([...commonNames, 'prepare_file_upload', ...regionalOnly.cn]);
  const names = hostedTools.map(({ name }) => name);
  if (names.length !== expected.size || new Set(names).size !== names.length
      || names.some(name => !expected.has(name))) {
    throw new Error(`Unexpected hosted tool definitions: expected ${expected.size} unique tools, including prepare_file_upload and excluding upload_file`);
  }
  checkWorkflowUsage(hostedTools);
  checkRoutedExtraction(hostedTools);
  const hostedByName = new Map(hostedTools.map(tool => [tool.name, tool]));
  for (const { name, inputSchema } of operations) {
    const hostedSchema = hostedByName.get(name).inputSchema;
    if (requiredInput(hostedSchema, 'en', name, hostedRules) !== requiredInput(inputSchema, 'en', name)) {
      throw new Error(`Inconsistent Node.js and hosted required inputs: ${name}`);
    }
  }
  const nodeModes = tools.cn.find(({ name }) => name === 'parse_document').inputSchema.properties.recognize_mode.enum;
  const hostedModes = hostedByName.get('parse_document').inputSchema.properties.recognize_mode.enum;
  if (JSON.stringify([...nodeModes].sort()) !== JSON.stringify([...hostedModes].sort())) {
    throw new Error('Inconsistent Node.js and hosted parse_document.recognize_mode enums');
  }
  hostedChecked = true;
}

const markerStart = '{/* mcp-tool-catalog:start */}';
const markerEnd = '{/* mcp-tool-catalog:end */}';
let stale = false;
for (const [lang, page] of [['zh', 'mcp/tools.mdx'], ['en', 'en/mcp/tools.mdx']]) {
  const path = resolve(root, page);
  const content = await readFile(path, 'utf8');
  const begin = content.indexOf(markerStart);
  const end = content.indexOf(markerEnd);
  if (begin < 0 || end < begin || content.lastIndexOf(markerStart) !== begin || content.lastIndexOf(markerEnd) !== end) {
    throw new Error(`Expected one ordered pair of catalog markers: ${page}`);
  }
  const header = lang === 'zh'
    ? '| 工具名称 | 必填参数 | 用途 |'
    : '| Tool | Required inputs | Use |';
  const rows = operations.map(({ name, inputSchema }) =>
    `| \`${name}\` | ${requiredInput(inputSchema, lang, name)} | ${descriptions[name][lang === 'zh' ? 0 : 1]} |`);
  const updated = content.slice(0, begin) + [markerStart, '', header, '| --- | --- | --- |', ...rows, '', '']
    .join('\n') + content.slice(end);
  if (updated !== content) {
    stale = true;
    if (!check) await writeFile(path, updated);
    else console.error(`Stale MCP catalog: ${page}`);
  }
}

if (check && stale) process.exitCode = 1;
else console.log(`MCP catalog ${check ? 'verified' : 'generated'}: ${metadata.name}@${metadata.version}, ${operations.length} common business tools in both languages; regional definitions CN=${tools.cn.length}, Global=${tools.global.length} (${packageArg >= 0 ? 'published package dist' : 'source definitions'}); hosted source ${hostedChecked ? 'checked' : 'not checked'}.`);
