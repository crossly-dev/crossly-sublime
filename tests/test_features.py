"""Hover docs, diagnostic spans and quick fixes, snippets and the package's resource files, without Sublime Text.

Run from the repository root: python -m unittest discover -s tests -t .
"""
import ast
import json
import os
import re
import unittest
import xml.etree.ElementTree as ET

from crossly_lib import __version__
from crossly_lib.hover import hover_at, types_for
from crossly_lib.jsonparse import JsonSyntaxError, location, parse_tree, to_value
from crossly_lib.problems import pointer_to_segments, problems_for
from crossly_lib.snippets import SNIPPETS, body

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


def load_sublime_json(rel):
    """Sublime resource files allow // comments and trailing commas."""
    text = read(rel)
    out, i, in_str = [], 0, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if c == '\\':
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith('//', i):
            i = text.find('\n', i)
            if i < 0:
                break
            continue
        else:
            out.append(c)
        i += 1
    return json.loads(re.sub(r',(\s*[}\]])', r'\1', ''.join(out)))


SCHEMA = json.loads(read('schemas/automation-recipe-v1.json'))


def at(text, needle, delta=1):
    i = text.find(needle)
    assert i >= 0, needle
    return i + delta


class Parser(unittest.TestCase):
    def test_values_match_json_loads(self):
        for name in os.listdir(os.path.join(ROOT, 'tests/fixtures')):
            text = read('tests/fixtures/' + name)
            self.assertEqual(to_value(parse_tree(text)), json.loads(text), name)
        for name in ('automation-recipe-v1.json', 'automation-recipe-bundle-v1.json', 'workflow-v1.json'):
            text = read('schemas/' + name)
            self.assertEqual(to_value(parse_tree(text)), json.loads(text), name)
        text = '{"a": [1, -2.5e3, true, false, null, "\\u00e9\\n"], "b": {}}'
        self.assertEqual(to_value(parse_tree(text)), json.loads(text))

    def test_offsets(self):
        text = '{"a": {"b": [10, "x"]}}'
        tree = parse_tree(text)
        path, node, at_key = location(tree, text.index('"x"') + 1)
        self.assertEqual((path, node.type, at_key), (['a', 'b', 1], 'string', False))
        path, node, at_key = location(tree, text.index('"b"') + 1)
        self.assertEqual((path, at_key), (['a', 'b'], True))
        self.assertEqual(text[node.offset:node.end], '"b"')

    def test_syntax_errors(self):
        for bad in ('{', '{"a": 1,}', '[1 2]', '{"a" 1}', '', 'tru', '{"a": 1} x', '"\x01"', 'NaN'):
            with self.assertRaises(JsonSyntaxError, msg=repr(bad)):
                parse_tree(bad)


class Hover(unittest.TestCase):
    TEXT = ('{"schemaVersion":1,"name":"x","trigger":{"type":"schedule.cron","config":{"cron":"0 9 * * *"}},'
            '"action":{"type":"inbox.send_thank_you"}}')

    def test_trigger_type_value_shows_title_and_config(self):
        doc = hover_at(self.TEXT, at(self.TEXT, '"schedule.cron"', 3), SCHEMA)
        branch = [b for b in SCHEMA['properties']['trigger']['oneOf']
                  if b['properties']['type']['const'] == 'schedule.cron'][0]
        self.assertIn(branch['title'], doc)
        self.assertIn('<code>cron</code> <i>(required)</i>', doc)
        self.assertIn('<code>timezone</code>', doc)

    def test_config_key_shows_its_description(self):
        doc = hover_at(self.TEXT, at(self.TEXT, '"cron"', 2), SCHEMA)
        self.assertIn('<b>cron</b> <i>(required)</i>', doc)
        self.assertRegex(doc, re.compile('cron expression', re.I))

    def test_bundle_and_top_level_keys(self):
        text = read('tests/fixtures/bundle.crossly-recipes.json')
        self.assertIn('trigger <code>listing.sold</code>', hover_at(text, at(text, '"listing.sold"', 3), SCHEMA))
        self.assertIn('<b>name</b> <i>(required)</i>', hover_at(text, at(text, '"name"', 2), SCHEMA))

    def test_unknown_type(self):
        text = read('tests/fixtures/bad.crossly-recipe.json')
        self.assertIn('is not a known trigger type', hover_at(text, at(text, '"listing.sol"', 3), SCHEMA))

    def test_every_type_has_docs(self):
        for slot in ('trigger', 'condition', 'action'):
            for typ, _title in types_for(SCHEMA, slot):
                text = json.dumps({slot: {'type': typ}})
                doc = hover_at(text, text.index('"{}"'.format(typ)) + 2, SCHEMA)
                self.assertTrue(doc and typ in doc, '{} {}'.format(slot, typ))

    def test_html_is_escaped(self):
        text = '{"trigger": {"type": "<b>"}}'
        self.assertNotIn('<b><b>', hover_at(text, at(text, '"<b>"', 2), SCHEMA) or '')
        self.assertIn('&lt;b&gt;', hover_at(text, at(text, '"<b>"', 2), SCHEMA))

    def test_invalid_json_has_no_hover(self):
        self.assertIsNone(hover_at('{"trigger": ', 3, SCHEMA))


