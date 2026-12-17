# Security model

## Trust boundary

This project is designed for a local Blender session on the same machine as the MCP host. The add-on binds only to `127.0.0.1`; it does not listen on public or LAN interfaces. The add-on currently has no authentication token because the listener is loopback-only. Do not change the bind address to `0.0.0.0` without adding an authentication and threat model.

## Tool scope

The default MCP server exposes scene inspection and explicit object operations. Arbitrary Python execution is available through `execute_blender_code` only after the user enables **Allow Python execution** in the add-on settings. The setting defaults to off and is persisted in `mcp-settings.json`.

When enabled, Python runs unsandboxed inside Blender with access to `bpy` and the normal Python environment. It can change or delete scene data, read or write files, access the network, or hang Blender. Output is bounded, but execution itself has no sandbox or safe interruption. Only enable it for trusted MCP clients and run code when the user explicitly asks.

## Data handling

- Scene data returned by tools includes object names, types, and transforms. Treat those values as potentially sensitive project information.
- The add-on settings file contains only run preferences; it stores no credentials.
- MCP protocol messages and Blender errors are exchanged locally over loopback.
- Do not print MCP protocol traffic to stdout from the stdio server; stdout is reserved for MCP framing. Use stderr/logging for diagnostics.

## Safe extension points

For every new tool:

1. Keep the server schema narrow and typed.
2. Validate names, paths, ranges, and sizes at the add-on boundary too.
3. Add the operation to the internal allow-list instead of adding general-purpose Python evaluation.
4. Keep all Blender data access on Blender's main thread.
5. Document whether it reads or changes the scene and what side effects it can have.
