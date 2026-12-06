# T-01 - Establish a reproducible verification environment

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** shared definition of done; US-06.
**Prerequisites:** none.
**Outcome:** Contributors can install compatible verification tooling and run
the existing checks without the template's known private-checkout blocker.
**Kind:** configuration/tooling; no behavior tests.

## Acceptance criteria

1. Resolve and pin a compatible pytest/custom-component test package and its
   dependencies for HA 2026.6.4/Python 3.14. Preserve the existing runtime
   pin; do not use whichever package version forces an HA upgrade.
2. Update the development dependency manifest, and document setup/check
   commands. Install only after manifest changes or a missing-tool failure.
3. Correct checkout permissions narrowly where required, using `contents: read`
   rather than broad write permissions. Verify actual checkout behavior rather
   than asserting that every "Repository not found" error has that one cause.
4. Gate the HACS action explicitly for public repository availability and
   document the private-repository limitation. No blanket ignored errors,
   false-green validation or visibility change.
5. Keep lint/hassfest paths usable. Add the pytest CI job with the first real
   tests in T-02, so this ticket does not introduce a failing empty-suite job or
   hide "no tests collected" as success.

## Completion evidence

- Dependency installation/resolution and `python -m pip check` succeed in
  the documented Linux runtime.
- Existing Ruff check/format pass. If pre-existing violations block this,
  report them and obtain a scoped plan correction rather than fixing unrelated
  code or marking the ticket green despite a failed required check.
- Workflow YAML and permissions are reviewed; actual CI checkout succeeds
  when an authorized branch push/run is available. If unavailable, record that
  limitation and prove local commands instead; do not publish automatically.
- Reproduce the setup commands from a clean environment; no pytest execution
  is needed for this configuration-only ticket.

**Expected files:** development dependencies, CI workflows and focused
development instructions. No runtime integration changes.