class Problems(unittest.TestCase):
    def test_spans_and_fixes(self):
        text = read('tests/fixtures/bad.crossly-recipe.json')
        r = problems_for(text, SCHEMA)
        self.assertFalse(r['ok'])
        typo = [p for p in r['problems'] if p['path'] == '/trigger/type'][0]
        self.assertEqual(text[typo['start']:typo['end']], '"listing.sol"')
        self.assertIn('did you mean "listing.sold"', typo['message'])
        fix = typo['fix']
        self.assertEqual(fix['title'], 'Change to "listing.sold"')
        self.assertEqual(fix['expect'], '"listing.sol"')
        fixed = text[:fix['start']] + fix['text'] + text[fix['end']:]
        self.assertNotIn('/trigger/type', [p['path'] for p in problems_for(fixed, SCHEMA)['problems']])
        extra = [p for p in r['problems'] if p['path'] == '/enabled'][0]
        self.assertEqual(text[extra['start']:extra['end']], 'true')
        self.assertIsNone(extra['fix'])

    def test_key_fix_renames_the_key(self):
        text = ('{"schemaVersion": 1, "nmae": "x", '
                '"trigger": {"type": "schedule.cron", "config": {"cron": "* * * * *", "timezon": "UTC"}}, '
                '"action": {"type": "inbox.send_thank_you"}}')
        r = problems_for(text, SCHEMA)
        fixes = {p['path']: p['fix'] for p in r['problems'] if p['fix']}
        self.assertEqual(set(fixes), {'/nmae', '/trigger/config/timezon'})
        for fix in fixes.values():
            self.assertEqual(text[fix['start']:fix['end']], fix['expect'])
        self.assertEqual(fixes['/nmae']['text'], '"name"')
        self.assertEqual(fixes['/trigger/config/timezon']['title'], 'Rename to "timezone"')
        # Apply from the end so the earlier offsets stay right.
        for fix in sorted(fixes.values(), key=lambda f: -f['start']):
            text = text[:fix['start']] + fix['text'] + text[fix['end']:]
        self.assertTrue(problems_for(text, SCHEMA)['ok'])

    def test_bundle_paths(self):
        r = problems_for(read('tests/fixtures/bundle.crossly-recipes.json'), SCHEMA)
        self.assertEqual(r['kind'], 'bundle')
        self.assertEqual([p['path'] for p in r['problems']], ['/recipes/1/name'])
        self.assertEqual(r['count'], 2)

    def test_invalid_json_is_located(self):
        text = '{\n  "name": "x",\n}'
        r = problems_for(text, SCHEMA)
        self.assertEqual(r['kind'], 'invalid')
        self.assertTrue(0 < r['problems'][0]['start'] <= len(text))
        self.assertIn('line 3', r['problems'][0]['message'])

    def test_good_fixture(self):
        self.assertEqual(problems_for(read('tests/fixtures/good.crossly-recipe.json'), SCHEMA)['problems'], [])

    def test_pointer_segments(self):
        self.assertEqual(pointer_to_segments('/recipes/1/a~1b/c~0d'), ['recipes', 1, 'a/b', 'c~d'])
        self.assertEqual(pointer_to_segments(''), [])


