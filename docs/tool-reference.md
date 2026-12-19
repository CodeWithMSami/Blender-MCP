# MCP tool reference

The server exposes 81 typed MCP tools organized by Blender capability. Interactive arbitrary Python execution requires **Allow Python execution** and a per-call `confirm_unsandboxed=true`. Background arbitrary Python requires **Allow background Python** and the same per-call confirmation. Resources and prompts are not currently exposed.

## Safety labels

Tool metadata distinguishes read-only tools, mutations, destructive operations, and external/file or process operations. Destructive, file, render, screenshot, import/export, and unsandboxed execution tools need deliberate inputs. Existing outputs are protected unless an `overwrite=true` argument is supplied where the tool offers one.

## Scene and Blender inspection

- `get_blender_info` — connected Blender runtime, Python/platform details, binary path, background state, and compatibility flags.
- `get_scene_summary` — active scene name, object count, and render dimensions.
- `list_scenes` — scenes, object counts, active state, camera, timeline, and engine.
- `get_scene_details` — scene collections, world, camera, units, timeline, and render settings.
- `get_scene_inventory` — bounded project-wide data-block inventory.
- `get_file_info` — open file path, saved/dirty state, size, and Blender file version.

## Objects and collections

- `list_scene_objects`, `get_object_details`, `get_selected_objects`, `select_objects` — inspect and select scene objects.
- `create_cube`, `duplicate_object`, `rename_object`, `delete_object` — create and manage objects.
- `move_object`, `set_object_transform`, `set_object_visibility`, `set_object_parent` — transform, visibility, and hierarchy changes.
- `list_collections`, `create_collection`, `delete_collection` — collection lifecycle.
- `move_object_to_collection`, `unlink_object_from_collection` — collection membership.

## Geometry and edit operations

- `create_primitive` — pure-Python stable mesh generators for plane, cube, UV sphere, Icosphere, cylinder, cone, and torus.
- `get_mesh_info` — bounded mesh and optional geometry inspection.
- `set_mesh_vertex` — set a vertex coordinate.
- `add_mesh_geometry`, `add_mesh_edges` — append bounded geometry and edges.
- `delete_mesh_vertices`, `delete_mesh_edges`, `delete_mesh_faces` — bounded mesh deletion.
- `mesh_operation` — subdivide, triangulate, recalculate normals, remove doubles, bevel, or extrude faces.
- `set_object_mode` — switch between interactive OBJECT and EDIT mode.

All mesh inputs are bounded and indices are validated against the current mesh. Geometry operations use Blender's main-thread add-on queue.

## Materials and nodes

- `list_materials`, `create_material`, `update_material`, `delete_material` — material lifecycle and Principled BSDF properties.
- `assign_material` — assign to an object or selected zero-based mesh face indices.
- `list_material_nodes` — nodes, inputs/outputs, and links.
- `add_material_node`, `remove_material_node` — node lifecycle.
- `set_material_node_input`, `connect_material_nodes` — node values and graph links.

Material node names and type ids are not guessed by the MCP server; `list_material_nodes` identifies the available nodes and socket names.

## Modifiers

- `list_modifiers` — inspect modifier types and common settings.
- `add_modifier` — add a modifier with validated settings.
- `set_modifier_settings` — update a bounded allow-list of JSON-compatible modifier properties.
- `apply_modifier` — apply with a version-compatible object context.
- `remove_modifier` — remove without applying.

## Lights, cameras, world, and render settings

- `list_lights`, `create_light`, `configure_light` — create and configure POINT, SUN, SPOT, and AREA lights.
- `list_cameras`, `create_camera`, `configure_camera`, `aim_camera`, `set_active_camera` — camera and aiming operations.
- `get_world_settings`, `set_world_background` — inspect/configure world Background nodes.
- `get_render_settings`, `set_render_settings` — engine, resolution, format, transparency, and samples.
- `capture_screenshot` — capture an interactive Blender window to PNG with overwrite protection.

`capture_screenshot` fails in background Blender because no interactive window exists.

## Animation and timeline

