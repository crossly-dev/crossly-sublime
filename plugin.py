"""Crossly for Sublime Text: "did you mean" diagnostics with quick fixes, hover docs and commands for Crossly
automation recipes. JSON Schema validation and completion come from LSP-json, through sublime-package.json.
"""
import html
import json
import os
import re

import sublime
import sublime_plugin

from .crossly_lib import hover as crossly_hover
from .crossly_lib import problems as crossly_problems
from .crossly_lib import snippets as crossly_snippets
from .crossly_lib.validator import SCHEMA_URL

PACKAGE = __package__
SETTINGS = 'Crossly.sublime-settings'
REGION_KEY = 'crossly'
STATUS_KEY = 'crossly'

DOCS_URL = 'https://crossly.net/docs'
TOKEN_URL = 'https://crossly.net/settings/developer'

MCP_JSON = """{
  "mcpServers": {
    "crossly": {
      "command": "npx",
      "args": ["-y", "@crossly/mcp"],
      "env": {
        "CROSSLY_PAT": "<your Crossly API token>"
      }
    }
  }
}
"""

_schema = None
# view id -> list of problems currently drawn in that view
_problems = {}
# view ids already checked once (so activating a view does not re-check it every time)
_seen = set()


def schema():
    global _schema
    if _schema is None:
        _schema = json.loads(sublime.load_resource('Packages/{}/schemas/automation-recipe-v1.json'.format(PACKAGE)))
    return _schema


def settings():
    return sublime.load_settings(SETTINGS)


_RECIPES_DIR = re.compile(r'/crossly-recipes/recipes/')


def is_recipe_view(view):
    """Is this a Crossly recipe or recipe bundle (not a workflow file)?"""
    if view is None or not view.is_valid() or view.size() == 0:
        return False
    if not view.match_selector(0, 'source.json'):
        return False
    name = (view.file_name() or '').replace('\\', '/')
    base = os.path.basename(name)
    if base.endswith('.crossly-workflow.json'):
        return False
    if base.endswith('.crossly-recipe.json') or base.endswith('.crossly-recipes.json'):
        return True
    if base.endswith('.json') and _RECIPES_DIR.search(name):
        return True
    head = view.substr(sublime.Region(0, min(view.size(), 4000)))
    return SCHEMA_URL in head


def view_text(view):
    return view.substr(sublime.Region(0, view.size()))


def clear(view):
    view.erase_regions(REGION_KEY)
    view.erase_status(STATUS_KEY)
    _problems.pop(view.id(), None)


def _annotation(i, p):
    fix = p.get('fix')
    link = ' <a href="fix:{}">{}</a>'.format(i, html.escape(fix['title'], quote=False)) if fix else ''
    return ('<body id="crossly-annotation"><style>a {{ text-decoration: none; }}</style>'
            '{}{}</body>').format(html.escape(p['message'], quote=False), link)


def check(view):
    """Validate the view, draw its problems, and return the result."""
    result = crossly_problems.problems_for(view_text(view), schema())
    draw(view, result['problems'])
    if result['ok']:
        if result['kind'] == 'bundle':
            n = result['count']
            view.set_status(STATUS_KEY, 'Crossly: valid bundle of {} recipe{}'.format(n, '' if n == 1 else 's'))
        else:
            view.set_status(STATUS_KEY, 'Crossly: valid recipe')
    else:
        n = len(result['problems'])
        view.set_status(STATUS_KEY, 'Crossly: {} problem{}'.format(n, '' if n == 1 else 's'))
    return result


def draw(view, problems):
    _problems[view.id()] = problems
    if not problems:
        view.erase_regions(REGION_KEY)
        return
    vid = view.id()
    view.add_regions(
        REGION_KEY,
        [sublime.Region(p['start'], max(p['end'], p['start'] + 1)) for p in problems],
        scope='region.redish',
        icon='circle',
        flags=sublime.DRAW_SQUIGGLY_UNDERLINE | sublime.DRAW_NO_FILL | sublime.DRAW_NO_OUTLINE,
        annotations=[_annotation(i, p) for i, p in enumerate(problems)],
        annotation_color='',
        on_navigate=lambda href: _navigate(vid, href),
    )


