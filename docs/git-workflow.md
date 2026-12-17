# Development workflow

Use this workflow for every new feature. Keep implementation, verification, documentation, integration, and release changes traceable in Git.

## Required branch flow

```text
feature/<name> -> dev -> docs/<name> -> dev -> main
```

- `feature/<name>` contains the implementation and its fixes.
- `dev` is the integration branch. Merge the tested feature here first.
- `docs/<name>` starts from the updated `dev` branch and contains documentation for the integrated feature.
- Merge the documentation branch back into `dev` before promoting `dev` to `main`.
- `main` contains released, versioned work. Do not develop directly on `main`.

Use short, lowercase, hyphen-separated names, such as `feature/geometry-nodes` and `docs/geometry-nodes`.

## Branch preflight — required every time

Before creating, renaming, switching, merging, or deleting a branch:

1. Inspect the local and remote branch list, for example with `git branch --all --verbose`.
2. Check the current branch and working tree with `git status --short --branch`.
3. Confirm the intended branch name does not already exist and that the starting branch is correct and current with `origin`.
4. If the branch name already exists, inspect its history and status; do not overwrite or reset it to make room.

Keep the user’s uncommitted changes intact. Stop to resolve a dirty or diverged branch before switching or merging.

## Coding and integration sequence

1. **Create the feature branch.** Start from the latest `dev` and create `feature/<name>`.
2. **Implement the feature.** Keep the change focused and make small, clear commits.
3. **Test the feature.** Run relevant automated checks and Blender checks where available. Record any environment limitation instead of claiming an unrun check passed.
4. **Fix issues.** Address failures and repeat the relevant checks until the feature is ready to integrate.
5. **Commit and push the feature code.** Review the diff and push `feature/<name>` to `origin`.
6. **Integrate code into dev.** Merge `feature/<name>` into `dev` with a merge commit and push `dev`.
7. **Document the integrated feature.** Create `docs/<name>` from the updated `dev`. Update the README or relevant pages, tool reference, protocol, security, compatibility, and settings documentation as applicable. Review links and examples.
8. **Commit and push documentation.** Review the docs diff, commit it, and push `docs/<name>`.
9. **Integrate documentation into dev.** Merge `docs/<name>` into `dev` with a merge commit and push `dev`.
10. **Release from dev.** Confirm the feature and docs are integrated, update the changelog and version references, rebuild install packages when needed, and review the release diff.
11. **Promote to main.** Merge `dev` into `main` with a merge commit, create an annotated `vMAJOR.MINOR.PATCH` tag on that merge, then push `main` and the tag to `origin`.
12. **Verify publication.** Confirm branch tracking status and verify the remote branch and tag references.

The order is **feature → test → fixes → documentation → push**, with Git integration following **feature → dev → docs → dev → main**. Push each work branch after its reviewed commit; publish the release branch and tag after the `main` merge.

## Example commands

Check the repository before choosing or switching branches:

```bash
git branch --all --verbose
git status --short --branch
```

Example feature integration:

```bash
git switch dev
git pull --ff-only origin dev
git switch -c feature/geometry-nodes
# implement, test, fix, and commit
git push -u origin feature/geometry-nodes
git switch dev
git merge --no-ff feature/geometry-nodes -m "merge: add geometry nodes"
git push origin dev
```

Example documentation and release promotion:

```bash
git branch --all --verbose
git status --short --branch
git switch dev
git switch -c docs/geometry-nodes
# update docs, review, and commit
git push -u origin docs/geometry-nodes
git switch dev
git merge --no-ff docs/geometry-nodes -m "merge: document geometry nodes"
git push origin dev
git switch main
git merge --no-ff dev -m "merge: release Blender MCP vX.Y.Z"
git tag -a vX.Y.Z -m "Blender MCP Bridge vX.Y.Z"
git push origin main vX.Y.Z
```

Run the [release checklist](release-checklist.md) before the final merge. Keep the server version in `pyproject.toml`, add-on `bl_info`, `blender_manifest.toml`, and `scripts/build_addons.py` aligned. Update package names in the README and installation guide, and rebuild both Blender archives for add-on releases.

## Commit messages

Use Conventional Commit-style subjects:

```text
<type>(<optional-scope>): <imperative summary>
```

Common types are `feat`, `fix`, `docs`, `refactor`, `build`, and `chore`. Examples:

- `feat(geometry): add grass scatter nodes`
- `fix(addon): keep listener running after file load`
- `docs(geometry): explain grass controls`
- `build(addon): package Blender 3 and 4 extensions`

## Semantic versioning

- **MAJOR**: incompatible MCP schemas, protocol changes, or removed behavior.
- **MINOR**: backward-compatible capabilities, tools, or settings.
- **PATCH**: backward-compatible fixes, packaging corrections, or documentation-only releases.

Keep release tags on `main` and continue feature work from `dev`.
