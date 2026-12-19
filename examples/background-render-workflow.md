# Background file and render workflow

Background tools run a separate Blender process against a saved `.blend` file. They do not use the interactive add-on connection, do not save the file automatically, and require an explicit `.blend` path plus a Blender executable path (or `BLENDER_EXECUTABLE` / `blender` on `PATH`).

## 1. Read-only inspection

```json
{
  "tool": "get_blendfile_summary_datablocks",
  "arguments": {
    "blend_file": "/absolute/path/to/studio_scene.blend",
    "blender_executable": "/absolute/path/to/blender"
  }
}
```

```json
{
  "tool": "get_blendfile_diagnostics",
  "arguments": {
    "blend_file": "/absolute/path/to/studio_scene.blend",
    "blender_executable": "/absolute/path/to/blender"
  }
}
```

The diagnostics tool reports the file path, Blender file version, save state, file size and modification timestamp when available, linked libraries, external references, and missing files. Both tools run fixed read-only scripts and do not require background Python opt-in.

## 2. Render a thumbnail or full image

`render_thumbnail_to_path` starts a job immediately. It preserves the aspect ratio, scales the largest dimension down to `max_dimension` (default 512, range 64–2048), caps Cycles samples at 16, and writes PNG only.

```json
{
  "tool": "render_thumbnail_to_path",
  "arguments": {
    "blend_file": "/absolute/path/to/studio_scene.blend",
    "output_path": "/absolute/path/to/renders/studio_thumb.png",
    "overwrite": false
  }
}
```

The result contains a `job_id`. Poll it until completed:

```json
{
  "tool": "get_blender_job_status",
  "arguments": {"job_id": "<job-id-from-start>"}
}
```

A completed render status includes the saved image details (`output_path`, `width`, `height`, `format`, `thumbnail`, `saved_automatically: false`) in the job result. `render_viewport_to_path` uses the saved render resolution and settings instead of scaling to a thumbnail; its default timeout is 300 seconds.

Existing output files are never replaced unless `overwrite: true` is supplied. Renders write to a temporary PNG beside the destination and publish it only after Blender finishes.

## 3. Long-running background code (opt-in)

Arbitrary background Python requires **Allow background Python** to be enabled in Blender MCP add-on Preferences (stored in shared `mcp-settings.json`) and `confirm_unsandboxed: true` on every request. Review the code before confirming; it is unsandboxed.

```json
{
  "tool": "start_blender_job",
  "arguments": {
    "blend_file": "/absolute/path/to/studio_scene.blend",
    "code": "import time\nmcp_progress(0.2, 'Inspecting')\ntime.sleep(1)\nresult = {'objects': [o.name for o in bpy.data.objects]}\n",
    "timeout_seconds": 120,
    "confirm_unsandboxed": true
  }
}
```

The script may call `mcp_progress(fraction, message)`; fraction is clamped to 0–1 and the message is limited to 1,000 characters. Assign a JSON-compatible value to `result` to return structured data. `stdout` and `stderr` are captured up to 100,000 characters per stream in synchronous responses.

For one-shot synchronous execution (no progress polling), use `execute_blender_code_for_cli` with the same opt-in and confirmation requirements. It returns the Blender version, stdout/stderr with truncation flags, the JSON-safe result, and `saved_automatically: false`.

Cancel long jobs with:

```json
{
  "tool": "cancel_blender_job",
  "arguments": {"job_id": "<job-id>"}
}
```

Poll `get_blender_job_status` until it reports `cancelled`; the process is killed after cancellation.

## 4. Notes

- At most eight background jobs run concurrently. Up to 64 job records are retained in memory; completed records are pruned as needed.
- Job IDs are valid only for the lifetime of the current MCP server process.
- A missing active camera, missing output directory, wrong extension, nonexistent `.blend` file, invalid executable, or existing output without overwrite fails clearly.
- `render_viewport_to_path` and `render_thumbnail_to_path` use fixed allow-listed render scripts and do not need the background Python setting.
