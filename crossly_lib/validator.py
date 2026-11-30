"""Automation recipe validator: checks a recipe, or a bundle of recipes, against the published JSON Schema
https://crossly.net/schemas/automation-recipe-v1.json.

A port of crossly-dev/crossly-vscode src/validator.js (itself the crossly-playground validator). The schema is
draft 2020-12 and uses a small set of keywords; this implements exactly those and raises on any keyword it does
not know, so a schema change can never be silently half-checked. tests/test_validator.py checks every verdict
against the jsonschema package (full draft 2020-12).

Each error is a dict {path, message} with a JSON Pointer path. A "did you mean" error also carries
`suggestion` (the closest valid name) and `target`: "key" (rename the property at `path`) or "value"
(replace the string at `path`).
"""
import json

from .jsonparse import JsonSyntaxError, parse_tree, to_value

SCHEMA_URL = 'https://crossly.net/schemas/automation-recipe-v1.json'

ANNOTATIONS = {'$schema', '$id', 'title', 'description', '$comment', 'examples', 'default'}
SUPPORTED = ANNOTATIONS | {
    'type', 'properties', 'required', 'additionalProperties', 'const', 'enum', 'oneOf', 'minLength', 'maxLength',
    'items',
}


def assert_supported_schema(schema, path='#'):
    """Raises ValueError if the schema uses a keyword this validator does not implement."""
    if isinstance(schema, list):
        for i, s in enumerate(schema):
            assert_supported_schema(s, '{}/{}'.format(path, i))
        return
    if not isinstance(schema, dict):
        return
    for k, v in schema.items():
        if k not in SUPPORTED:
            raise ValueError('Unsupported JSON Schema keyword "{}" at {}. The validator needs updating.'.format(k, path))
        if k == 'properties':
            for p, s in v.items():
                assert_supported_schema(s, '{}/properties/{}'.format(path, p))
        elif k == 'oneOf':
            for i, s in enumerate(v):
                assert_supported_schema(s, '{}/oneOf/{}'.format(path, i))
        elif k == 'items' or (k == 'additionalProperties' and isinstance(v, dict)):
            assert_supported_schema(v, '{}/{}'.format(path, k))


def type_of(v):
    if v is None:
        return 'null'
    if isinstance(v, bool):
        return 'boolean'
    if isinstance(v, list):
        return 'array'
    if isinstance(v, dict):
        return 'object'
    if isinstance(v, int):
        return 'integer'
    if isinstance(v, float):
        return 'integer' if v.is_integer() else 'number'
    return 'string'


def _matches_type(value, typ):
    t = type_of(value)
    if typ == 'number':
        return t in ('number', 'integer')
    return t == typ


def deep_equal(a, b):
    ta, tb = type_of(a), type_of(b)
    numeric = ('number', 'integer')
    if ta in numeric and tb in numeric:
        return a == b
    if ta != tb:
        return False
    if ta == 'array':
        return len(a) == len(b) and all(deep_equal(x, y) for x, y in zip(a, b))
    if ta == 'object':
        return set(a) == set(b) and all(deep_equal(a[k], b[k]) for k in a)
    return a == b


def ptr(path, key):
    return '{}/{}'.format(path, str(key).replace('~', '~0').replace('/', '~1'))


def show(v):
    return json.dumps(v, ensure_ascii=False)


def _err(path, message, **extra):
    e = {'path': path, 'message': message}
    e.update(extra)
    return e


def validate(schema, value, path=''):
    """Validate `value` against `schema`. Returns a list of errors (see the module docstring)."""
    errors = []
    if schema is True or schema is None:
        return errors
    if schema is False:
        return [_err(path, 'is not allowed here')]

    if 'type' in schema:
        types = schema['type'] if isinstance(schema['type'], list) else [schema['type']]
        if not any(_matches_type(value, t) for t in types):
            return [_err(path, 'must be {}, got {}'.format(' or '.join(types), type_of(value)))]
    if 'const' in schema and not deep_equal(value, schema['const']):
        errors.append(_err(path, 'must be {}'.format(show(schema['const']))))
    if 'enum' in schema and not any(deep_equal(value, e) for e in schema['enum']):
        errors.append(_err(path, 'must be one of {}'.format(', '.join(show(e) for e in schema['enum']))))
    if isinstance(value, str):
        if 'minLength' in schema and len(value) < schema['minLength']:
            n = schema['minLength']
            errors.append(_err(path, 'must be at least {} character{}'.format(n, '' if n == 1 else 's')))
        if 'maxLength' in schema and len(value) > schema['maxLength']:
            errors.append(_err(path, 'must be at most {} characters'.format(schema['maxLength'])))
    if isinstance(value, dict):
        for req in schema.get('required', []):
            if req not in value:
                errors.append(_err(path, 'is missing required property "{}"'.format(req)))
        props = schema.get('properties', {})
        additional = schema.get('additionalProperties')
        for k, v in value.items():
            if k in props:
                errors.extend(validate(props[k], v, ptr(path, k)))
            elif additional is False:
                known = list(props)
                near = closest(k, known)
                if near:
                    errors.append(_err(ptr(path, k), 'is not an allowed property (did you mean "{}"?)'.format(near),
                                       suggestion=near, target='key'))
                elif known:
                    errors.append(_err(ptr(path, k), 'is not an allowed property (allowed: {})'.format(', '.join(known))))
                else:
                    errors.append(_err(ptr(path, k), 'is not an allowed property'))
            elif isinstance(additional, dict):
                errors.extend(validate(additional, v, ptr(path, k)))
    if isinstance(value, list) and 'items' in schema:
        for i, item in enumerate(value):
            errors.extend(validate(schema['items'], item, ptr(path, i)))
    if 'oneOf' in schema:
        errors.extend(_validate_one_of(schema['oneOf'], value, path))
    return errors


