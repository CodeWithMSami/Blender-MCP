# Blender MCP Bridge

A local Model Context Protocol server for Blender 3.0 and newer. The MCP process runs outside Blender; a Blender add-on owns the local scene bridge and keeps Blender API access on Blender's main thread.

The listener binds to `127.0.0.1:9876` and exposes scene operations plus opt-in Python execution. Python execution is disabled by default; when enabled, code runs unsandboxed inside Blender. The current release is **0.3.1**.

## Quick start

1. Build the matching Blender add-on archive: `python3 scripts/build_addons.py`.
2. Install `dist/blender_mcp_bridge-0.3.1-blender3.zip` in Blender 3.x via **Preferences → Add-ons → Install…**, or `dist/blender_mcp_bridge-0.3.1.zip` in Blender 4.2+ via **Preferences → Get Extensions → Install from Disk**. Enable **Blender MCP Bridge**.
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

There is no arbitrary script runner, delete operation, or screenshot tool in this release.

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
