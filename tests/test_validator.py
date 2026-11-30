"""The package's validator must agree with the jsonschema package (full draft 2020-12) on every generated input,
and on every recipe in crossly-dev/crossly-recipes when RECIPES_DIR points at a checkout.

Run from the repository root: python -m unittest discover -s tests -t .
"""
import copy
import json
import os
import unittest
import urllib.request

from crossly_lib.validator import (EXAMPLE_RECIPE, SCHEMA_URL, assert_supported_schema, validate,
                                   validate_document)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return json.load(f)


SCHEMA = load('schemas/automation-recipe-v1.json')
BUNDLE_SCHEMA = load('schemas/automation-recipe-bundle-v1.json')

try:
    import jsonschema
    from referencing import Registry, Resource
except ImportError:  # pragma: no cover
    jsonschema = None


def minimal(s):
    if 'const' in s:
        return s['const']
    if 'enum' in s:
        return s['enum'][0]
    if 'oneOf' in s:
        return minimal(s['oneOf'][0])
    t = s.get('type')
    if t == 'object':
        return {k: minimal(s['properties'][k]) for k in s.get('required', [])}
    if t == 'array':
        return []
    if t == 'string':
        return 'x' * max(1, s.get('minLength', 1))
    if t == 'integer':
        return 1
    if t == 'number':
        return 1.5
    if t == 'boolean':
        return True
    return None


def full(s):
    if 'const' in s:
        return s['const']
    if 'enum' in s:
        return s['enum'][-1]
    if 'oneOf' in s:
        return full(s['oneOf'][-1])
    if s.get('type') == 'object':
        return {k: full(v) for k, v in s.get('properties', {}).items()}
    if s.get('type') == 'array':
        return [full(s['items'])] if 'items' in s else []
    return minimal(s)


def base():
    return {'schemaVersion': 1, 'name': 'test', 'trigger': minimal(SCHEMA['properties']['trigger']),
            'action': minimal(SCHEMA['properties']['action'])}


def with_(**kw):
    r = base()
    r.update(kw)
    return r


class AgreeMixin:
    @classmethod
    def setUpClass(cls):
        cls.reference = jsonschema.Draft202012Validator(SCHEMA)

    def agree(self, instance, label):
        ours = validate(SCHEMA, instance)
        theirs = self.reference.is_valid(instance)
        self.assertEqual(not ours, theirs, '{}: package says {}, jsonschema says {}'.format(
            label, json.dumps(ours) if ours else 'valid', 'valid' if theirs else
            [e.message for e in self.reference.iter_errors(instance)]))
        return theirs


@unittest.skipIf(jsonschema is None, 'pip install jsonschema')
class AgreesWithJsonschema(AgreeMixin, unittest.TestCase):
    def test_schema_uses_only_supported_keywords(self):
        assert_supported_schema(SCHEMA)

    def test_example_and_good_fixture_are_valid(self):
        self.assertTrue(self.agree(EXAMPLE_RECIPE, 'example'))
        with open(os.path.join(ROOT, 'tests/fixtures/good.crossly-recipe.json'), encoding='utf-8') as f:
            self.assertTrue(validate_document(SCHEMA, f.read())['ok'])

    def test_every_type_and_its_mutations(self):
        for slot in ('trigger', 'condition', 'action'):
            for b in SCHEMA['properties'][slot]['oneOf']:
                typ = b['properties']['type']['const']
                self.assertTrue(self.agree(with_(**{slot: minimal(b)}), typ + ' minimal'))
                self.assertTrue(self.agree(with_(**{slot: full(b)}), typ + ' full'))
                extra = full(b)
                extra['extra'] = 1
                self.agree(with_(**{slot: extra}), typ + ' extra')
                self.agree(with_(**{slot: {'type': typ + 'x'}}), typ + ' unknown')
                cfg = b['properties'].get('config')
                if not cfg:
                    continue
                bogus = full(cfg)
                bogus['bogus'] = True
                self.agree(with_(**{slot: {'type': typ, 'config': bogus}}), typ + ' bogus key')
                for req in cfg.get('required', []):
                    c = full(cfg)
                    del c[req]
                    self.agree(with_(**{slot: {'type': typ, 'config': c}}), '{} missing {}'.format(typ, req))
                for k, p in cfg.get('properties', {}).items():
                    for label, v in (('non-integer', 1.5), ('enum', '__nope__'), ('object', {'nested': True}),
                                     ('bool', True), ('null', None)):
                        if label == 'non-integer' and p.get('type') != 'integer':
                            continue
                        if label == 'enum' and 'enum' not in p:
                            continue
                        c = full(cfg)
                        c[k] = v
                        self.agree(with_(**{slot: {'type': typ, 'config': c}}), '{} {} {}'.format(typ, k, label))

    def test_top_level_mutations(self):
        no_name = base()
        del no_name['name']
        cases = {
            'noName': no_name,
            'empty': with_(name=''),
            'n200': with_(name='n' * 200),
            'n201': with_(name='n' * 201),
            'astral': with_(name='\U0001F600' * 200),
            'v2': with_(schemaVersion=2),
            'v1.0': with_(schemaVersion=1.0),
            'vs': with_(schemaVersion='1'),
            'vtrue': with_(schemaVersion=True),
            'extra': with_(enabled=True),
            'withSchema': with_(**{'$schema': SCHEMA_URL}),
            'arr': [base()],
            'nul': None,
        }
        for label, v in cases.items():
            self.agree(v, label)

    def test_bundle_schema_accepts_what_the_validator_accepts(self):
        registry = Registry().with_resource('https://x.invalid/schemas/automation-recipe-v1.json',
                                            Resource.from_contents(SCHEMA))
        bundle = dict(BUNDLE_SCHEMA, **{'$id': 'https://x.invalid/schemas/automation-recipe-bundle-v1.json'})
        vb = jsonschema.Draft202012Validator(bundle, registry=registry)
        bad_entry = with_(name='')
        cases = [
            ({'schemaVersion': 1, 'recipes': [base(), base()]}, True),
            ({'schemaVersion': 1, 'recipes': [base(), bad_entry]}, False),
            ({'schemaVersion': 1, 'recipes': []}, False),
            ({'schemaVersion': 2, 'recipes': [base()]}, False),
            ({'schemaVersion': 1, 'recipes': [base()], 'extra': 1}, False),
        ]
        for doc, valid in cases:
            self.assertEqual(vb.is_valid(doc), valid, json.dumps(doc))
            self.assertEqual(validate_document(SCHEMA, json.dumps(doc))['ok'], valid, json.dumps(doc))