def _branch_tag(branch):
    t = branch.get('properties', {}).get('type', {}) if isinstance(branch, dict) else {}
    return t.get('const') if isinstance(t, dict) and isinstance(t.get('const'), str) else None


def _validate_one_of(branches, value, path):
    # The recipe schema's oneOf branches are tagged unions: each branch pins properties.type.const.
    # When a branch's tag matches, report that branch's errors, which is what a person needs to fix.
    results = [validate(b, value, path) for b in branches]
    passing = sum(1 for r in results if not r)
    if passing == 1:
        return []
    if passing > 1:
        return [_err(path, 'matches {} alternatives; it must match exactly one'.format(passing))]
    tags = [_branch_tag(b) for b in branches]
    if all(t is not None for t in tags) and isinstance(value, dict):
        if 'type' not in value:
            return [_err(path, 'is missing required property "type"')]
        if value['type'] in tags and isinstance(value['type'], str):
            return results[tags.index(value['type'])]
        near = closest(value['type'], tags) if isinstance(value['type'], str) else None
        if near:
            return [_err(ptr(path, 'type'), '{} is not a known type (did you mean "{}"?)'.format(show(value['type']), near),
                         suggestion=near, target='value')]
        return [_err(ptr(path, 'type'), '{} is not a known type'.format(show(value['type'])))]
    return [_err(path, 'does not match any allowed alternative')]


def distance(a, b):
    """Levenshtein distance."""
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if a[i - 1] == b[j - 1] else 1))
        prev = cur
    return prev[len(b)]


def closest(word, candidates):
    """The candidate nearest to `word`, if it is close enough to be a typo of it."""
    best, best_d = None, None
    for c in candidates:
        d = distance(word.lower(), c.lower())
        if best_d is None or d < best_d:
            best, best_d = c, d
    if best is not None and best_d <= max(2, len(word) // 4):
        return best
    return None


def is_bundle(doc):
    return isinstance(doc, dict) and isinstance(doc.get('recipes'), list) and 'trigger' not in doc


def validate_value(schema, doc):
    """Validate a parsed document: a single recipe, or a bundle { schemaVersion, recipes: [...] }.

    Returns {ok, kind: 'recipe'|'bundle', recipes: [{index, name, errors}]}.
    """
    def summarise(r, index, base):
        name = r.get('name') if isinstance(r, dict) and isinstance(r.get('name'), str) else None
        return {'index': index, 'name': name, 'errors': validate(schema, r, base)}

    if is_bundle(doc):
        top = []
        if not deep_equal(doc.get('schemaVersion'), 1):
            top.append(_err('/schemaVersion', 'must be 1'))
        for k in doc:
            if k not in ('schemaVersion', 'recipes', '$schema'):
                near = closest(k, ['schemaVersion', 'recipes'])
                if near:
                    top.append(_err(ptr('', k), 'is not an allowed bundle property (did you mean "{}"?)'.format(near),
                                    suggestion=near, target='key'))
                else:
                    top.append(_err(ptr('', k), 'is not an allowed bundle property (expected schemaVersion and recipes)'))
        if not doc['recipes']:
            top.append(_err('/recipes', 'is empty'))
        recipes = [summarise(r, i, '/recipes/{}'.format(i)) for i, r in enumerate(doc['recipes'])]
        if top:
            recipes.insert(0, {'index': None, 'name': 'bundle', 'errors': top})
        return {'ok': all(not r['errors'] for r in recipes), 'kind': 'bundle', 'recipes': recipes}
    one = summarise(doc, None, '')
    return {'ok': not one['errors'], 'kind': 'recipe', 'recipes': [one]}


def validate_document(schema, text):
    """Validate a document's text. Adds `error` (and kind 'invalid') when it is not valid JSON."""
    try:
        doc = to_value(parse_tree(text))
    except JsonSyntaxError as e:
        return {'ok': False, 'kind': 'invalid', 'recipes': [], 'error': 'Not valid JSON: {}'.format(e), 'offset': e.offset}
    return validate_value(schema, doc)


EXAMPLE_RECIPE = {
    '$schema': SCHEMA_URL,
    'schemaVersion': 1,
    'name': 'Thank buyers after a sale',
    'trigger': {'type': 'listing.sold'},
    'action': {'type': 'inbox.send_thank_you'},
}
