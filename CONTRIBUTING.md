# Contributing

## Development setup

1. Create a Python 3.11+ environment and install the package with `python -m pip install -e .`.
2. Build Blender installation archives with `python scripts/build_addons.py`.
3. Install the matching archive in Blender and enable the add-on. See [installation](docs/installation.md).
4. Run the automated checks with `.venv/bin/python -m unittest discover -s tests -v` (on Windows, use `.venv\\Scripts\\python.exe`).
5. Keep Blender API calls in the add-on and MCP schemas/transport code in `src/blender_mcp`.

## Branches, commits, and releases

Follow the [Git workflow](docs/git-workflow.md) for every change: check existing branches first, implement on `feature/<name>`, test and fix, merge into `dev`, document on `docs/<name>`, merge docs into `dev`, then promote `dev` to `main`. Push reviewed branches and release tags to `origin`. Use the [release checklist](docs/release-checklist.md) before promoting `dev` to `main`.

## Documentation expectations

Changes to tools must update `docs/tool-reference.md` and `docs/protocol.md`. Changes to add-on lifecycle or settings must update `docs/settings-and-operations.md`. Changes to dependencies, versions, or installation flows must update `docs/installation.md` and `docs/compatibility.md`. Follow the implementation guidance in [the developer guide](docs/development.md).
