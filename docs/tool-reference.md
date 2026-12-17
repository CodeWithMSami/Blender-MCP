# MCP tool reference

The server exposes five tools. Arbitrary Python execution requires explicit enablement in the Blender add-on settings. Resources and prompts are not currently exposed.

## `get_scene_summary`

Returns summary information for the active scene.

**Inputs:** none.

**Result:**

```json
{
  "scene": "Scene",
  "object_count": 3,
  "render_resolution": [1920, 1080]
}
```

## `list_scene_objects`

Lists objects in the active scene. Each result contains `name`, `type`, `location`, `rotation_euler`, and `scale`. Transform values are in Blender units and radians as supplied by Blender.

**Inputs:** none.

## `create_cube`

Creates and links a cube mesh into the active scene collection.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `name` | string | `MCP Cube` | 1–128 characters after trimming. Blender may suffix duplicate object names. |
| `size` | number | `2.0` | Finite and from 0.01 through 1000 Blender units. |
| `location` | number[3] | `[0, 0, 0]` | Three finite coordinates, each within ±1,000,000. |

**Example request:**

```json
{"name":"Review Cube","size":1.5,"location":[0,0,1]}
```

**Result:** the created object's actual name, type, and location.

## `move_object`

Sets the location of an existing object in the active scene. The lookup is by exact object name.

| Input | Type | Constraints |
| --- | --- | --- |
| `name` | string | Must match an object in the active scene. |
| `location` | number[3] | Three finite coordinates, each within ±1,000,000. |

**Result:** the object's name and new location.

## Errors

Invalid values, missing objects, unsupported internal methods, unavailable Blender listener, malformed responses, request-ID mismatches, and timeouts are returned as tool errors. A transport failure usually means Blender is closed, the add-on is disabled/stopped, the port is unavailable, or the MCP process cannot reach the Blender listener.

## Examples to request from an MCP host

- “Summarize the active Blender scene.”
- “List the objects and their transforms.”
- “Create a cube named `Review Cube` with size 1.5 at `[0, 0, 1]`.”
- “Move `Review Cube` to `[2, 0, 1]`.”


## `execute_blender_code`

Runs Python in the active Blender process. Input is a `code` string of at most 100,000 UTF-8 bytes. The add-on preference **Allow Python execution** must be enabled (off by default). The returned object contains captured `stdout`, `stderr`, truncation flags, and a JSON-safe `result` value if the script assigned to `result`.

Execution is unsandboxed and can modify or delete Blender data and files, access the network, or hang Blender. Use only for code explicitly requested by the user and only with a trusted MCP client. See [Security](security.md).

Assign a JSON-compatible value to `result` to return structured data:

```python
result = {"objects": [obj.name for obj in bpy.context.scene.objects]}
```
