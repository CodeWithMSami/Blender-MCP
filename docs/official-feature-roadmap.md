# Blender Lab MCP feature roadmap

This backlog tracks capabilities from Blender Lab's official [MCP Server page](https://www.blender.org/lab/mcp-server/) and [official source/tool list](https://projects.blender.org/lab/blender_mcp/src/branch/main/readme_tools.rst) that we may add to this separate custom MCP project. The official source list can change; recheck it when starting a feature.

The roadmap groups related capabilities, but each item has its own proposed `feature/<name>` branch so work can be implemented and reviewed one capability at a time.

## Current custom-build baseline

These capabilities are already in our project and are not backlog items:

- MCP stdio server and local socket connection to the Blender add-on.
- `get_scene_summary` and `list_scene_objects` for basic read-only scene inspection.
- `create_cube` and `move_object` for limited, typed scene changes.
- Add-on auto-run, keep-alive/restart, Run/Stop controls, and persisted settings.
- Blender 3.x legacy add-on package and Blender 4.2+ extension package.

The v0.6.0 custom build exposes 81 MCP tools across scene/objects/collections, primitive and mesh editing, materials/nodes, modifiers, lights/cameras/world, animation/timeline, rendering/screenshots, files/import/export, background jobs, fixed diagnostics, and privileged Python execution. Per-run approval is implemented as `confirm_unsandboxed=true` plus global opt-ins. Screenshots and UI-layout snapshots are partial and interactive-only; Blender interface navigation and bundled API/manual search remain planned.

## Planned groups

| ID | Group | Proposed branch | Scope from the official project | Dependencies / notes |
| --- | --- | --- | --- | --- |
| F01 | Interactive Python execution | `feature/python-execution` | Add `execute_blender_code` for code in the connected interactive Blender session. | Implemented in v0.3.0. Disabled by default, opt-in through add-on settings, bounded input/output, and documented as unsandboxed. |
| F02 | Background and file-based operations | `feature/background-blendfile` | Add `execute_blender_code_for_cli` and `get_blendfile_summary_datablocks` for `.blend` files opened in a background Blender process. | Implemented in v0.4.0. Python execution requires the shared **Allow background Python** setting; the summary is read-only. |
| F03 | Scene and object analysis | `feature/scene-analysis` | Add detailed object summaries, collection/object hierarchy, broader data-block details, and scene use-case guesses (`get_object_detail_summary`, `get_objects_summary`, `get_blendfile_summary_usage_guess`). | Builds on the basic interactive summary/list and F02 background data-block counts. Keep responses bounded for large scenes. |
| F04 | Blend-file diagnostics | `feature/blendfile-diagnostics` | Report missing external references, linked-library trees, and blend-file path/save/age/backup information. Include background variants where appropriate. | Implemented in v0.6.0 as `get_blendfile_diagnostics` with bounded references/libraries and file metadata. |
| F05 | Rendering | `feature/rendering` | Add full render output and thumbnail rendering (`render_viewport_to_path`, `render_thumbnail_to_path`). | Implemented: PNG-only output, explicit overwrite protection, fixed background script, timeout/progress, and no automatic `.blend` save. |
| F06 | Screenshots and UI snapshots | `feature/screenshots` | Return an area or full-window screenshot as image content and expose a JSON description of the Blender window layout/selection. | Interactive PNG screenshot capture is implemented in v0.6.0; MCP image-content and UI layout descriptions remain planned. |
| F07 | Blender interface navigation | `feature/ui-navigation` | Switch workspaces by name or area type and focus the 3D View on an object or its data block. | Interactive Blender only; fail clearly when the requested workspace, area, object, or data block is absent. |
| F08 | Blender Python API reference | `feature/api-docs` | Add identifier-based API lookup and full-text search over bundled API docs (`get_python_api_docs`, `search_api_docs`). | Bundle or resolve documentation versions that match the running Blender version. |
| F09 | Blender manual search | `feature/manual-search` | Add full-text search over bundled Blender user manual content (`search_manual_docs`). | Return source section/title and a useful excerpt; keep manual version aligned with Blender releases. |
| F10 | Connection controls | `feature/connection-management` | Add configurable host/port, optional auto-start, active/idle polling intervals, client timeout eviction, and preference-panel start/stop controls. | Our baseline already has fixed loopback, auto-run, keep-alive, and Run/Stop/Restart. Preserve loopback defaults and update both MCP client and add-on settings together. |
| F11 | LLM usage instructions | `feature/prompt-context` | Add concise server instructions/prompts and document how tool results and available Blender docs should guide the model. | Keep instructions accurate, scoped, and consistent with actual tools. Avoid claiming unsupported capabilities. |
| F12 | Distribution and client setup | `feature/mcpb-packaging` | Add a portable `.mcpb` bundle and documented setup for compatible MCP clients, alongside the current source/stdio setup. | Package dependency/version checks and platform-specific launch behavior; keep the local Codex setup working. |
| F13 | Long-job progress and cancellation | `feature/job-progress` | Run long operations as trackable jobs with progress, status polling, cancellation, and cleanup. | Implemented and exercised with Blender 3.6.23 for background Python: optional progress callbacks, polling, completion, timeout, cancellation, and bounded in-memory job records. |
| F14 | Per-run Python review and approval | `feature/python-approval` | Show the exact code to be run and require explicit per-request approval, with a clear result/error record. | Implemented in v0.6.0 through required `confirm_unsandboxed=true` plus global add-on/shared opt-ins; code remains unsandboxed. |

