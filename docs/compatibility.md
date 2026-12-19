# Compatibility

## Supported Blender packaging

| Blender line | Distribution | Minimum declared version |
| --- | --- | --- |
| 3.x | Legacy add-on ZIP containing `blender_mcp_bridge/__init__.py` | 3.0.0 |
| 4.2+ | Blender extension ZIP with root `__init__.py` and `blender_manifest.toml` | 4.2.0 |

Blender 3.x and Blender 4.2+ use different install formats, so `scripts/build_addons.py` generates separate archives. The add-on uses Blender's bundled Python and standard-library modules only. Blender 3.0 includes Python 3.9; later Blender releases update the bundled Python. The code avoids requiring the MCP SDK inside Blender.

## MCP server runtime

The MCP process is a separate Python application. `pyproject.toml` requires Python 3.11+ and `mcp>=2,<3`; it runs outside Blender and is launched by the MCP host. Do not install the MCP SDK into Blender's Python just for this project.

## Release testing matrix

Before publishing a release, install the legacy package on a current Blender 3.x build and the extension package on Blender 4.2+; enable the add-on, verify auto-run and settings persistence, confirm the listener survives closing the sidebar and loading another file, and exercise representative tools from every capability group. Record tested Blender and Python versions in the release notes. These manual checks have not been recorded as completed for every supported version.

## Recorded feature checks

- Blender 3.6.23 Linux x64: background `.blend` summary, background Python with the shared setting off and on, job progress, completion, and cancellation all passed against temporary files. This record is from the existing project baseline, not the 0.6.0 expanded suite. Background runs use factory startup so they do not enable user add-ons. This does not replace the release matrix above; installed add-on UI, Blender 3.x and Blender 4.2+ interactive operations, and real rendering/screenshot operations still need separate manual verification.
- External Python 3.11+ environment: the 151-test pytest/unittest suite and MCP 2.x SDK tool registry pass in the project environment. Fake Blender/bmesh/mathutils and fake executable suites verify control logic and process handling, not real Blender API behavior.
- Blender 3.6.23 Linux x64: addon import/registration, authenticated loopback socket, `blender_info`, listener status, and disable/re-enable lifecycle verified on the real 3.6.23 binary. Real interactive scene-edit, render, and screenshot operations still require GUI or API acceptance checks.
- Real Blender 4.x interactive compatibility: not yet claimed or verified in this environment.