def _navigate(view_id, href):
    if not href.startswith('fix:'):
        return
    view = sublime.View(view_id)
    problems = _problems.get(view_id) or []
    i = int(href[4:])
    if not view.is_valid() or i >= len(problems) or not problems[i].get('fix'):
        return
    fix = problems[i]['fix']
    view.hide_popup()
    view.run_command('crossly_apply_fix', {
        'begin': fix['start'], 'end': fix['end'], 'text': fix['text'], 'expect': fix.get('expect'),
    })


def maybe_check(view):
    if settings().get('validate_on_save', True) and is_recipe_view(view):
        check(view)
        return True
    return False


class CrosslyListener(sublime_plugin.EventListener):
    def on_load_async(self, view):
        _seen.add(view.id())
        maybe_check(view)

    def on_post_save_async(self, view):
        _seen.add(view.id())
        maybe_check(view)

    def on_activated_async(self, view):
        if view.id() in _seen:
            return
        _seen.add(view.id())
        maybe_check(view)

    def on_modified_async(self, view):
        if view.id() not in _problems:
            return
        if not settings().get('validate_while_typing', True):
            clear(view)
            return
        change = view.change_count()

        def later():
            if view.is_valid() and view.change_count() == change:
                if is_recipe_view(view):
                    check(view)
                else:
                    clear(view)

        sublime.set_timeout_async(later, int(settings().get('validate_delay_ms', 500)))

    def on_close(self, view):
        _problems.pop(view.id(), None)
        _seen.discard(view.id())

    def on_hover(self, view, point, hover_zone):
        if hover_zone != sublime.HOVER_TEXT or not settings().get('hover', True) or not is_recipe_view(view):
            return
        change = view.change_count()

        def show():
            # LSP-json may already be showing its own hover; leave it be.
            if not view.is_valid() or view.change_count() != change or view.is_popup_visible():
                return
            parts = []
            for i, p in enumerate(_problems.get(view.id()) or []):
                if p['start'] <= point <= max(p['end'], p['start'] + 1):
                    fix = p.get('fix')
                    link = ' <a href="fix:{}">{}</a>'.format(i, html.escape(fix['title'], quote=False)) if fix else ''
                    parts.append('<div class="crossly-problem">{}{}</div>'.format(
                        html.escape(p['message'], quote=False), link))
            doc = crossly_hover.hover_at(view_text(view), point, schema())
            if doc:
                parts.append('<div class="crossly-doc">{}</div>'.format(doc))
            if not parts:
                return
            content = ('<body id="crossly-hover"><style>'
                       'body { margin: 0.4rem 0.6rem; } p { margin: 0.4rem 0 0 0; } ul { margin: 0.2rem 0 0 0; } '
                       '.crossly-problem { color: var(--redish); margin-bottom: 0.4rem; } '
                       'a { text-decoration: none; }'
                       '</style>{}</body>').format(''.join(parts))
            vid = view.id()
            view.show_popup(content, sublime.HIDE_ON_MOUSE_MOVE_AWAY, point, 720, 480,
                            lambda href: _navigate(vid, href))

        sublime.set_timeout(show, int(settings().get('hover_delay_ms', 150)))


class CrosslyValidateCommand(sublime_plugin.TextCommand):
    """Crossly: Validate Recipe. Lists the problems in a quick panel; pick one to jump to it."""

    def is_enabled(self):
        return self.view.size() > 0 and self.view.match_selector(0, 'source.json')

    def run(self, edit):
        view = self.view
        _seen.add(view.id())
        result = check(view)
        problems = result['problems']
        if result['ok']:
            if result['kind'] == 'bundle':
                n = result['count']
                sublime.status_message('Crossly: valid bundle of {} recipe{}.'.format(n, '' if n == 1 else 's'))
            else:
                sublime.status_message('Crossly: valid recipe.')
            return
        window = view.window()
        if window is None:
            return
        items = []
        for p in problems:
            row, col = view.rowcol(p['start'])
            items.append(sublime.QuickPanelItem(
                p['message'],
                annotation='line {}'.format(row + 1),
                details=p['fix']['title'] if p.get('fix') else '',
                kind=(sublime.KIND_ID_COLOR_REDISH, '!', 'Problem'),
            ))

        def go(i):
            if i < 0:
                return
            region = sublime.Region(problems[i]['start'], problems[i]['end'])
            view.sel().clear()
            view.sel().add(region)
            view.show_at_center(region)

        window.show_quick_panel(items, go, on_highlight=go)


