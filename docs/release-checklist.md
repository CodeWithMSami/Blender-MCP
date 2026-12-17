# Release checklist

Use this checklist when promoting a release from `dev` to `main`.

## Before release

- [ ] Confirm the change set has been reviewed on `dev` and every feature branch was merged into `dev`.
- [ ] Check the supported Blender install paths in `docs/compatibility.md`.
- [ ] Update the SemVer values in `pyproject.toml`, add-on `bl_info`, `blender_manifest.toml`, and `scripts/build_addons.py`.
- [ ] Add the release summary to `CHANGELOG.md` and confirm installation filenames in `README.md` and `docs/installation.md` match.
- [ ] Build the Blender 3.x and Blender 4.2+ ZIPs using `python3 scripts/build_addons.py`.
- [ ] Confirm archive names follow `blender_mcp_bridge-{bridge-version}-blender-{blender-major-version}.zip`.
- [ ] Run the documented manual checks against each supported packaging line and record the exact Blender versions and outcomes. Do not claim compatibility testing that has not been completed.
- [ ] Review security and protocol documentation for behavior changes.
- [ ] If background/file tools changed, verify the executable path, `.blend` path validation, auto-execution disablement, timeout, output bounds, opt-in behavior, and no automatic save behavior. Record whether testing used real Blender or a process stub.

## Release

1. Merge the release-ready `dev` branch into `main` with a merge commit.
2. Create an annotated tag on the merge commit: `git tag -a vX.Y.Z -m "Release vX.Y.Z"`.
3. Confirm `git status` is clean and the tag points to the intended `main` commit.
4. Push `main`, `dev`, and the release tag to `origin`.

## After release

- [ ] Keep `main` at the released version.
- [ ] Continue development from `dev`.
- [ ] Retain older versioned ZIP artifacts only when a release archive is intentionally being published or archived.