- `create_keyframe` — location, Euler/quaternion/axis-angle rotation, scale, visibility, or color keyframes.
- `list_animation` — action and f-curve/keyframe inspection.
- `delete_keyframe`, `clear_animation` — remove keyframes or animation data.
- `set_animation_interpolation` — set interpolation for an object's keyframes.
- `get_scene_timeline`, `set_scene_timeline` — frame range, current frame, FPS, and base FPS.

The frame and data-path ranges are validated in the add-on. Animation API shapes vary across Blender lines and are surfaced through bounded summaries.

## Project files

- `save_blend_file` — save the open project or save-as with explicit overwrite protection.
- `open_blend_file` — open a `.blend`; scripts are disabled and unsaved changes require `discard_unsaved=true`.
- `export_scene` — GLB, glTF, FBX, OBJ, or USD export with format/operator compatibility fallbacks.
- `import_scene` — GLB, glTF, FBX, OBJ, or USD import.

Paths are expanded and converted to absolute paths. Save/export paths require an existing parent directory and supported extension. Import files must exist. Open/save operations do not silently ignore operator failures.

## Background Blender files and jobs

These tools do not use the interactive JSON socket. They start or poll separate Blender processes directly from `src/blender_mcp/background.py` and `src/blender_mcp/jobs.py`.

- `get_blendfile_summary_datablocks` — fixed read-only `.blend` summary; no save and no Python opt-in.
- `get_blendfile_diagnostics` — fixed read-only external-reference, library, file metadata, and missing-file inspection.
- `execute_blender_code_for_cli` — unsandboxed Python against a `.blend` in a separate background process.
- `start_blender_job` — start a background Python job and return a job ID.
- `get_blender_job_status` — poll progress/result/error/cancellation state.
- `cancel_blender_job` — request termination of a running process.
- `render_viewport_to_path` — fixed-script full PNG render.
- `render_thumbnail_to_path` — fixed-script proportional thumbnail PNG render, with a 64–2048 largest-dimension limit and Cycles sample cap of 16.

Background jobs require a resolved Blender executable (`blender_executable`, `BLENDER_EXECUTABLE`, or `blender` on `PATH`). Blend files must exist and use `.blend`. Arbitrary background code is at most 100,000 UTF-8 bytes, uses at most 100,000 characters per captured stream, and runs with `--factory-startup --disable-autoexec`. It does not save the `.blend` automatically. Read-only diagnostics and summary scripts do not require the background Python opt-in.

## Privileged Python execution

`execute_blender_code` runs in the connected interactive Blender process. `execute_blender_code_for_cli` and `start_blender_job` run in background Blender processes. Both privilege classes require:

1. the matching add-on/shared setting opt-in;
2. `confirm_unsandboxed=true` on the MCP call;
3. an explicit user request reviewed by the caller.

Python is unsandboxed, can modify or delete Blender data/files and access the network, and is not a security boundary. Assign JSON-compatible data to `result` for structured output. Infinity/NaN values are converted to safe representations where applicable.

## Background job lifecycle

A job starts in `running` state and transitions to `completed`, `failed`, or `cancelled`. `progress` is a 0–1 value and `message` is bounded to 1,000 characters. Scripts may call `mcp_progress(fraction, message)`. The job timeout is 1–3600 seconds. The server allows eight active jobs and retains 64 job records, pruning completed records after the limit.

## Errors

Invalid values, missing files/objects, unsupported internal methods, authentication failures, unavailable Blender, malformed responses, request-ID mismatches, main-thread timeouts, and process timeouts are surfaced as tool errors. A transport failure normally means the add-on is stopped/disabled, the host/port changed, the shared auth token is stale, or Blender is unavailable.

## MCP host examples

- “Summarize the active Blender scene and runtime.”
- “List selected objects, collections, materials, and modifiers.”
- “Create a UV sphere and assign a Principled BSDF material.”
- “Add a camera and two lights, then set the timeline to 1–96 frames.”
- “Save `/absolute/path/to/project.blend`, export GLB, and return file information.”
- “Inspect and diagnose `/absolute/path/to/project.blend`.”
- “Render a 512-pixel thumbnail with overwrite protection.”
