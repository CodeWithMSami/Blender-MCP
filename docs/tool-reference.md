# MCP tool reference

The server exposes twelve tools. Interactive arbitrary Python execution requires the Blender add-on setting **Allow Python execution**. Background arbitrary Python execution requires **Allow background Python** in Blender MCP Preferences or `"allow_background_python": true` in the shared settings file. Resources and prompts are not currently exposed.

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

## `execute_blender_code_for_cli`

Runs Python in a separate background Blender process after opening the specified `.blend` file. It does not save the file automatically. The supplied code is unsandboxed and can still save the file, access other files, or use the network.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `blend_file` | string | — | Existing `.blend` file path. |
| `code` | string | — | Non-empty Python source, at most 100,000 UTF-8 bytes. |
| `blender_executable` | string or null | null | Executable path; otherwise `BLENDER_EXECUTABLE` or `blender` on `PATH` is used. |
| `timeout_seconds` | integer | `120` | From 1 through 3600 seconds. On timeout the background Blender process is killed. |

Enable **Allow background Python** to use this tool. The shared `mcp-settings.json` is read by the MCP server and Blender add-on. The result includes the Blender version, captured stdout/stderr, truncation flags, and a JSON-safe `result` value if the script assigned to `result`. Output capture is limited to 100,000 characters per stream. The response reports `saved_automatically: false`; the tool itself does not save, but user code can explicitly call Blender save operations.

Example code:

```python
result = {
    "scene_names": [scene.name for scene in bpy.data.scenes],
    "object_count": len(bpy.data.objects),
}
```

## `start_blender_job`

Starts Python against an existing `.blend` file and returns a job ID immediately. The same **Allow background Python** setting required by `execute_blender_code_for_cli` must be enabled. At most eight jobs may run at once; each job has a timeout from 1 to 3600 seconds.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `blend_file` | string | — | Existing `.blend` file path. |
| `code` | string | — | Non-empty Python source, at most 100,000 UTF-8 bytes. |
| `blender_executable` | string or null | null | Executable path; otherwise `BLENDER_EXECUTABLE` or `blender` on `PATH` is used. |
| `timeout_seconds` | integer | `120` | From 1 through 3600 seconds. |

The initial result includes `job_id` and `state: "running"`. Job records are held in memory for the lifetime of the MCP server; completed records may be pruned once the 64-record limit is reached.

For optional progress, call `mcp_progress(fraction, message)` from the submitted code. The fraction is clamped to the range 0–1, and the message is limited to 1,000 characters. For example:

```python
import time

mcp_progress(0.25, "Preparing scene")
time.sleep(0.5)
mcp_progress(0.75, "Finishing")
result = {"done": True}
```

## `get_blender_job_status`

Polls a job by ID. The result includes its state, latest reported progress, message, and elapsed seconds. Terminal states are `completed`, `failed`, and `cancelled`. Completed jobs also return the execution result; failed jobs return an error message.

| Input | Type | Constraints |
| --- | --- | --- |
| `job_id` | string | ID returned by `start_blender_job`. |

## `cancel_blender_job`

Requests termination of a running job's Blender process. Poll `get_blender_job_status` until it reports `cancelled`; the cancellation response may still report `running` while the process exits. Calling cancel for a completed job returns its current terminal state without changing the result.

| Input | Type | Constraints |
| --- | --- | --- |
| `job_id` | string | ID returned by `start_blender_job`. |

## `get_blendfile_summary_datablocks`

Opens an existing `.blend` file in background Blender and returns its Blender version, scene names, object totals by type, counts of major data-blocks, active scene, and render resolution. It runs a fixed read-only summary script, does not save changes, and does not require background Python opt-in.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `blend_file` | string | — | Existing `.blend` file path. |
| `blender_executable` | string or null | null | Executable path; otherwise `BLENDER_EXECUTABLE` or `blender` on `PATH` is used. |

## `render_viewport_to_path`

Starts a full scene render of an existing `.blend` file in background Blender and returns a pollable job ID. The render uses the file's active scene camera and saved render settings, writes PNG only, does not save the `.blend` file, and uses a fixed script that does not require background Python opt-in. Poll `get_blender_job_status` for completion details.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `blend_file` | string | — | Existing `.blend` file path. |
| `output_path` | string | — | `.png` path in an existing directory. |
| `blender_executable` | string or null | null | Executable path; otherwise `BLENDER_EXECUTABLE` or `blender` on `PATH` is used. |
| `timeout_seconds` | integer | `300` | From 1 through 3600 seconds. |
| `overwrite` | boolean | `false` | Existing output is refused unless set to `true`. |

## `render_thumbnail_to_path`

Starts a proportional low-resolution PNG render capped to `max_dimension`. It preserves the scene aspect ratio and caps Cycles samples at 16. Output protection, timeout, and job behavior match `render_viewport_to_path`.

| Input | Type | Default | Constraints |
| --- | --- | --- | --- |
| `blend_file` | string | — | Existing `.blend` file path. |
| `output_path` | string | — | `.png` path in an existing directory. |
| `blender_executable` | string or null | null | Executable path; otherwise `BLENDER_EXECUTABLE` or `blender` on `PATH` is used. |
| `timeout_seconds` | integer | `120` | From 1 through 3600 seconds. |
| `overwrite` | boolean | `false` | Existing output is refused unless set to `true`. |
| `max_dimension` | integer | `512` | From 64 through 2048 pixels. |

## Errors

Invalid values, missing objects, unsupported internal methods, unavailable Blender listener, malformed responses, request-ID mismatches, and timeouts are returned as tool errors. A transport failure usually means Blender is closed, the add-on is disabled/stopped, the port is unavailable, or the MCP process cannot reach the Blender listener.

## Examples to request from an MCP host

- “Summarize the active Blender scene.”
- “List the objects and their transforms.”
- “Create a cube named `Review Cube` with size 1.5 at `[0, 0, 1]`.”
- “Move `Review Cube` to `[2, 0, 1]`.”
- “Summarize the data blocks in `/path/to/project.blend`.”
- “In background Blender, inspect `/path/to/project.blend` and return the scene names.”


## `execute_blender_code`

Runs Python in the active Blender process. Input is a `code` string of at most 100,000 UTF-8 bytes. The add-on preference **Allow Python execution** must be enabled (off by default). The returned object contains captured `stdout`, `stderr`, truncation flags, and a JSON-safe `result` value if the script assigned to `result`.

Execution is unsandboxed and can modify or delete Blender data and files, access the network, or hang Blender. Use only for code explicitly requested by the user and only with a trusted MCP client. See [Security](security.md).

Assign a JSON-compatible value to `result` to return structured data:

```python
result = {"objects": [obj.name for obj in bpy.context.scene.objects]}
```
