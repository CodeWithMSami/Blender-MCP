# Studio scene workflow (interactive Blender)

This workflow uses the connected interactive Blender session. Start with read-only tools, make typed scene changes, then verify before saving. Tool inputs below use JSON argument shapes; the exact MCP host UI may present them as form fields or as a natural-language request.

## 1. Inspect the open project

Call `get_blender_info`, `get_scene_inventory`, and `list_scene_objects` first. Example prompts:

- "Show the Blender version and runtime details for the connected session."
- "List every object in the active scene with transforms."
- "Summarize the collections and data-block counts in this project."

## 2. Build a small scene

Create a collection, add a primitive, and place it. Example calls:

```json
{
  "tool": "create_collection",
  "arguments": {"name": "Product Shot"}
}
```

```json
{
  "tool": "create_primitive",
  "arguments": {
    "primitive_type": "uv_sphere",
    "name": "Hero Sphere",
    "location": [0, 0, 1],
    "scale": [1.2, 1.2, 1.2],
    "parameters": {"radius": 1.0, "segments": 32, "rings": 16}
  }
}
```

```json
{
  "tool": "move_object_to_collection",
  "arguments": {"object_name": "Hero Sphere", "collection_name": "Product Shot"}
}
```

```json
{
  "tool": "create_primitive",
  "arguments": {
    "primitive_type": "plane",
    "name": "Studio Floor",
    "location": [0, 0, -0.01],
    "parameters": {"size_x": 12, "size_y": 12}
  }
}
```

Create a cube, edit a vertex, add geometry, and apply a modifier:

```json
{
  "tool": "create_cube",
  "arguments": {"name": "Pedestal", "size": 0.8, "location": [0, 0, 0.2]}
}
```

```json
{
  "tool": "set_mesh_vertex",
  "arguments": {"name": "Pedestal", "vertex_index": 0, "location": [-0.45, -0.45, -0.25]}
}
```

```json
{
  "tool": "mesh_operation",
  "arguments": {
    "name": "Pedestal",
    "operation": "bevel",
    "parameters": {"offset": 0.08, "segments": 3}
  }
}
```

```json
{
  "tool": "add_modifier",
  "arguments": {
    "object_name": "Hero Sphere",
    "modifier_type": "SUBSURF",
    "name": "Smooth",
    "settings": {"levels": 2, "render_levels": 2}
  }
}
```

`set_object_mode` switches a mesh to `EDIT` or `OBJECT` mode in interactive Blender when you need Blender's edit-mode UI state. Most mesh edits above work directly on mesh data without entering edit mode.

## 3. Materials and face assignment

Create a material, tune it, and add a texture-style node graph:

```json
{
  "tool": "create_material",
  "arguments": {
    "name": "Hero Blue",
    "base_color": [0.05, 0.25, 0.85, 1.0],
    "metallic": 0.2,
    "roughness": 0.25
  }
}
```

```json
{
  "tool": "assign_material",
  "arguments": {"object_name": "Hero Sphere", "material_name": "Hero Blue"}
}
```

```json
{
  "tool": "update_material",
  "arguments": {
    "material_name": "Hero Blue",
    "emission_color": [0.05, 0.25, 0.85, 1.0],
    "emission_strength": 0.15
  }
}
```

Assign a second material to selected faces of the pedestal by passing zero-based `face_indices`. Inspect the material graph with `list_material_nodes`, then extend it:

```json
{
  "tool": "add_material_node",
  "arguments": {
    "material_name": "Hero Blue",
    "node_type": "ShaderNodeTexNoise",
    "name": "Surface Noise"
  }
}
```

Use `connect_material_nodes` to link named output and input sockets and `set_material_node_input` to set default values. `remove_material_node` removes a node and its links.

## 4. Lighting, camera, world, and render settings

```json
{
  "tool": "create_light",
  "arguments": {
    "name": "Key Light",
    "light_type": "AREA",
    "location": [3, -3, 4],
    "energy": 600,
    "size": 3
  }
}
```

```json
{
  "tool": "create_camera",
  "arguments": {
    "name": "Shot Camera",
    "location": [4, -5, 3],
    "lens": 50,
    "target_point": [0, 0, 0.8],
    "set_active": true
  }
}
```

```json
{
  "tool": "set_world_background",
  "arguments": {"color": [0.03, 0.03, 0.04, 1.0], "strength": 0.4}
}
```

```json
{
  "tool": "set_render_settings",
  "arguments": {
    "resolution_x": 1280,
    "resolution_y": 720,
    "file_format": "PNG",
    "color_mode": "RGB"
  }
}
```

Use `configure_light`, `configure_camera`, and `aim_camera` for later adjustments. `set_active_camera` selects the scene camera by name.

## 5. Animate the hero

Set the timeline, add keyframes, and inspect the resulting curves:

```json
{
  "tool": "set_scene_timeline",
  "arguments": {"frame_start": 1, "frame_end": 96, "frame_current": 1, "fps": 24}
}
```

```json
{
  "tool": "create_keyframe",
  "arguments": {"name": "Hero Sphere", "data_path": "location", "frame": 1, "value": [0, 0, 1]}
}
```

```json
{
  "tool": "create_keyframe",
  "arguments": {"name": "Hero Sphere", "data_path": "location", "frame": 48, "value": [0, 0, 1.4]}
}
```

```json
{
  "tool": "create_keyframe",
  "arguments": {"name": "Hero Sphere", "data_path": "location", "frame": 96, "value": [0, 0, 1]}
}
```

```json
{
  "tool": "set_animation_interpolation",
  "arguments": {"name": "Hero Sphere", "interpolation": "BEZIER"}
}
```

Use `list_animation`, `delete_keyframe`, and `clear_animation` to inspect or revise the animation. `get_object_details` and `get_mesh_info` verify the final state.

## 6. Save and export

Save the project, or write a copy with `copy: true`:

```json
{
  "tool": "save_blend_file",
  "arguments": {"filepath": "/absolute/path/to/studio_scene.blend", "overwrite": false}
}
```

Export a selected-only or full-scene asset:

```json
{
  "tool": "export_scene",
  "arguments": {
    "filepath": "/absolute/path/to/studio_scene.glb",
    "format": "glb",
    "selected_only": false,
    "overwrite": false
  }
}
```

Export and save tools protect existing files unless `overwrite: true` is supplied. Paths must be absolute or expandable with `~`, use the expected extension, and point into an existing directory.

## 7. Interactive render and screenshot

For a render of the open scene, save the `.blend` file first and use the background render tools described in [`background-render-workflow.md`](background-render-workflow.md). To capture the Blender window itself:

```json
{
  "tool": "capture_screenshot",
  "arguments": {"output_path": "/absolute/path/to/blender_window.png", "overwrite": false}
}
```

`capture_screenshot` requires an interactive Blender window and refuses to overwrite an existing PNG unless `overwrite: true`.
