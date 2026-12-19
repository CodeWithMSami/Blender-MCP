# Blender MCP Bridge

A local Model Context Protocol server for Blender 3.0 and newer. Version compatibility is declared by runtime detection and packaging; real Blender releases still require manual verification. The MCP process runs outside Blender; a Blender add-on owns the local scene bridge and keeps Blender API access on Blender's main thread.

The server provides 81 typed tools for scene/object/collection management, geometry, materials/nodes, modifiers, lights/cameras/world, animation, rendering/screenshots, file import/export, diagnostics, and opt-in privileged Python execution. It also provides background `.blend` file tools with progress reporting and cancellation. Both interactive and background arbitrary Python are disabled by default and can be enabled in Blender MCP add-on Preferences. Both execution modes are unsandboxed. The current release is **0.6.0**.

## Quick start

1. Build the matching Blender add-on archive: `python3 scripts/build_addons.py`.
2. Install `dist/blender_mcp_bridge-0.6.0-blender-3.zip` in Blender 3.x via **Preferences → Add-ons → Install…**, or `dist/blender_mcp_bridge-0.6.0-blender-4.zip` in Blender 4.2+ via **Preferences → Get Extensions → Install from Disk**. Enable **Blender MCP Bridge**.
3. Install the server from the project root:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install --upgrade pip
   .venv/bin/python -m pip install -e .
   ```

4. Add the server to Codex's `~/.codex/config.toml`:

   ```toml
   [mcp_servers.blender]
   command = "/absolute/path/to/Blender_MCP/.venv/bin/blender-mcp"
   args = []
   cwd = "/absolute/path/to/Blender_MCP"
   ```

5. Restart Codex. Check Blender's MCP tab for `Running on 127.0.0.1:9876`, then ask Codex to summarize the scene.

For Windows paths, use `.venv\\Scripts\\python.exe` and `.venv\\Scripts\\blender-mcp.exe`. `uv` is optional. See [installation](docs/installation.md) for full steps.

## Current tools

- `get_scene_summary` — read active scene name, object count, and render dimensions.
- `list_scene_objects` — read object names, types, and transforms.
- `create_cube` — create a cube with bounded size and location values.
- `move_object` — set the location of a named object.
- `execute_blender_code` — opt-in Python execution in the open Blender session.
- `execute_blender_code_for_cli` — opt-in Python execution against a `.blend` file in a separate background Blender process.
- `start_blender_job`, `get_blender_job_status`, `cancel_blender_job` — run and manage long background tasks; scripts can report progress with `mcp_progress(fraction, message)`.
- `get_blendfile_summary_datablocks` — read scene and major data-block counts from a `.blend` file in background mode.
- `render_viewport_to_path`, `render_thumbnail_to_path` — render saved `.blend` files to PNG through pollable background jobs with overwrite protection.

Background execution requires a Blender executable. Pass its path to the tool or set `BLENDER_EXECUTABLE` in the MCP server environment. It does not save the file automatically. See [security](docs/security.md) and the [tool reference](docs/tool-reference.md) before enabling arbitrary code.

## Documentation

- [Architecture and request lifecycle](docs/architecture.md)
- [Developer guide](docs/development.md)
- [Official Blender MCP feature roadmap](docs/official-feature-roadmap.md)
- [Installation and first run](docs/installation.md)
- [MCP tool reference](docs/tool-reference.md)
- [Local socket protocol](docs/protocol.md)
- [Settings, controls, and troubleshooting](docs/settings-and-operations.md)
- [Security model](docs/security.md)
- [Blender and Python compatibility](docs/compatibility.md)
- [Release checklist](docs/release-checklist.md)
- [Contributing](CONTRIBUTING.md)
- [Git branch and release workflow](docs/git-workflow.md)
- [Changelog](CHANGELOG.md)
