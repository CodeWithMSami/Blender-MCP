# Settings and operations

## Settings file

The MCP server and Blender add-on share a persisted `mcp-settings.json` in the user's application configuration directory:

```text
<user config directory>/blender_mcp_bridge/mcp-settings.json
```

Current schema:

```json
{
  "auto_run": true,
  "keep_alive": true,
  "allow_python_execution": false,
  "allow_background_python": false
}
```

On Linux the directory uses `$XDG_CONFIG_HOME` or `~/.config`; on macOS it is `~/Library/Application Support`; on Windows it uses `%APPDATA%`. Existing add-on settings in Blender's version-specific configuration folder are imported on first launch. Unknown keys are ignored. Missing values use safe defaults. The add-on writes changes atomically; the MCP server reads the background Python permission each time an execution starts.

## Controls

The same controls appear in the Blender MCP sidebar and the add-on's Preferences.

| Control | Effect |
| --- | --- |
| **Run when enabled** | Start the listener when Blender enables the add-on. Default: on. |
| **Keep alive and restart** | Retry listener startup if its worker thread exits unexpectedly. Retry interval: two seconds. Default: on. |
| **Run** | Set the desired state to running and start the listener. |
| **Stop** | Stop the listener until Run is selected or the add-on is enabled again with auto-run on. |
| **Restart** | Stop and immediately rebind the listener using the current settings. |
| **Allow background Python** | Permit arbitrary code in separate background Blender processes. Default: off. This is shared with the MCP server and is unsandboxed. |

The listener is managed by add-on lifecycle state and a persistent Blender timer. The sidebar is only a status/control surface. It is safe to close the sidebar while the add-on remains enabled.

## Status and logs

The sidebar reports `Running on 127.0.0.1:9876`, `Stopped`, or `Start failed`. Bind and settings errors are also printed to Blender's system console. The MCP process reports connection and protocol failures as tool errors.

## Troubleshooting

### MCP tools fail to connect

1. In Blender, confirm the add-on is enabled and the sidebar says `Running on 127.0.0.1:9876`.
2. Select **Restart** in the MCP tab.
3. Confirm **Keep alive and restart** is enabled.
4. Check Blender's console for a bind error. Another process may own port 9876.
5. Confirm Blender and the MCP process are on the same computer. The socket only binds to loopback.
6. Confirm Codex's `command` points to the installed `.venv` entry point and restart Codex after changing `config.toml`.

### Add-on settings don't appear

Reinstall the package that matches the Blender version, enable **Blender MCP Bridge**, and open **Edit → Preferences → Add-ons** (or the extension's Preferences panel in Blender 4.2+). The sidebar also exposes the current settings.

### Listener says running but tools still time out

Use the **Restart** control, then check the Blender console. A running status confirms that the listener thread was started; it does not prove the MCP process can reach it. Both processes must share the same loopback network namespace.
