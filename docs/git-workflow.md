# Git branches, commits, and releases

This repository uses a lightweight Git Flow process. The branches have distinct purposes and changes move from short-lived work branches into `dev`, then from `dev` into `main` for release.

## Branch model

```text
main  ← release merge ←  dev  ← merge ←  feature/<topic>
                                      ├── fix/<topic>
                                      ├── docs/<topic>
                                      └── chore/<topic>
```

| Branch | Purpose | Policy |
| --- | --- | --- |
| `main` | Released and tagged versions. | No direct feature work. Update through a merge from `dev`. |
| `dev` | Shared integration branch for the next release. | Accept reviewed feature, fix, docs, and chore branches. |
| `feature/<topic>` | New capabilities or user-facing behavior. | Branch from `dev`; merge back to `dev`. |
| `fix/<topic>` | Bug fixes. | Branch from `dev`; merge back to `dev`. |
| `docs/<topic>` | Documentation-only work. | Branch from `dev`; merge back to `dev`. |
| `chore/<topic>` | Packaging, maintenance, and repository tooling. | Branch from `dev`; merge back to `dev`. |

Use short, lowercase, hyphen-separated branch topics, such as `feature/object-material-tools` or `docs/installation-guide`.

## Change lifecycle

1. Start from the latest `dev` branch and create a task branch.
2. Make a focused change and commit it with a clear message.
3. Review the branch diff and any relevant manual Blender behavior.
4. Merge the task branch into `dev` with a merge commit, preserving the branch in history.
5. When `dev` is release-ready, update versions and the changelog on `dev`, then merge `dev` into `main` with a merge commit.
6. Tag the resulting `main` merge commit as `vMAJOR.MINOR.PATCH`.
7. Continue work from `dev`; do not develop directly on a release tag.

Typical local commands (run from the repository root):

```bash
git switch dev
git pull --ff-only origin dev
git switch -c docs/installation-guide
# edit and commit the focused change
git add README.md docs/installation.md
git commit -m "docs(install): clarify Blender setup"
git switch dev
git merge --no-ff docs/installation-guide
git switch main
git merge --no-ff dev
git tag -a v0.2.1 -m "Release v0.2.1"
```

For a local repository without a remote, omit the `git pull` command and use the local branches. Add an approved remote before pushing branches or tags. Hosted branch protection and pull-request review cannot be configured until a remote exists.

## Commit messages

Use Conventional Commit-style messages:

```text
<type>(<optional-scope>): <imperative summary>
```

Types used here include `feat`, `fix`, `docs`, `refactor`, `build`, and `chore`. Keep commits small and single-purpose. Examples:

- `feat(tools): expose object metadata`
- `fix(addon): restart listener after unexpected exit`
- `docs(protocol): describe framing and timeout behavior`
- `build(addon): package Blender 3 and 4 extensions`

## Semantic versioning

The release format is `MAJOR.MINOR.PATCH`:

- **MAJOR** for incompatible MCP tool schemas, socket protocol changes, or removed behavior.
- **MINOR** for backward-compatible tools, settings, or capabilities.
- **PATCH** for backward-compatible fixes, packaging corrections, and documentation-only releases.

Keep the project release version aligned across `pyproject.toml`, the add-on's `bl_info` version, `blender_manifest.toml`, and `VERSION` in `scripts/build_addons.py`. Update ZIP names in `README.md` and `docs/installation.md`; update `CHANGELOG.md`; rebuild both Blender packages. The release checklist is in [release-checklist.md](release-checklist.md).

## Repository status

This project currently has no configured remote. Local `main`, `dev`, and task branches can be maintained here. A remote, branch protection, and pull-request workflow require explicit repository hosting and access configuration.
