# Installation and first run

## Requirements

- Blender 3.0 or newer for the add-on.
- Python 3.11 or newer for the MCP server environment. This Python is independent from Blender's bundled Python.
- Codex or another MCP host that can launch a local stdio server.
- Blender and the MCP server running on the same computer. The add-on listens only on loopback.

## 1. Build the Blender packages

From the project root:

```bash
python3 scripts/build_addons.py
```

This writes two packages under `dist/`:

| Blender version | Package | Install route |
| --- | --- | --- |
| 3.x | `dist/blender_mcp_bridge-0.4.0-blender-3.zip` | **Edit → Preferences → Add-ons → Install…** |
| 4.2+ | `dist/blender_mcp_bridge-0.4.0-blender-4.zip` | **Edit → Preferences → Get Extensions → Install from Disk** |

Enable **Blender MCP Bridge** after installation. The listener starts automatically when **Run when enabled** is on. In the 3D View, press **N** and open the **MCP** tab to see its status and controls.

## 2. Install the MCP server

Use an isolated environment from the project root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
```

On Windows, use `.venv\\Scripts\\python.exe -m pip ...`; the installed launcher is `.venv\\Scripts\\blender-mcp.exe`.

## 3. Register it with Codex

Codex stores user MCP configuration in `~/.codex/config.toml`. Add the following TOML, replacing the example paths with the absolute project path:

```toml
[mcp_servers.blender]
command = "/absolute/path/to/Blender_MCP/.venv/bin/blender-mcp"
args = []
cwd = "/absolute/path/to/Blender_MCP"
# Optional: needed for background file tools if Blender is not on PATH.
env = { BLENDER_EXECUTABLE = "/absolute/path/to/blender" }
# Add only if you want to enable arbitrary code in background Blender.
# env = { BLENDER_MCP_ALLOW_BACKGROUND_PYTHON = "1" }
```

If both environment variables are needed, combine them into one `env` table. The background file summary only requires `BLENDER_EXECUTABLE`; arbitrary background code also requires `BLENDER_MCP_ALLOW_BACKGROUND_PYTHON=1`.

The MCP server is a stdio process; the host starts it. Restart Codex after saving the configuration. Codex also supports adding a local server through its MCP server settings screen.

## 4. Confirm the connection

Check that the Blender MCP tab shows `Running on 127.0.0.1:9876`. In Codex, ask for `get_scene_summary` or `list_scene_objects`. A successful summary returns the active scene name, object count, and render dimensions. These are read-only checks.

## Manual server launch

The registered MCP host normally starts the server automatically. For a local process-level check from the project root, run:

```bash
.venv/bin/blender-mcp
```

This command speaks MCP over stdin/stdout and waits for a host. It is not a command to paste into Blender's Python Console. Stop it with Ctrl+C when running it interactively. Do not run a second manual copy while Codex already owns the configured process.