class Snippets(unittest.TestCase):
    def test_snippet_files(self):
        triggers = set()
        for stem, trigger, _desc, kind in SNIPPETS:
            root = ET.fromstring(read('snippets/{}.sublime-snippet'.format(stem)))
            self.assertEqual(root.findtext('tabTrigger'), trigger)
            self.assertEqual(root.findtext('scope'), 'source.json')
            self.assertEqual(root.findtext('content').strip('\n'), body(kind, SCHEMA))
            triggers.add(trigger)
        self.assertEqual(triggers, {'crossly-recipe', 'crossly-recipe-condition', 'crossly-bundle', 'crossly-trigger',
                                    'crossly-condition', 'crossly-action'})

    def test_bodies_are_valid_json_once_expanded(self):
        for slot in ('trigger', 'condition', 'action'):
            for typ, _ in types_for(SCHEMA, slot):
                text = body('recipe-condition', SCHEMA, {slot: typ})
                expanded = re.sub(r'\$\{\d+:([^}]*)\}', r'\1', text)
                expanded = re.sub(r'\$\{\d+\}|\$\d+', '', expanded).replace('\\$', '$')
                doc = json.loads(expanded)
                self.assertEqual(doc[slot]['type'], typ)
        self.assertIn('"\\$schema"', body('recipe', SCHEMA), '$schema must be escaped in snippet syntax')


class Package(unittest.TestCase):
    def test_sublime_package_json_contributes_every_schema(self):
        pkg = json.loads(read('sublime-package.json'))
        settings = pkg['contributions']['settings']
        ids = {s['schema']['$id'] for s in settings}
        self.assertEqual(ids, {'sublime://crossly/automation-recipe-v1.json',
                               'sublime://crossly/automation-recipe-bundle-v1.json',
                               'sublime://crossly/workflow-v1.json'})
        bundle = [s for s in settings if s['schema']['$id'].endswith('bundle-v1.json')][0]
        self.assertEqual(bundle['schema']['properties']['recipes']['items']['$ref'],
                         'sublime://crossly/automation-recipe-v1.json')
        self.assertNotIn('https://', json.dumps([s['schema'].get('$id') for s in settings]))
        recipe = [s for s in settings if s['schema']['$id'].endswith('/automation-recipe-v1.json')][0]
        self.assertEqual(recipe['file_patterns'][-1], '!**/crossly-recipes/recipes/all.json')

    def test_commands_exist(self):
        src = read('plugin.py')
        classes = {n.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ClassDef)}
        defined = {re.sub(r'(?<!^)(?=[A-Z])', '_', c[:-len('Command')]).lower() for c in classes if c.endswith('Command')}
        builtin = {'open_url', 'edit_settings'}
        used = set()
        for entry in load_sublime_json('Default.sublime-commands'):
            used.add(entry['command'])

        def walk(items):
            for it in items:
                if 'command' in it:
                    used.add(it['command'])
                walk(it.get('children', []))

        walk(load_sublime_json('Main.sublime-menu'))
        self.assertEqual(used - builtin, {'crossly_validate', 'crossly_insert_snippet', 'crossly_mcp_config'})
        self.assertTrue(used - builtin <= defined, defined)
        for kind in ('recipe', 'recipe-condition', 'bundle', 'trigger', 'condition', 'action'):
            body(kind, SCHEMA)

    def test_settings_and_messages_parse(self):
        settings = load_sublime_json('Crossly.sublime-settings')
        self.assertTrue(settings['validate_on_save'])
        messages = load_sublime_json('messages.json')
        for path in messages.values():
            self.assertTrue(os.path.exists(os.path.join(ROOT, path)), path)

    def test_version_is_in_the_changelog(self):
        self.assertIn('## [{}]'.format(__version__), read('CHANGELOG.md'))

    def test_python_version_file(self):
        self.assertEqual(read('.python-version').strip(), '3.8')


if __name__ == '__main__':
    unittest.main()
