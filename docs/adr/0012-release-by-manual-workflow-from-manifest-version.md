# Release by a manual workflow from the manifest version

Status: accepted on 2026-12-19.

HACS and the Marketplace take the version from the tag of the latest published
GitHub release, which must match `manifest.json`. A manually started Release
workflow bumps `manifest.json`, renames `## Unreleased` in `CHANGELOG.md`, commits
to `main`, tags and publishes the release, after lint, tests and validation pass.
`manifest.json` is the source of truth for the current version, and the workflow
refuses to run when the tags disagree with it.

Considered options:

- **release-please, python-semantic-release, semantic-release** derive the bump
  and notes from commit messages. The gitmoji-prefixed commits (`🐛 fix(scope):`)
  are not parsed by them, the changelog is hand-written with an "Action required"
  section, and a release PR adds a merge step for one maintainer. Adopting them
  means changing the commit convention and the changelog.
- **Release on every merge to `main`** would publish a version for each Renovate
  update and documentation fix.
- **Tag-triggered release** leaves the version bump and the tag/manifest match to
  the maintainer.

A library such as bump-my-version was not adopted: the bump is a few lines, and the
changelog and consistency checks are not covered by it. If `main` gets branch
protection, the release workflow needs a bypass for `github-actions[bot]`.
