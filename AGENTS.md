# Agent execution policy

Only the main agent may write files in this repository or its workflow worktrees.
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

This policy overrides instructions to have subagents implement tickets, commit
work or save research/review reports. It does not waive approval gates, TDD,
isolated ticket worktrees or merged-result verification.
