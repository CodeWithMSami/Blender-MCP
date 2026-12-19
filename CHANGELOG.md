# Changelog

Notable changes are recorded here. This project follows Semantic Versioning; release tags use the form `vMAJOR.MINOR.PATCH`.

## [Unreleased]

- Expand the MCP/add-on surface to 81 typed tools across scenes, objects, collections, primitives, mesh editing, materials and nodes, modifiers, lights/cameras/world, animation/timeline, rendering/screenshots, files/import/export, and system inspection.
- Add runtime Blender-version and capability detection plus 3.x/4.x compatibility wrappers.
- Add shared authentication tokens, bounded protocol payloads, main-thread operation dispatch, and explicit unsandboxed Python confirmation.
- Add blend-file diagnostics and bounded background-executable/privilege handling.
- Add fake-Blender and end-to-end fake executable test coverage, plus practical MCP host and scene/render workflow examples.
- Preserve background PNG rendering for full scenes and bounded thumbnails with overwrite protection, timeout, cancellation, and progress reporting.

## [0.6.1] - 2026-12-19

- Release the 0.6.1 Blender 3.x and 4.2+ patch packages.
- Fix add-on re-enable/disable lifecycle cleanup and guard registration against duplicate or partially missing Blender RNA classes.
- Fix Blender 3.6 light and camera object creation using positional object data.
- Convert Blender vectors and node socket defaults to JSON-compatible arrays in material/node responses.
- Verify real Blender 3.6.23 import, registration, authenticated socket response, and lifecycle behavior.
- Add Blender 3.6 API compatibility and JSON serialization regression coverage.
- Clarify the interactive socket versus background-process tool boundary in the documentation.

## [0.5.0] - 2026-12-17

- Add asynchronous background Blender jobs with progress reporting, status polling, timeout, cancellation, and bounded job retention.
- Add a shared `allow_background_python` setting, disabled by default, exposed in Blender MCP Preferences and the sidebar.
- Remove the environment-variable opt-in for background Python and migrate existing add-on settings to a version-independent shared file.
- Launch background Blender with factory startup so user add-ons do not load in isolated jobs.
- Verify background summaries, Python execution, progress, completion, and cancellation with Blender 3.6.23.
- Test worker startup failures, malformed progress data, settings defaults, and opt-in behavior.

## [0.4.0] - 2026-12-17

- Add background `.blend` Python execution with a separate environment opt-in, timeout, and bounded logs.
- Add a background `.blend` data-block summary that does not save the file.
- Name add-on archives with the bridge version and Blender major version.
- Add tests for background process validation, timeout, output bounds, and tool registration.

## [0.3.1] - 2026-12-17

- Document the required feature → dev → docs → dev → main development flow.
- Require branch-list and working-tree checks before branch operations.
- Clarify the feature implementation, testing, fixes, documentation, and publishing sequence.

## [0.3.0] - 2026-12-17

- Add opt-in `execute_blender_code` for Python in the connected Blender session.
- Split MCP tools and Blender add-on settings, protocol, and operation handling into focused modules.
- Include nested add-on modules in both Blender 3.x and extension packages.
- Document that Python execution is disabled by default and unsandboxed when enabled.

## [0.2.2] - 2026-12-17

- Add a grouped backlog of Blender Lab MCP capabilities with proposed feature branch names and implementation notes.
- Make explicit which official capabilities are already present in the custom build and which remain planned.

## [0.2.1] - 2026-12-17

- Add comprehensive architecture, installation, tool, protocol, operations, security, and compatibility documentation.
- Add a developer guide for extending MCP tools, the socket protocol, and add-on lifecycle code.
- Define a local Git Flow workflow and release/versioning rules.
- No MCP tool or socket behavior changes in this documentation release.

## [0.2.0] - 2026-12-17

- Add persistent add-on runtime management with auto-run, keep-alive, Run/Stop, and Restart controls.
- Persist add-on settings in Blender's user configuration directory.
- Add matching controls to the MCP sidebar and add-on Preferences.

## [0.1.0] - 2026-12-17

- Initial local Blender MCP server and add-on bridge.
- Add scene summary, object listing, cube creation, and object movement tools.
