"""Snippet bodies, in Sublime snippet syntax, shared by the .sublime-snippet files (scripts/gen.py) and the
"Crossly: Insert ..." commands. Pure: no Sublime imports.

Sublime snippets have no choice lists (VS Code's ${1|a,b|}), so a snippet's type field is a placeholder holding
a default type. The Insert Trigger / Condition / Action commands give the pick list instead, from a quick panel.
"""
from .validator import SCHEMA_URL

# Placeholder types for the static snippets: the example recipe's, else the schema's first.
DEFAULT_TYPES = {'trigger': 'listing.sold', 'condition': 'listing.price_above', 'action': 'inbox.send_thank_you'}

# (file stem, tab trigger, description, kind)
SNIPPETS = [
    ('crossly-recipe', 'crossly-recipe', 'Crossly recipe: a trigger and an action', 'recipe'),
    ('crossly-recipe-condition', 'crossly-recipe-condition', 'Crossly recipe with a condition', 'recipe-condition'),
    ('crossly-bundle', 'crossly-bundle', 'Crossly recipe bundle', 'bundle'),
    ('crossly-trigger', 'crossly-trigger', 'Crossly recipe trigger', 'trigger'),
    ('crossly-condition', 'crossly-condition', 'Crossly recipe condition', 'condition'),
    ('crossly-action', 'crossly-action', 'Crossly recipe action', 'action'),
]

KINDS = [s[3] for s in SNIPPETS]


def escape(s):
    """Escape literal text for a snippet field: \\, $ and } are special."""
    return s.replace('\\', '\\\\').replace('$', '\\$').replace('}', '\\}')


def default_types(schema):
    out = {}
    for slot, want in DEFAULT_TYPES.items():
        types = [b['properties']['type']['const'] for b in schema['properties'][slot]['oneOf']]
        out[slot] = want if want in types else types[0]
    return out


def body(kind, schema, types=None):
    """The snippet body for `kind`. `types` maps slot to the type to put in its placeholder."""
    t = dict(default_types(schema))
    t.update(types or {})
    f = {k: escape(v) for k, v in t.items()}
    schema_line = '\t"\\$schema": "{}",'.format(escape(SCHEMA_URL))
    if kind == 'recipe':
        lines = ['{', schema_line, '\t"schemaVersion": 1,', '\t"name": "${1:What this rule does}",',
                 '\t"trigger": { "type": "${2:%s}" },' % f['trigger'],
                 '\t"action": { "type": "${3:%s}" }$0' % f['action'], '}']
    elif kind == 'recipe-condition':
        lines = ['{', schema_line, '\t"schemaVersion": 1,', '\t"name": "${1:What this rule does}",',
                 '\t"description": "${2}",',
                 '\t"trigger": { "type": "${3:%s}" },' % f['trigger'],
                 '\t"condition": { "type": "${4:%s}", "config": {$5} },' % f['condition'],
                 '\t"action": { "type": "${6:%s}" }$0' % f['action'], '}']
    elif kind == 'bundle':
        lines = ['{', '\t"schemaVersion": 1,', '\t"recipes": [', '\t\t$0', '\t]', '}']
    elif kind == 'trigger':
        lines = ['"trigger": { "type": "${1:%s}" }$0' % f['trigger']]
    elif kind == 'condition':
        lines = ['"condition": { "type": "${1:%s}", "config": {$2} }$0' % f['condition']]
    elif kind == 'action':
        lines = ['"action": { "type": "${1:%s}" }$0' % f['action']]
    else:
        raise ValueError('unknown snippet kind {!r}'.format(kind))
    return '\n'.join(lines)


def snippet_file(stem, schema):
    """The full .sublime-snippet XML for one entry of SNIPPETS."""
    entry = next(s for s in SNIPPETS if s[0] == stem)
    _, trigger, description, kind = entry
    content = body(kind, schema)
    assert ']]>' not in content
    return (
        '<snippet>\n'
        '\t<content><![CDATA[\n{}\n]]></content>\n'
        '\t<tabTrigger>{}</tabTrigger>\n'
        '\t<scope>source.json</scope>\n'
        '\t<description>{}</description>\n'
        '</snippet>\n'
    ).format(content, trigger, description)
