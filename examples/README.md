# Examples

These examples show how to configure an MCP host and use the Blender MCP Bridge tools for common interactive and background Blender workflows. They call the typed MCP tools rather than the internal socket protocol.

## Files

- [`codex-config.toml`](codex-config.toml) — Codex `~/.codex/config.toml` server entry. Replace the absolute paths before use.
- [`mcp-host-config.json`](mcp-host-config.json) — generic stdio server JSON shape for MCP hosts that use `mcpServers` configuration. Adapt the field names to your host if needed.
- [`studio-scene-workflow.md`](studio-scene-workflow.md) — build, shade, animate, and save a small scene with typed tools.
- [`background-render-workflow.md`](background-render-workflow.md) — inspect, diagnose, render, and optionally run opt-in Python against a saved `.blend` file.

## Before you start

1. Build and install the add-on package matching your Blender version (`python3 scripts/build_addons.py`).
2. Install the MCP server in a Python 3.11+ environment (`.venv/bin/python -m pip install -e .`).
3. Enable **Blender MCP Bridge** in Blender and confirm the MCP tab reports `Running on 127.0.0.1:9876`.
4. For background jobs, render tools, screenshots, and file export/import, pass explicit absolute paths. Set `BLENDER_EXECUTABLE` in the MCP server environment when `blender` is not on `PATH`.

The add-on generates the shared authentication token in `mcp-settings.json` on first start. Do not edit the token manually unless you regenerate the same value in both places; the MCP server reads the file on every request.

Arbitrary Python tools (`execute_blender_code`, `start_blender_job`, and `execute_blender_code_for_cli`) are disabled by default, require their matching add-on or shared settings opt-in, and require `confirm_unsandboxed=true` per call. They run unsandboxed; see [`docs/security.md`](../docs/security.md) first.