class CrosslyApplyFixCommand(sublime_plugin.TextCommand):
    """Applies a "did you mean" quick fix (internal: run from an annotation or hover link)."""

    def is_visible(self):
        return False

    def run(self, edit, begin, end, text, expect=None):
        region = sublime.Region(begin, end)
        if expect is not None and self.view.substr(region) != expect:
            sublime.status_message('Crossly: the file changed; validate again.')
            return
        self.view.replace(edit, region, text)
        view = self.view
        sublime.set_timeout_async(lambda: view.is_valid() and is_recipe_view(view) and check(view), 0)


class CrosslyInsertSnippetCommand(sublime_plugin.TextCommand):
    """Crossly: Insert Recipe / Bundle / Trigger / Condition / Action. For a trigger, condition or action, pick
    the type from a quick panel of every type in the schema (Sublime snippets have no choice lists)."""

    def run(self, edit, kind='recipe'):
        view = self.view
        s = schema()
        if kind not in crossly_snippets.KINDS:
            sublime.status_message('Crossly: unknown snippet {!r}'.format(kind))
            return
        if kind not in crossly_hover.SLOTS:
            view.run_command('insert_snippet', {'contents': crossly_snippets.body(kind, s)})
            return
        types = crossly_hover.types_for(s, kind)
        window = view.window()
        if window is None:
            return
        items = [sublime.QuickPanelItem(t, details=html.escape(title, quote=False)) for t, title in types]

        def done(i):
            if i >= 0:
                view.run_command('insert_snippet', {'contents': crossly_snippets.body(kind, s, {kind: types[i][0]})})

        window.show_quick_panel(items, done, placeholder='Crossly {} type'.format(kind))


class CrosslyMcpConfigCommand(sublime_plugin.WindowCommand):
    """Crossly: Copy MCP Server Config. Sublime Text has no MCP host of its own, so this copies the config for
    the MCP client you use (Claude Desktop, Claude Code, Cursor...) and shows it in a new tab."""

    def run(self):
        sublime.set_clipboard(MCP_JSON)
        view = self.window.new_file()
        view.set_scratch(True)
        view.set_name('Crossly MCP server')
        view.assign_syntax('Packages/JSON/JSON.sublime-syntax')
        view.run_command('append', {'characters': MCP_JSON})
        view.set_read_only(True)
        phantom = (
            '<body id="crossly-mcp"><style>a { text-decoration: none; }</style>'
            '<p><b>Crossly MCP server</b>: copied to the clipboard. Add it to your MCP client '
            '(e.g. <code>mcpServers</code> in Claude Desktop or Cursor) with your token in place of the '
            'placeholder. Node.js 20+ is required for <code>npx</code>.</p>'
            '<p>Command line: <code>CROSSLY_PAT=&lt;token&gt; npx -y @crossly/mcp</code></p>'
            '<p><a href="{}">Create an API token</a> &middot; <a href="{}">Crossly docs</a></p></body>'
        ).format(TOKEN_URL, DOCS_URL)
        view.add_phantom('crossly-mcp', sublime.Region(0, 0), phantom, sublime.LAYOUT_BLOCK,
                         lambda href: sublime.run_command('open_url', {'url': href}))
        sublime.status_message('Crossly: MCP server config copied to the clipboard.')


def plugin_loaded():
    def initial():
        for window in sublime.windows():
            view = window.active_view()
            if view is not None and view.id() not in _seen:
                _seen.add(view.id())
                maybe_check(view)

    sublime.set_timeout_async(initial, 0)


def plugin_unloaded():
    for window in sublime.windows():
        for view in window.views():
            view.erase_regions(REGION_KEY)
            view.erase_status(STATUS_KEY)
