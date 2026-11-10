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
const backendArg = args.indexOf('--backend-root');
const packageArg = args.indexOf('--package-root');
const sourceArg = args.indexOf('--source-root');
if (packageArg >= 0 && sourceArg >= 0) throw new Error('Select --package-root or --source-root, not both');
const allowed = new Set(['--check', '--backend-root', '--package-root', '--source-root']);
for (let i = 0; i < args.length; i++) {
  if (!allowed.has(args[i])) throw new Error(`Unknown argument: ${args[i]}`);
  if (args[i] !== '--check') {
    if (!args[i + 1] || args[i + 1].startsWith('--')) throw new Error(`${args[i]} requires a directory`);
    i++;
  }
}

// Load authoritative .ts definitions into memory, including composed operations.
// Importing dist alone could silently use a stale build. No build files are written.
const modules = new Map();
async function sourceModule(file) {
  if (modules.has(file)) return modules.get(file);
  if (!nodeModule.stripTypeScriptTypes) throw new Error('Source checks require Node.js 22.13+, or use --package-root with an unpacked npm package');
  let source = nodeModule.stripTypeScriptTypes(await readFile(file, 'utf8'));
  const imports = [...source.matchAll(/\bfrom\s+(["'])(\.\/[^"']+\.js)\1/g)];
  for (const item of imports) {
    const target = resolve(dirname(file), item[2].replace(/\.js$/, '.ts'));
    source = source.replace(item[0], `from ${JSON.stringify(await sourceModule(target))}`);
  }
  const url = `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
  modules.set(file, url);
  return url;
}
const definitionRoot = packageArg >= 0 ? resolve(args[packageArg + 1])
  : sourceArg >= 0 ? resolve(args[sourceArg + 1]) : resolve(root, 'laiye-adp-mcp-nodejs');
const metadata = JSON.parse(await readFile(resolve(definitionRoot, 'package.json'), 'utf8'));
if (metadata.name !== '@laiye-adp/mcp') throw new Error(`Unexpected MCP package: ${metadata.name}`);
const entry = packageArg >= 0 ? pathToFileURL(resolve(definitionRoot, 'dist/operations.js')).href
  : await sourceModule(resolve(definitionRoot, 'src/operations.ts'));
const { operations } = await import(entry);
const names = operations.map(tool => tool.name);
if (new Set(names).size !== names.length) throw new Error('Duplicate Node MCP tool names');

function requiredInput(schema, lang) {
  const required = [...(schema.required ?? [])].map(value => `\`${value}\``);
  if (schema.oneOf?.every(option => Array.isArray(option.required))) {
    required.push(schema.oneOf.map(option => option.required.map(value => `\`${value}\``).join(' + '))
      .join(lang === 'zh' ? ' 或 ' : ' or '));
  }
  return required.join(', ') || (lang === 'zh' ? '无' : 'None');
}

const markerStart = '{/* mcp-tool-catalog:start */}';
const markerEnd = '{/* mcp-tool-catalog:end */}';
let stale = false;
for (const [lang, page] of [['zh', 'products/adp-mcp.mdx'], ['en', 'en/products/adp-mcp.mdx']]) {
  const path = resolve(root, page);
  const content = await readFile(path, 'utf8');
  const begin = content.indexOf(markerStart);
  const end = content.indexOf(markerEnd);
  if (begin < 0 || end < begin) throw new Error(`Missing catalog markers: ${page}`);
  const header = lang === 'zh'
    ? `Node.js（\`${metadata.name}@${metadata.version}\`）工具数：**${operations.length}**。必填项为工具定义中的顶层要求；条件约束和可选参数请以客户端工具 Schema 为准。\n\n| 工具名 | 必填输入 |\n| --- | --- |`
    : `Node.js (\`${metadata.name}@${metadata.version}\`) tool count: **${operations.length}**. Required inputs below are top-level requirements; use the client's tool schema for conditional constraints and optional parameters.\n\n| Tool | Required input |\n| --- | --- |`;
  const rows = [...operations].sort((a, b) => a.name.localeCompare(b.name, 'en'))
    .map(tool => `| \`${tool.name}\` | ${requiredInput(tool.inputSchema, lang)} |`).join('\n');
  const updated = content.slice(0, begin) + markerStart + '\n\n' + header + '\n' + rows + '\n\n' + content.slice(end);
  if (updated !== content) {
    stale = true;
    if (!check) await writeFile(path, updated);
    else console.error(`Stale MCP catalog: ${page}`);
  }
}

if (backendArg >= 0) {
  // Optional cross-check against a sibling backend checkout. These are static
  // advertised names, not a guarantee of an account's dynamic tools/list.
  const services = resolve(args[backendArg + 1], 'server/agentic_doc_processor/modules/mcp/services');
  const api = resolve(services, '../api/mcp_endpoint.py');
  const registry = await readFile(resolve(services, 'tool_registry_service.py'), 'utf8');
  const map = registry.match(/OOTB_TOOL_NAME_MAP\s*=\s*\{([\s\S]*?)\n\}/)?.[1];
  if (!map) throw new Error('Cannot locate backend OOTB tool map');
  const hosted = new Set([...map.matchAll(/:\s*"([a-z_]+)"/g)].map(item => item[1]));
  for (const item of (await readFile(api, 'utf8')).matchAll(/\bname="([a-z_]+)"/g)) hosted.add(item[1]);
  const document = await readFile(resolve(services, 'document_task_tools.py'), 'utf8');
  const descriptions = document.match(/\n    descriptions = \{([\s\S]*?)\n    \}/)?.[1];
  if (!descriptions) throw new Error('Cannot locate backend document tool definitions');
  for (const item of descriptions.matchAll(/"([a-z_]+)":\s*\(/g)) hosted.add(item[1]);
  const workflow = await readFile(resolve(services, 'workflow_tool_service.py'), 'utf8');
  const workflowNames = workflow.match(/WORKFLOW_TOOL_NAMES\s*=\s*frozenset\(\{([\s\S]*?)\}\)/)?.[1];
  if (!workflowNames) throw new Error('Cannot locate backend workflow tool names');
  for (const item of workflowNames.matchAll(/"([a-z_]+)"/g)) hosted.add(item[1]);
  const application = await readFile(resolve(services, 'application_tools.py'), 'utf8');
  const createName = application.match(/CREATE_HIGH_SPEED_EXTRACT_APP\s*=\s*"([a-z_]+)"/)?.[1];
  if (!createName) throw new Error('Cannot locate backend application creation tool');
  hosted.add(createName);
  const documented = new Set(names.filter(name => name !== 'upload_temporary_file'));
  documented.add('prepare_file_upload');
  documented.add('create_high_speed_extract_app');
  const missing = [...hosted].filter(name => !documented.has(name));
  const removed = [...documented].filter(name => !hosted.has(name));
  if (missing.length || removed.length) {
    throw new Error(`Hosted catalog mismatch: undocumented=${missing.join(',')} not-advertised=${removed.join(',')}`);
  }
  console.log(`Hosted static catalog verified: ${hosted.size} names; account-discovered application tools are dynamic.`);
}
if (check && stale) process.exitCode = 1;
else console.log(`Node.js catalog ${check ? 'verified' : 'generated'}: ${metadata.name}@${metadata.version}, ${operations.length} tools in both languages (${packageArg >= 0 ? 'published package dist' : 'source definitions'}).`);