class DidYouMean(unittest.TestCase):
    def test_type_typo(self):
        errs = validate(SCHEMA, with_(trigger={'type': 'listing.sol'}))
        self.assertEqual(len(errs), 1)
        self.assertEqual(errs[0]['path'], '/trigger/type')
        self.assertEqual(errs[0]['suggestion'], 'listing.sold')
        self.assertEqual(errs[0]['target'], 'value')

    def test_recipe_key_typo(self):
        r = base()
        r['nmae'] = r.pop('name')
        errs = validate(SCHEMA, r)
        typo = [e for e in errs if e['path'] == '/nmae'][0]
        self.assertEqual(typo['suggestion'], 'name')
        self.assertEqual(typo['target'], 'key')

    def test_config_key_typo(self):
        errs = validate(SCHEMA, with_(trigger={'type': 'schedule.cron', 'config': {'cron': '0 9 * * *', 'timezon': 'UTC'}}))
        self.assertEqual([(e['path'], e.get('suggestion')) for e in errs], [('/trigger/config/timezon', 'timezone')])

    def test_far_off_name_gets_no_suggestion(self):
        errs = validate(SCHEMA, with_(trigger={'type': 'something.else.entirely'}))
        self.assertNotIn('suggestion', errs[0])


def json_files(d):
    for dirpath, _dirs, files in os.walk(d):
        for name in sorted(files):
            if name.endswith('.json'):
                yield os.path.join(dirpath, name)


RECIPES_DIR = os.environ.get('RECIPES_DIR')


@unittest.skipIf(jsonschema is None, 'pip install jsonschema')
@unittest.skipUnless(RECIPES_DIR and os.path.isdir(os.path.join(RECIPES_DIR or '', 'recipes')), 'set RECIPES_DIR')
class Corpus(AgreeMixin, unittest.TestCase):
    def test_every_recipe_in_crossly_recipes(self):
        n = 0
        for path in json_files(os.path.join(RECIPES_DIR, 'recipes')):
            with open(path, encoding='utf-8') as f:
                text = f.read()
            doc = json.loads(text)
            for r in doc['recipes'] if isinstance(doc, dict) and isinstance(doc.get('recipes'), list) else [doc]:
                self.agree(copy.deepcopy(r), path)
                n += 1
            # Agreement is the contract; a recipe both call invalid is a corpus problem, shown as a warning.
            for rec in validate_document(SCHEMA, text)['recipes']:
                for e in rec['errors']:
                    print('::warning file={}::{}: {} {}'.format(path, rec['name'] or 'recipe', e['path'], e['message']))
        self.assertGreater(n, 0)


@unittest.skipUnless(os.environ.get('ONLINE') == '1', 'set ONLINE=1')
class LiveSchema(unittest.TestCase):
    def test_bundled_schema_matches_the_live_one(self):
        try:
            req = urllib.request.Request(SCHEMA_URL, headers={'User-Agent': 'crossly-sublime-ci'})
            with urllib.request.urlopen(req, timeout=30) as res:
                live = json.loads(res.read().decode('utf-8'))
        except Exception as e:  # noqa: BLE001
            print('::warning::{} unavailable ({}); the package keeps working from its bundled copy'.format(SCHEMA_URL, e))
            self.skipTest('live schema unavailable')
        self.assertEqual(live, SCHEMA, 'schemas/automation-recipe-v1.json is stale: copy the live schema in')


if __name__ == '__main__':
    unittest.main()
