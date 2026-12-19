# Security model

## Trust boundary

This project is designed for a local Blender session on the same machine as the MCP host. The add-on defaults to `127.0.0.1`; it does not listen on public or LAN interfaces by default. The add-on and MCP process share a generated, 32-byte URL-safe auth token stored in `mcp-settings.json`. Socket requests are constant-time checked. Changing the host away from loopback is unsafe and should be done only with a complete network threat model.

The settings file must remain private. The add-on creates its directory with restrictive permissions where the operating system supports them and atomically writes the JSON file with restrictive file permissions.

## Tool scope

The default MCP server exposes scene inspection and explicit object operations. Arbitrary Python execution is available through `execute_blender_code` only after the user enables **Allow Python execution** in the add-on settings. The setting defaults to off and is persisted in `mcp-settings.json`.

When enabled, Python runs unsandboxed inside Blender with access to `bpy` and the normal Python environment. Every call must set `confirm_unsandboxed=true` after the exact code has been reviewed. It can change or delete scene data, read or write files, access the network, or hang Blender. Output is bounded, but execution itself has no sandbox or safe interruption. Only enable it for trusted MCP clients and run code when the user explicitly asks.

Background file summary opens the selected `.blend` file with Blender's `--disable-autoexec` option and runs a fixed read-only query without saving. `execute_blender_code_for_cli` is a separate unsandboxed capability; it is disabled unless **Allow background Python** is enabled in the shared `mcp-settings.json` from Blender MCP Preferences. When enabled, its Python can modify data and files, save the `.blend` file explicitly, or access the network. The runner kills its Blender process on timeout, but this is not a Python sandbox. Set `BLENDER_EXECUTABLE` or pass an executable path to select the Blender binary. Blender documents its command-line Python, auto-execution, and argument-passing options in the [official command-line reference](https://docs.blender.org/manual/en/3.0/advanced/command_line/arguments.html).

## Data handling

- Scene data returned by tools includes object names, types, and transforms. Treat those values as potentially sensitive project information.
- The shared settings file contains run preferences; it stores no credentials.
- MCP protocol messages and Blender errors are exchanged locally over loopback.
- Do not print MCP protocol traffic to stdout from the stdio server; stdout is reserved for MCP framing. Use stderr/logging for diagnostics.

## Safe extension points

For every new tool:

1. Keep the server schema narrow and typed.
2. Validate names, paths, ranges, and sizes at the add-on boundary too.
3. Add the operation to the internal allow-list instead of adding general-purpose Python evaluation.
4. Keep all Blender data access on Blender's main thread.
5. Document whether it reads or changes the scene and what side effects it can have.
