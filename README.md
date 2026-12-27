<p align="center">
  <a href="https://crossly.net"><img src="https://crossly.net/logo.png" alt="Crossly" height="64"></a>
</p>

<h1 align="center">Crossly for Sublime Text</h1>

<p align="center">Check Crossly automation recipes and workflow files as you type in Sublime Text 4: did-you-mean quick fixes, hover docs and snippets, plus schema validation through LSP-json.</p>

<p align="center">
  <a href="https://crossly.net"><img src="https://raw.githubusercontent.com/crossly-dev/.github/main/badges/official-integration.svg" alt="official integration" height="28"></a><br>
  <a href="https://github.com/crossly-dev/crossly-sublime/actions/workflows/ci.yml"><img src="https://github.com/crossly-dev/crossly-sublime/actions/workflows/ci.yml/badge.svg" alt="ci" height="20"></a> <a href="https://github.com/crossly-dev/crossly-sublime/actions/workflows/release.yml"><img src="https://github.com/crossly-dev/crossly-sublime/actions/workflows/release.yml/badge.svg" alt="release" height="20"></a> <a href="https://github.com/crossly-dev/crossly-sublime/blob/main/LICENSE"><img src="https://img.shields.io/github/license/crossly-dev/crossly-sublime" alt="License" height="20"></a>
</p>

<p align="center">
  <a href="https://crossly.net/docs">Docs</a> ·
  <a href="https://crossly.net/docs/api-automation">Guide</a> ·
  <a href="https://crossly.net/register">Free account</a> ·
  <a href="https://github.com/crossly-dev">All Crossly repos</a>
</p>

## Quick start

