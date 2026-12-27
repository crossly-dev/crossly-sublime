# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Bundled `automation-recipe-v1.json` refreshed from https://crossly.net/schemas/: adds the `notify.basecamp` action and updates two hover descriptions.

## [0.1.1] - 2026-11-30

### Fixed

- **Create API Token** opens https://crossly.net/settings/api/tokens/new, the token page itself, instead of the legacy `/settings/developer` redirect.

## [0.1.0] - 2026-11-30

### Added

- JSON Schema validation and completion, offline, through LSP-json: the bundled `automation-recipe-v1.json` for `*.crossly-recipe.json` and `crossly-recipes/recipes/**/*.json`, `automation-recipe-bundle-v1.json` for `*.crossly-recipes.json` and `crossly-recipes/recipes/all.json`, and `workflow-v1.json` for `*.crossly-workflow.json`, contributed in `sublime-package.json`.
- Recipe validation on open, save and while typing, with "did you mean" suggestions for mistyped trigger, condition and action types, config keys and recipe keys, and a one-click quick fix in the inline annotation and the hover. Works without LSP.
- **Crossly: Validate Recipe**, listing the problems in a quick panel.
- Hover documentation for every trigger, condition and action type and its config keys, from the schema.
- Snippets `crossly-recipe`, `crossly-recipe-condition`, `crossly-bundle`, `crossly-trigger`, `crossly-condition`, `crossly-action`, and **Crossly: Insert Trigger / Condition / Action…** with a pick list of every type.
- **Tools > Crossly** menu and Command Palette entries: Open Crossly Docs, Create API Token, Open the Recipe Schema, Copy MCP Server Config.

[0.1.1]: https://github.com/crossly-dev/crossly-sublime/releases/tag/v0.1.1
[0.1.0]: https://github.com/crossly-dev/crossly-sublime/releases/tag/v0.1.0
