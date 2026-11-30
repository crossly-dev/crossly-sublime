"""Turns validator errors (JSON Pointer paths) into offsets in the document text, with a quick fix for each
"did you mean". Pure: no Sublime imports. A port of crossly-vscode src/problems.js.
"""
import json

from .jsonparse import JsonSyntaxError, find_node, parse_tree, to_value
from .validator import validate_value


def pointer_to_segments(pointer):
    if not pointer:
        return []
    out = []
    for s in pointer[1:].split('/'):
        s = s.replace('~1', '/').replace('~0', '~')
        out.append(int(s) if s.isdigit() and s.isascii() else s)
    return out


def _resolve(tree, pointer):
    """The node at a pointer, walking up to the nearest node that exists."""
    segs = pointer_to_segments(pointer)
    node = find_node(tree, segs)
    while node is None and segs:
        segs = segs[:-1]
        node = find_node(tree, segs)
    return node or tree, segs


def span_for(tree, pointer):
    """The (start, end) to underline: a property's key, else the value (objects and arrays: the opening bracket)."""
    if tree is None:
        return 0, 1
    node, _ = _resolve(tree, pointer)
    parent = node.parent
    if parent is not None and parent.type == 'property' and parent.children and parent.children[0] is not node:
        key = parent.children[0]
        if node.type in ('object', 'array'):
            return key.offset, key.end
    if node.type in ('object', 'array'):
        return node.offset, node.offset + 1
    return node.offset, node.end


def fix_for(tree, error):
    """A quick fix {title, start, end, text} for a "did you mean" error, or None."""
    suggestion = error.get('suggestion')
    if not suggestion:
        return None
    segs = pointer_to_segments(error['path'])
    node = find_node(tree, segs)
    if node is None:
        return None
    if error.get('target') == 'key':
        prop = node.parent
        if prop is None or prop.type != 'property':
            return None
        key = prop.children[0]
        return {'title': 'Rename to "{}"'.format(suggestion), 'start': key.offset, 'end': key.end,
                'text': json.dumps(suggestion, ensure_ascii=False)}
    if node.type != 'string':
        return None
    return {'title': 'Change to "{}"'.format(suggestion), 'start': node.offset, 'end': node.end,
            'text': json.dumps(suggestion, ensure_ascii=False)}


def problems_for(text, schema):
    """Validate a document's text. Returns {ok, kind, count, problems: [{message, path, start, end, fix}]}."""
    try:
        tree = parse_tree(text)
    except JsonSyntaxError as e:
        start = min(e.offset, max(len(text) - 1, 0))
        return {'ok': False, 'kind': 'invalid', 'count': 0, 'problems': [
            {'message': 'Not valid JSON: {}'.format(e), 'path': '', 'start': start, 'end': min(len(text), start + 1),
             'fix': None}]}
    r = validate_value(schema, to_value(tree))
    problems = []
    for rec in r['recipes']:
        for e in rec['errors']:
            start, end = span_for(tree, e['path'])
            fix = fix_for(tree, e)
            if fix:
                # The text the fix replaces, so a fix applied after the file changed is refused.
                fix['expect'] = text[fix['start']:fix['end']]
            problems.append({'message': '{} {}'.format(e['path'] or '(root)', e['message']), 'path': e['path'],
                             'start': start, 'end': end, 'fix': fix})
    count = len([x for x in r['recipes'] if x['index'] is not None or r['kind'] == 'recipe'])
    return {'ok': r['ok'], 'kind': r['kind'], 'count': count, 'problems': problems}
