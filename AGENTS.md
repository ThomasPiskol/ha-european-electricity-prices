# Agent execution policy

The main agent owns the main checkout. Subagents write files only as task
implementers inside their own epic task worktree.

- Research, exploration and review subagents are read-only. They return findings
  in their response, never by saving reports or files; the main agent writes
  any required deliverables. State this restriction in every such delegation
  prompt.
- A task implementer works only inside the worktree and task branch the main
  agent created for its task. It may edit files, run builds and tests, and
  commit its work and its report there. It must not touch the main checkout,
  other worktrees or branches, `tasks.md` or task `Status:` lines, and must not
  merge, push, rebase onto other branches, or delete worktrees or branches.
- The main agent is the coordinator. It creates worktrees and task branches,
  updates task status, merges task branches into the epic branch one at a time,
  verifies the merged result and cleans up.
- VS Code background agents can stall on invisible file-write permission
  requests. If a task implementer stalls, the coordinator checks its worktree
  and takes over the task itself rather than dispatching a duplicate.
- Do not launch nested subagents or retry a blocked write through another tool.
  A steering message does not cancel an already-pending permission request;
  never claim it has been cancelled without confirmation.

For epic work, follow the epic workflow skill: dispatch ready tasks to parallel
task implementers, each in its own Git worktree and task branch created from the
current epic branch, and serialize tasks with shared-code conflicts. Commit on
the epic branch at each approval and task status change (see
`docs/agents/issue-tracker.md`). Sequential mode on the epic branch in the main
checkout remains available when parallel agents are not possible.

This policy does not waive approval gates, TDD, or integrated-result
verification.

## Demo screenshots

Every epic demo (`demo.md`) must include screenshots of its operator-visible UI
steps (config and options dialogs, entities, dashboard cards), stored as
numbered PNGs in `docs/<epic>/screenshots/` and listed in the demo with step
and content. Take them during a run of the demo with the integrated browser,
using the approach in `docs/agents/demo-screenshots.md`; never capture a
token. A demo without them is not complete.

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
