# Agent execution policy

Only the main agent may write files in this repository.
VS Code background agents can stall on invisible file-write permission requests.

- Subagents are read-only. Delegate only bounded research, exploration or review,
  and explicitly include this restriction in every delegation prompt.
- Subagents return findings in their response, never by saving reports or files.
  The main agent writes any required deliverables.
- Subagents must not edit, patch, format, generate or delete files, redirect
  output to files, install dependencies, run builds/tests that create files,
  or create/change Git branches, worktrees or commits.
- The main agent performs implementation, verification, report writing, Git
  operations and cleanup. Use only main-agent-run commands for mutating work.
- Do not launch nested subagents or retry a blocked write through another tool.
  A steering message does not cancel an already-pending permission request;
  never claim it has been cancelled without confirmation.

For epic work, use the existing checkout and integration branch sequentially.
Do not create, use, inspect, or clean up Git worktrees, and do not create
per-task branches. Verify each task on the integration branch before
starting a dependent task. Commit on the epic branch at each approval and
task status change (see `docs/agents/issue-tracker.md`).
Do not invoke `implement-spec` or another skill that requires a worktree or
per-task branch workflow.

This policy overrides instructions to have subagents implement tasks, commit
work or save research/review reports. It does not waive approval gates, TDD, or
integrated-result verification.

## Development secrets

`ENTSOE_SECURITY_TOKEN` may be set in the devcontainer. Agents may pass it to
commands that need it, but must never print, log, commit or write its value, or
a token-bearing URL, into output, reports or files. Check presence with
`test -n "$ENTSOE_SECURITY_TOKEN"`; never echo it, dump `env`, or use `set -x`
around it. Do not create `.env` files. See CONTRIBUTING.md, "Development
secrets".

## Agent skills

### Issue tracker

Tasks are local markdown files, one per task, in `tasks/` inside the owning epic directory `docs/<YYYY-MM-DD>-<epic-slug>/`. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: shared glossary at `docs/GLOSSARY.md`; ADRs in `docs/adr/`. See `docs/agents/domain.md`.