1. Download `Crossly.sublime-package` from the [latest release](https://github.com/crossly-dev/crossly-sublime/releases/latest) into `Installed Packages` (details under [Install](#install)).
2. Save this as `thank-buyers.crossly-recipe.json`:

```json
{
  "$schema": "https://crossly.net/schemas/automation-recipe-v1.json",
  "schemaVersion": 1,
  "name": "Thank buyers after a sale",
  "trigger": { "type": "listing.sold" },
  "action": { "type": "inbox.send_thank_you" }
}
```

3. Change `listing.sold` to `listing.sol`. The package underlines it, annotates the line and offers **Change to "listing.sold"**. No LSP is needed for this check.

Write **Crossly automation recipes** and **workflow files** in Sublime Text 4 with the editor checking them as you type. [Crossly](https://crossly.net) is the crosslisting platform for resellers: list once, then crosspost, reprice, relist and delist across eBay, Poshmark, Mercari, Depop, Grailed, Facebook Marketplace, Vinted, Whatnot, Shopify and more. A recipe is a JSON automation rule (a trigger, an optional condition, an action) that you import into Crossly or share in [crossly-recipes](https://github.com/crossly-dev/crossly-recipes).

It is the Sublime Text counterpart of [crossly-vscode](https://github.com/crossly-dev/crossly-vscode) and [crossly-jetbrains](https://github.com/crossly-dev/crossly-jetbrains).

New to Crossly? [Create a free account](https://crossly.net/register), then read the [developer docs](https://crossly.net/docs).

## Install

1. Download `Crossly.sublime-package` from the [latest release](https://github.com/crossly-dev/crossly-sublime/releases/latest) into the `Installed Packages` folder (**Preferences → Browse Packages…**, then one folder up). Package Control does not list Crossly yet.
2. For JSON Schema validation and completion, also install [Package Control](https://packagecontrol.io/installation), then **LSP** and **LSP-json** through **Command Palette** (Ctrl+Shift+P / Cmd+Shift+P) → **Package Control: Install Package**. They pick up the Crossly schemas automatically; there is nothing to configure.

Every release file has [build provenance](https://github.com/crossly-dev/crossly-sublime/attestations); check it with:

```sh
gh attestation verify Crossly.sublime-package -R crossly-dev/crossly-sublime
```

## Features

- **Validation and completion (with LSP-json).** The schemas ship inside the package and are contributed to LSP-json through `sublime-package.json`, so they work offline:

  | File | Schema |
  |---|---|
  | `*.crossly-recipe.json`, `crossly-recipes/recipes/**/*.json` | [`automation-recipe-v1.json`](https://crossly.net/schemas/automation-recipe-v1.json) |
  | `*.crossly-recipes.json`, `crossly-recipes/recipes/all.json` | [`automation-recipe-bundle-v1.json`](https://crossly.net/schemas/automation-recipe-bundle-v1.json) |
  | `*.crossly-workflow.json` | [`workflow-v1.json`](https://crossly.net/schemas/workflow-v1.json) |

  Completion offers every trigger, condition and action `type` (29, 7 and 42) and their config keys.
- **Did you mean, with a quick fix.** Recipe files are checked on open, on save and as you type. A mistyped type, config key or recipe key is underlined, with an inline annotation such as `/trigger/type "listing.sol" is not a known type (did you mean "listing.sold"?)` and a **Change to "listing.sold"** link that fixes it. Bundles are checked entry by entry. This needs no LSP: the package carries its own recipe validator. A JSON file whose `"$schema"` is `https://crossly.net/schemas/automation-recipe-v1.json` is checked wherever it is.
- **Crossly: Validate Recipe** lists every problem in a quick panel; pick one to jump to it.
- **Hover docs.** Hover a trigger, condition or action `type` for what it does and its config keys; hover a key for its description. All of it comes from the schema.
- **Snippets.** `crossly-recipe`, `crossly-recipe-condition`, `crossly-bundle`, `crossly-trigger`, `crossly-condition`, `crossly-action`. Sublime snippets have no pick lists, so **Crossly: Insert Trigger… / Condition… / Action…** opens a quick panel of every type and inserts the snippet with the one you choose.
- **Tools → Crossly** (and `Crossly:` in the Command Palette): Open Crossly Docs, Create API Token, Open the Recipe Schema, Copy MCP Server Config.

## Crossly MCP server

Sublime Text has no AI assistant or MCP host of its own. **Crossly: Copy MCP Server Config** copies the config for whichever MCP client you use (Claude Desktop, Claude Code, Cursor and others) and shows it in a new tab:

```json
{
  "mcpServers": {
    "crossly": {
      "command": "npx",
      "args": ["-y", "@crossly/mcp"],
      "env": { "CROSSLY_PAT": "<your Crossly API token>" }
    }
  }
}
```

Create the token with **Crossly: Create API Token**. Node.js 20+ is required.

## Settings

**Preferences → Package Settings → Crossly → Settings**:

| Setting | Default | |
|---|---|---|
| `validate_on_save` | `true` | Check recipe files when they are opened or saved. |
| `validate_while_typing` | `true` | Re-check while you type, after `validate_delay_ms` (500). |
| `hover` | `true` | Show hover docs (after `hover_delay_ms`, 150, unless another hover such as LSP-json's is open). |

## Using your recipes

Import a recipe or a bundle into your account with the CLI (`crossly automation import-recipes --payload <file>`) or the `import_automation_recipes` MCP tool; the [Crossly docs](https://crossly.net/docs/api-automation) cover the API. This package never talks to the network or to your account.

A file's `"$schema"` property makes the JSON language server load that URL instead of the bundled copy (that is how LSP-json treats `$schema`). For recipe files that is the live, identical schema. `workflow-v1.json` is not published at its URL yet, so if LSP-json says it cannot load the schema of an exported workflow file, delete its `"$schema"` line: matching by file name keeps working offline.

## Development

The editor-independent code is in `crossly_lib/` (a JSON parser with offsets, the recipe validator, hovers, snippets) and is unit-tested in plain Python; `plugin.py` is the Sublime glue. CI runs all of it on GitHub Actions:

```sh
uvx ruff check .
python -m scripts.gen --check            # sublime-package.json and snippets match schemas/
pip install jsonschema && python -m unittest discover -s tests -t .
uvx --from git+https://github.com/kaste/st_package_reviewer.git st_package_reviewer --package-name Crossly .
```

After a schema update, copy the new file into `schemas/` and run `python -m scripts.gen`.

Releases: bump `__version__` in `crossly_lib/__init__.py`, add a `CHANGELOG.md` section, push a `v<version>` tag. The release workflow checks, packages, attests and attaches `Crossly.sublime-package` to a GitHub Release; Package Control picks up the tag by itself.

## Related

- [crossly-vscode](https://github.com/crossly-dev/crossly-vscode) and [crossly-jetbrains](https://github.com/crossly-dev/crossly-jetbrains): the same features for VS Code and JetBrains IDEs
- [crossly-playground](https://crossly-dev.github.io/crossly-playground/): validate a recipe in the browser
- [crossly-recipes](https://github.com/crossly-dev/crossly-recipes): shared automation recipes

## License

[MIT](https://github.com/crossly-dev/crossly-sublime/blob/main/LICENSE)

---

<p align="center">
  <a href="https://crossly.net"><img src="https://raw.githubusercontent.com/crossly-dev/.github/main/badges/crossly.svg" alt="Crossly"></a>
</p>
<p align="center">
  <b>Crossly</b>: list once, sell everywhere.<br>
  <a href="https://crossly.net">Website</a> · <a href="https://crossly.net/docs">API docs</a> · <a href="https://github.com/crossly-dev/crossly-sdk">SDK</a> · <a href="https://github.com/crossly-dev/crossly-cli">CLI</a> · <a href="https://github.com/crossly-dev/crossly-mcp">MCP</a> · <a href="https://github.com/crossly-dev">All repos</a>
</p>
