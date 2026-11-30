"""Hover docs for recipe files, drawn from the schema itself: hover a trigger, condition or action "type" value for
its title, description and config keys, or a key for its description.

A port of crossly-vscode src/hover.js that renders Sublime minihtml (which has no tables) instead of Markdown.
Pure: no Sublime imports.
"""
import html
import json
import re

from .jsonparse import JsonSyntaxError, find_node, location, parse_tree

SLOTS = ('trigger', 'condition', 'action')

_CODE = re.compile(r'`([^`]+)`')


def text_html(s):
    """Escape plain text and turn `code` spans into <code>."""
    return _CODE.sub(lambda m: '<code>{}</code>'.format(m.group(1)), html.escape(str(s or ''), quote=False))


def code(s):
    return '<code>{}</code>'.format(html.escape(str(s), quote=False))


def branch_for(schema, slot, typ):
    for b in schema.get('properties', {}).get(slot, {}).get('oneOf', []):
        if b.get('properties', {}).get('type', {}).get('const') == typ:
            return b
    return None


def types_for(schema, slot):
    """[(type, title)] for every trigger, condition or action in the schema, in schema order."""
    return [(b['properties']['type']['const'], b.get('title', ''))
            for b in schema['properties'][slot]['oneOf']]


def type_line(s):
    if not isinstance(s, dict):
        return ''
    if 'const' in s:
        return code(json.dumps(s['const']))
    if 'enum' in s:
        return ' | '.join(code(json.dumps(e)) for e in s['enum'])
    if s.get('type') == 'array' and 'items' in s:
        return 'array of ' + type_line(s['items'])
    if s.get('type'):
        t = s['type']
        return code(' | '.join(t) if isinstance(t, list) else t)
    return ''


def describe_branch(slot, branch):
    """HTML for one trigger/condition/action branch."""
    typ = branch['properties']['type']['const']
    parts = ['<b>{}</b> &middot; {} {}'.format(text_html(branch.get('title', typ)), slot, code(typ))]
    if branch.get('description'):
        parts.append('<p>{}</p>'.format(text_html(branch['description'])))
    cfg = branch['properties'].get('config')
    if isinstance(cfg, dict) and cfg.get('properties'):
        req = set(cfg.get('required', []))
        rows = []
        for k, p in cfg['properties'].items():
            row = '{}{} {}'.format(code(k), ' <i>(required)</i>' if k in req else '', type_line(p))
            if p.get('description'):
                row += ' &mdash; ' + text_html(p['description'])
            rows.append('<li>{}</li>'.format(row))
        parts.append('<p><b>config</b></p><ul>{}</ul>'.format(''.join(rows)))
    else:
        parts.append('<p><i>No config.</i></p>')
    return ''.join(parts)


def describe_property(name, s, required):
    parts = ['<b>{}</b>{} {}'.format(html.escape(name, quote=False), ' <i>(required)</i>' if required else '',
                                       type_line(s)).strip()]
    if s.get('title') and s.get('title') != name:
        parts.append('<p>{}</p>'.format(text_html(s['title'])))
    if s.get('description'):
        parts.append('<p>{}</p>'.format(text_html(s['description'])))
    if 'minLength' in s or 'maxLength' in s:
        parts.append('<p>Length {} to {}.</p>'.format(s.get('minLength', 0), s.get('maxLength', '&infin;')))
    return ''.join(parts)


def hover_at(text, offset, schema):
    """Hover HTML at `offset` in a recipe or bundle document, or None."""
    try:
        tree = parse_tree(text)
    except JsonSyntaxError:
        return None
    path, _node, at_key = location(tree, offset)
    if not path:
        return None
    prefix = []
    if path[0] == 'recipes' and len(path) >= 2 and isinstance(path[1], int):
        prefix = path[:2]
        path = path[2:]
    elif path[0] == 'recipes' and len(path) == 1:
        return 'A bundle: <code>{ "schemaVersion": 1, "recipes": [ &hellip; ] }</code>, each entry one automation recipe.'
    if not path:
        return None

    props = schema.get('properties', {})
    if len(path) == 1 and isinstance(path[0], str):
        p = props.get(path[0])
        if not p:
            return None
        if path[0] in SLOTS and not at_key:
            return None
        return describe_property(path[0], p, path[0] in schema.get('required', []))

    slot = path[0]
    if slot not in SLOTS:
        return None
    type_node = find_node(tree, prefix + [slot, 'type'])
    typ = type_node.value if type_node is not None and type_node.type == 'string' else None
    branch = branch_for(schema, slot, typ) if typ else None

    if len(path) == 2 and path[1] == 'type':
        if at_key:
            n = len(props[slot]['oneOf'])
            return '<b>type</b>: which {} this is. One of {} values; hover the value for its documentation.'.format(slot, n)
        if not branch:
            return '{} is not a known {} type.'.format(code(typ), slot) if typ else None
        return describe_branch(slot, branch)
    if not branch:
        return None
    if len(path) == 2 and path[1] == 'config':
        return describe_branch(slot, branch)
    if len(path) == 3 and path[1] == 'config' and isinstance(path[2], str):
        cfg = branch['properties'].get('config') or {}
        p = cfg.get('properties', {}).get(path[2])
        if not p:
            return '{} is not a config key of {}.'.format(code(path[2]), code(typ))
        return describe_property(path[2], p, path[2] in cfg.get('required', []))
    return None
