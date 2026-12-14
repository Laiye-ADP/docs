"""Generate focused creation schemas from the shared API contract."""
from pathlib import Path
from copy import deepcopy
import re
import yaml
ROOT = Path(__file__).resolve().parents[1]
source = yaml.safe_load((ROOT / 'api-reference/adp-api.yaml').read_text(encoding='utf-8'))
endpoint = '/open/agentic_doc_processor/{tenant_name}/v1/app-manage/create'
for kind in ['extraction', 'classification']:
    spec = {k: deepcopy(source[k]) for k in ['openapi', 'info', 'servers'] if k in source}
    operation = deepcopy(source['paths'][endpoint]['post'])
    operation['summary'] = '创建抽取应用' if kind == 'extraction' else '创建分类应用'
    operation['description'] = '创建高速版或经典版抽取应用。' if kind == 'extraction' else '创建独立分类应用，ai_function 固定为 1426。'
    body = deepcopy(source['components']['requestBodies']['ExtractionAppCreateRequest'])
    media = body['content']['application/json']
    if kind == 'extraction':
        media['schema'] = {'oneOf': [{'$ref': '#/components/schemas/HighSpeedExtractionAppCreateRequest'}, {'$ref': '#/components/schemas/StandardExtractionAppCreateRequest'}]}
        media['examples'].pop('classificationApp', None)
        media['examples']['highSpeedCustomExtractionApp']['summary'] = '创建【高速版】抽取应用（推荐）'
        media['examples']['standardCustomExtractionApp']['summary'] = '创建【经典版】抽取应用'
    else:
        media['schema'] = {'$ref': '#/components/schemas/ClassificationAppCreateRequest'}
        media['examples'] = {'classificationApp': media['examples']['classificationApp']}
    operation['requestBody'] = body
    spec['paths'] = {endpoint: {'post': operation}}
    spec['components'] = {'securitySchemes': deepcopy(source['components']['securitySchemes'])}
    def collect(value):
        if isinstance(value, dict):
            ref = value.get('$ref', '')
            if ref.startswith('#/components/'):
                _, _, group, name = ref.split('/')
                dest = spec['components'].setdefault(group, {})
                if name not in dest:
                    dest[name] = deepcopy(source['components'][group][name])
                    collect(dest[name])
            for child in value.values(): collect(child)
        elif isinstance(value, list):
            for child in value: collect(child)
    collect(operation)
    response = spec['components']['responses']['ExtractionAppResponse']
    response['description'] = '分类应用创建结果。' if kind == 'classification' else '抽取应用结果。'
    examples = response['content']['application/json']['examples']
    examples.pop('created' if kind == 'classification' else 'classificationApp')
    collect({'$ref': '#/components/schemas/AdpOpenError'})
    schemas = spec['components'].get('schemas', {})
    for name, title in [('HighSpeedExtractionAppCreateRequest', '创建【高速版】抽取应用（推荐）'), ('StandardExtractionAppCreateRequest', '创建【经典版】抽取应用')]:
        if name in schemas: schemas[name]['title'] = title
    (ROOT / f'api-reference/create-{kind}-application.yaml').write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding='utf-8')
