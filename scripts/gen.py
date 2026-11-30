"""Generates the files that are derived from schemas/:

- sublime-package.json: the schemas, contributed to LSP-json with their file patterns, so LSP-json validates
  and completes Crossly files offline.
- snippets/*.sublime-snippet: the six snippets.

Run from the repository root:

    python -m scripts.gen          write
    python -m scripts.gen --check  exit 1 if a generated file is out of date (CI)
"""
import copy
import json
import os
import sys

from crossly_lib.snippets import SNIPPETS, snippet_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The URIs LSP-json serves the bundled schemas under. LSP-json answers sublime:// requests from the schemas
# packages contribute; https:// would make the language server fetch them from the network instead.
BASE = 'sublime://crossly/'

# Same associations as crossly-vscode's contributes.jsonValidation. The JSON language server matches each
# pattern anywhere in the path ("**/" is implied), and a later "!" pattern excludes.
ASSOCIATIONS = [
    ('automation-recipe-v1.json', [
        '*.crossly-recipe.json',
        '**/crossly-recipes/recipes/**/*.json',
        '!**/crossly-recipes/recipes/all.json',
    ]),
    ('automation-recipe-bundle-v1.json', [
        '*.crossly-recipes.json',
        '**/crossly-recipes/recipes/all.json',
    ]),
    ('workflow-v1.json', [
        '*.crossly-workflow.json',
    ]),
]


def load(name):
    with open(os.path.join(ROOT, 'schemas', name), encoding='utf-8') as f:
        return json.load(f)


def rewrite_refs(node, base_name):
    """Point relative $refs (./other.json) at the other bundled schema's sublime:// URI."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == '$ref' and isinstance(v, str) and v.startswith('./'):
                path, _, frag = v[2:].partition('#')
                node[k] = BASE + path + ('#' + frag if frag else '')
            else:
                rewrite_refs(v, base_name)
    elif isinstance(node, list):
        for v in node:
            rewrite_refs(v, base_name)


def sublime_package():
    settings = []
    for name, patterns in ASSOCIATIONS:
        schema = copy.deepcopy(load(name))
        schema['$id'] = BASE + name
        rewrite_refs(schema, name)
        settings.append({'file_patterns': patterns, 'schema': schema})
    return json.dumps({'contributions': {'settings': settings}}, indent=2, ensure_ascii=False) + '\n'


def outputs():
    files = {'sublime-package.json': sublime_package()}
    recipe = load('automation-recipe-v1.json')
    for stem, _trigger, _desc, _kind in SNIPPETS:
        files['snippets/{}.sublime-snippet'.format(stem)] = snippet_file(stem, recipe)
    return files


def main(argv):
    check = '--check' in argv
    stale = []
    for rel, text in outputs().items():
        path = os.path.join(ROOT, rel)
        if check:
            try:
                with open(path, encoding='utf-8', newline='') as f:
                    have = f.read().replace('\r\n', '\n')
            except FileNotFoundError:
                have = None
            if have != text:
                stale.append(rel)
        else:
            os.makedirs(os.path.dirname(path) or ROOT, exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
            print('Wrote {}'.format(rel))
    if check:
        if stale:
            print('Out of date: {}. Run python -m scripts.gen and commit.'.format(', '.join(stale)), file=sys.stderr)
            return 1
        print('OK: generated files match the schemas.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
