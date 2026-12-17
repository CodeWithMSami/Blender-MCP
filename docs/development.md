# Developer guide

This guide describes how to change the MCP server, the Blender add-on, and their shared protocol without crossing Blender's threading boundary or breaking either packaging line.

## Source layout

- `src/blender_mcp/server.py` creates the MCP server and registers capability groups.
- `src/blender_mcp/tools/scene.py`, `objects.py`, and `execution.py` define typed MCP tools by feature.
- `src/blender_mcp/bridge.py` implements the synchronous socket request/reply client.
- `addon/blender_mcp_bridge/__init__.py` is the add-on entry point and owns registration and the socket lifecycle.
- `addon/blender_mcp_bridge/settings.py`, `protocol.py`, and `operations.py` own persisted settings, message validation/framing, and main-thread Blender operations.
- `addon/blender_mcp_bridge/blender_manifest.toml` contains the Blender 4.2+ extension metadata and permissions.
- `scripts/build_addons.py` creates the Blender 3.x and 4.2+ install packages.

See [architecture](architecture.md) for the runtime sequence and [protocol](protocol.md) for the wire contract.

## Add a tool

Every operation has two explicitly paired parts: a typed MCP tool and an allow-listed Blender handler. Keep the public tool description clear about whether it reads or changes the scene.

1. Define a typed function with `@mcp.tool()` in the appropriate module under `src/blender_mcp/tools/`, and register the module in `tools/__init__.py`.
2. Call `request("method_name", params)` with JSON-compatible values.
3. Add the matching `method_name` handler in `addon/blender_mcp_bridge/operations.py`.
4. Validate the inputs again inside the add-on before touching Blender data. MCP schema validation is not a substitute for the local protocol boundary.
5. Keep every `bpy` read and write in `operations.py`, which is invoked by the persistent manager timer on Blender's main thread.
6. Return only JSON-serializable values (strings, numbers, booleans, lists, dictionaries, or `None`).
7. Document inputs, defaults, bounds, result shape, and failure cases in `docs/tool-reference.md` and the internal request in `docs/protocol.md`.
8. Rebuild both Blender packages and follow the [release checklist](release-checklist.md) when preparing a release.

Example shape:

```python
# src/blender_mcp/server.py
@mcp.tool()
def get_object_location(name: str) -> dict:
    """Read the location of an object by exact scene name."""
    return request("get_object_location", {"name": name})
```

```python
# addon/blender_mcp_bridge/__init__.py, inside _handle
if method == "get_object_location":
    name = str(params.get("name", ""))
    obj = bpy.context.scene.objects.get(name)
    if obj is None:
        raise ValueError("The named object does not exist in the active scene.")
    return {"name": obj.name, "location": [float(v) for v in obj.location]}
```

## Change the local protocol

The protocol is JSON Lines over one TCP connection per request. Preserve the request ID in every success and error response. Do not make socket worker threads call Blender APIs. Keep request sizes and operation time bounded. A protocol change should update both endpoints in the same feature branch and increment the major version if existing clients become incompatible.

## Change add-on preferences or lifecycle

Persist user-selected behavior through `SETTINGS` and `mcp-settings.json`; keep current-process status in `STATE`. Add UI properties to `BLENDERMCP_AddonPreferences` and expose the relevant control in `BLENDERMCP_PT_panel`. Preference update callbacks should persist the JSON state and should not perform long-running Blender work. The manager timer owns automatic restart behavior. Update `docs/settings-and-operations.md` whenever a setting, default, or lifecycle transition changes.

## Run and inspect during development

- Install the edited add-on package into the Blender version being used. Rebuild archives after editing the add-on; editing source files does not update an already-installed copy.
- Use the MCP tab's status and **Restart** control after updating the add-on.
- Use read-only MCP tools first (`get_scene_summary`, `list_scene_objects`) before scene-changing operations.
- `execute_blender_code` is disabled by default and runs unsandboxed. Use it only when explicitly requested and after reviewing the code and the security notes.
- For process-level MCP protocol inspection, run `.venv/bin/blender-mcp` from a terminal and connect an MCP Inspector or compatible host configured for stdio. Avoid running a manual server process while the normal host already manages one.

## Manual acceptance record

Record real results rather than assuming a platform works from static inspection. For each tested Blender line, capture the Blender version, operating system, installed package name, listener status, and outcomes for:

1. Add-on enable and automatic listener startup.
2. Sidebar close/reopen and `.blend` file load while the listener remains active.
3. Settings persistence after Blender restart.
4. Read-only tool calls.
5. One scene-changing tool call and the resulting scene state.

Compatibility versions not listed in release notes as tested should be treated as declared targets that still need manual confirmation.
