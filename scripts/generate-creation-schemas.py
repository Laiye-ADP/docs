"""Generate focused creation schemas from the shared API contract."""
from pathlib import Path
from copy import deepcopy
import yaml
ROOT = Path(__file__).resolve().parents[1]
endpoint = '/open/agentic_doc_processor/{tenant_name}/v1/app-manage/create'


def generate(directory, english=False):
    source = yaml.safe_load((directory / 'adp-api.yaml').read_text(encoding='utf-8'))
    high_speed = 'Create a high-speed extraction application (recommended)' if english else '创建【高速版】抽取应用（推荐）'
    standard = 'Create a standard extraction application' if english else '创建【经典版】抽取应用'
    labels = {
        'extraction': (
            'Create an extraction application',
            'Create a high-speed or standard extraction application.',
            'The new extraction application.',
        ) if english else ('创建抽取应用', '创建高速版或经典版抽取应用。', '已创建的抽取应用。'),
        'classification': (
            'Create a classification application',
            'Create a standalone classification application. Set ai_function to 1426.',
            'The new standalone classification application.',
        ) if english else ('创建分类应用', '创建独立分类应用，ai_function 固定为 1426。', '已创建的独立分类应用。'),
    }
    for kind, (summary, description, data_description) in labels.items():
        spec = {k: deepcopy(source[k]) for k in ['openapi', 'info', 'servers'] if k in source}
        operation = deepcopy(source['paths'][endpoint]['post'])
        operation['summary'] = summary
        operation['description'] = description
        body = deepcopy(source['components']['requestBodies']['ExtractionAppCreateRequest'])
        media = body['content']['application/json']
        response = deepcopy(source['components']['responses']['ExtractionAppResponse'])
        result = response['content']['application/json']
        if kind == 'extraction':
            data_model = 'ExtractionAppCreateData'
            result['examples'].pop('classification')
            media['schema'] = {'oneOf': [{'$ref': '#/components/schemas/HighSpeedExtractionAppCreateRequest'}, {'$ref': '#/components/schemas/StandardExtractionAppCreateRequest'}]}
            media['examples'].pop('classificationApp', None)
            media['examples']['highSpeedCustomExtractionApp']['summary'] = high_speed
            media['examples']['standardCustomExtractionApp']['summary'] = standard
        else:
            data_model = 'ClassificationAppResponse'
            result['examples'] = {'classification': result['examples']['classification']}
            media['schema'] = {'$ref': '#/components/schemas/ClassificationAppCreateRequest'}
            media['examples'] = {'classificationApp': media['examples']['classificationApp']}
        # Retain the shared envelope and its nullable data branch, but only the
        # successful payload appropriate for this page.
        result['schema'] = deepcopy(source['components']['schemas']['ExtractionAppResponse'])
        data = next(part['properties']['data'] for part in result['schema']['allOf']
                    if 'data' in part.get('properties', {}))
        data['description'] = data_description
        data['anyOf'] = [branch for branch in data['anyOf']
                         if '$ref' not in branch or branch['$ref'] == f'#/components/schemas/{data_model}']
        operation['requestBody'] = body
        operation['responses']['200'] = response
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
        collect({'$ref': '#/components/schemas/AdpOpenError'})
        schemas = spec['components'].get('schemas', {})
        for name, title in [('HighSpeedExtractionAppCreateRequest', high_speed), ('StandardExtractionAppCreateRequest', standard)]:
            if name in schemas: schemas[name]['title'] = title
        (directory / f'create-{kind}-application.yaml').write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    generate(ROOT / 'api-reference')
    generate(ROOT / 'en/api-reference', english=True)