The official source advertises Python execution, scene inspection, rendering, interface navigation, API/manual documentation access, and an add-on/MCP-server split. Its generated tool list gives the operation-level names and background variants. Those details are the source for the scopes above; the proposed branch groupings are our project plan, not Blender's own roadmap.

## Ordered implementation plan

Implement one feature branch at a time using [the required workflow](git-workflow.md): check existing branches, create `feature/<name>` from the latest `dev`, implement, test, fix, then merge it to `dev`; create `docs/<name>` from the updated `dev`, document and merge it to `dev`; finally version and promote `dev` to `main`.

| Order | Feature | Branch | Status |
| --- | --- | --- | --- |
| 1 | Background `.blend` execution and file summaries (F02) | `feature/background-blendfile` | Implemented in v0.4.0. |
| 2 | Long-job progress, polling, and cancellation (F13) | `feature/job-progress` | Implemented in v0.5.0. |
| 3 | Render outputs (F05) | `feature/rendering` | Implemented in v0.6.0. |
| 4 | Viewport screenshots and layout snapshots (F06) | `feature/screenshots` | PNG capture implemented in v0.6.0; MCP image-layout description remains planned. |
| 5 | Per-run code review and approval (F14) | `feature/python-approval` | Implemented in v0.6.0 via confirmation plus global opt-ins. |
| 6 | Scene and object analysis (F03) | `feature/scene-analysis` | Planned. |
| 7 | Blend-file diagnostics (F04) | `feature/blendfile-diagnostics` | Implemented in v0.6.0. |
| 8 | Blender interface navigation (F07) | `feature/ui-navigation` | Planned. |
| 9 | Blender Python API lookup (F08) | `feature/api-docs` | Planned. |
| 10 | Blender manual search (F09) | `feature/manual-search` | Planned. |
| 11 | Connection settings and lifecycle controls (F10) | `feature/connection-management` | Partial baseline exists; remaining controls are planned. |
| 12 | MCP usage instructions (F11) | `feature/prompt-context` | Planned. |
| 13 | Portable MCPB distribution (F12) | `feature/mcpb-packaging` | Planned. |

Before each feature begins, record:

1. The requested scope and out-of-scope behavior.
2. MCP tool names, input/output schemas, and whether a tool changes Blender state.
3. Add-on behavior and Blender-version compatibility target.
4. Error handling, permissions, and output limits.
5. Acceptance checks and documentation updates.

## Safety and compatibility decisions

- Interactive Python execution is opt-in through the add-on; background Python execution is separately opt-in through the shared settings file. Every Python call requires `confirm_unsandboxed=true`. Both are unsandboxed and can delete data or transmit it externally; confirmation and opt-ins do not sandbox code.
- Separate interactive-only operations (screenshots/navigation) from background-safe operations.
- Keep all Blender data access on Blender's main thread for interactive requests.
- Preserve the existing tool set unless a deliberate compatibility change is approved and versioned.
- Record actual Blender versions used for acceptance checks; do not infer tested support from the add-on manifest alone.
