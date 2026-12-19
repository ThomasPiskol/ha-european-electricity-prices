---
description: Plan, implement, or resume a repository epic through a grill-with-docs interview, approved user stories, dependency-mapped tasks, parallel worktree implementation, and final review.
metadata:
    github-path: epic-workflow
    github-ref: refs/heads/main
    github-repo: https://github.com/ThomasPiskol/epic-workflow-skill
    github-repo-id: "1486015853"
    github-tree-sha: 6726c7d00cb91ca6a1715a3eb26275c7cb1930e1
name: epic-workflow
---
# Epic workflow

This skill owns the epic's sequence, artifacts, and approval gates; other
skills supply the interview, TDD, commit, and review methods.

## Terms and layout

Work is planned as **epic › feature › user story › task**. An **epic** is the
dated container for an approved body of work, delivered on one **epic branch**
with one final review and changelog entry. A **feature** is an optional slice
of an epic holding its own user stories; **1. User stories** decides when to
use features. A **task** is the only unit that is implemented. The names
`tasks` and `reports` are reserved and cannot be feature slugs.

A result is **green** when its relevant checks pass: the project's tests and
checks for code, and the planned non-test verification for documentation,
research, and configuration work.

All new workflow documents, including those produced by collaborating skills,
follow this layout; `CHANGELOG.md` at the repository root is the one exception.
Discover and reference existing glossaries and ADRs elsewhere rather than
duplicating or moving them.

```text
docs/
├── GLOSSARY.md
├── adr/
│   └── 0001-<decision-title>.md
└── <YYYY-MM-DD>-<epic-slug>/
    ├── user-stories.md       (stories, or the feature list when using features)
    ├── tasks.md              (plan index, dependency graph, status table)
    ├── tasks/
    │   └── T-01-<slug>.md
    ├── reports/              (one report per implemented task)
    │   └── T-01-<slug>.md
    ├── code-review.md
    ├── demo.md               (when operator-visible behavior changes)
    ├── screenshots/          (numbered PNGs of the demo's UI steps)
    ├── …planning reviews…
    └── <feature-slug>/       (optional)
        ├── user-stories.md
        └── tasks/
            └── T-07-<slug>.md
```

## Guardrails and collaborating skills

Read relevant `AGENTS.md` and `CLAUDE.md` instructions and their linked
configuration for repository-specific facts. Treat that configuration as
read-only: create or change it, run setup, or publish tracker items only when
the user asks.

Use the environment's TDD skill for code story planning, task planning, and
implementation, `git-commit` for task commits, and `code-review` for the final
review. Pass this workflow's paths to every collaborating skill in place of its
defaults. This workflow's local plan and implementation process stay
authoritative over collaborating skills' trackers and implementation loops. If
a required skill is missing or cannot be invoked, or its instructions or the
repository configuration conflict with this workflow irreconcilably, inform
the user and pause before the affected work.

## Planning and approval

Approve stories and tasks as whole sets, with the drafted document in front of
the user. If the user requests reconsideration, revise and present the whole
set again.

Give stories and tasks stable IDs unique within the epic, such as `US-01` and
`T-01`; qualify IDs with the epic slug outside its directory. Keep IDs when
reordering and retire removed IDs rather than reuse them. Acceptance criteria
state required outcomes; the definition of done requires evidence and a green
merged result. State shared requirements once.

In each planning document, include **Open questions** and **Notes** only when
non-empty. Propose an answer and reason for each question, or state what
evidence is missing. Resolve questions affecting scope, acceptance criteria, or
dependencies before approval. Use notes for assumptions, concerns, challenges
to premises, and suggestions; suggestions become scope only through approval.

If scope, acceptance criteria, or dependencies change at any later point,
pause affected work, revise the whole task plan, obtain approval of that plan,
and commit it before resuming. Progress updates alone need no renewed
approval.

## 0. Epic, branch, and interview

Reuse the epic identified by the conversation or existing work; if several
are plausible, ask which one. For a resumption, follow **5. Resume** instead.
For a new epic, use `docs/<YYYY-MM-DD>-<epic-slug>/`.

Inspect the current branch and working tree before switching or creating a
branch. Preserve unrelated changes; if switching is unsafe, ask the user
rather than stashing, discarding, or overwriting them. Choose or create the
epic branch and record its exact starting commit before any artifact or
planning commit exists.

`grill-with-docs` may be invocable only by the user, so hand the interview
over rather than invoking it: stop and give the user a **handover prompt** to
paste into this conversation, in one fenced `text` block. Start it with
`/grill-with-docs` and include:

- the epic's goal in one or two sentences, and its directory, branch, and
  starting commit;
- the context gathered so far: relevant code areas, existing glossaries, ADRs,
  and `AGENTS.md` or `CLAUDE.md` guidance, by path, plus known constraints and
  open questions;
- `docs/GLOSSARY.md` for glossary entries and `docs/adr/` for ADRs, overriding
  the skill's default locations, and existing documentation elsewhere to
  reference rather than duplicate;
- that the interview ends when the user confirms shared understanding, and
  that this workflow drafts the stories and tasks afterwards.

If the user prefers `grill-me`, start the prompt with `/grill-me` and omit the
glossary and ADR instructions. Keep applying this workflow during the
interview and preserve that skill's interview process. The step is complete
when the user confirms shared understanding.

## 1. User stories

Begin the epic's `user-stories.md` with a **Problem statement** and **Out of
scope**, then choose its shape from the interview's results:

- **Stories only** (the default): the stories form one set the user can review
  as a whole, roughly ten or fewer. Add them to the epic's file.
- **Features**: the stories cluster into distinct areas, each with its own
  problem and boundaries, that must still ship together. The epic's file lists
  the features, each with a one-line outcome and a link to
  `<feature-slug>/user-stories.md`, which holds that feature's problem
  statement, out of scope, and stories.
- **Separate epics**: areas that could ship and be reviewed independently.
  Propose splitting the epic instead of using features.

Give each story an ID, outcome, and acceptance criteria. For code stories, use
the TDD skill to suggest behavior-level acceptance evidence; leave detailed
test planning for tasks. Put relevant planning reviews in the epic directory.

Obtain approval of the whole story set, including any feature split and every
feature's stories, and commit it with the supporting planning artifacts before
creating tasks.

## 2. Tasks

Derive the task plan from the approved stories and reviews. Each task is
its own file, `<ID>-<slug>.md` (for example `T-01-verification-environment.md`),
in the `tasks/` directory of the feature whose stories it delivers, or of the
epic when it has no features or spans several. It begins with its title and a
`Status:` line. It has an ID, one coherent
outcome, story references, acceptance criteria, explicit prerequisite IDs or
`none`, and a definition of done. Order prerequisites first. Record shared-code
conflicts separately from dependencies, so independent tasks can run safely
in parallel.

`tasks.md` is the plan index for the whole epic, features included: the
dependency graph, the status table, shared rules and definition of done,
shared-code conflicts, the epic branch and starting commit, and the approval
record. Task bodies live only in the task files.

Start `tasks.md` with a Mermaid graph, then the status table, then the other
sections. Include every task in both graph and table, and update them
together whenever tasks or prerequisites change. Draw arrows from each
direct prerequisite to its dependent, and link each table row to its task
file. With features, group each feature's tasks in a `subgraph` named after
it. Follow this template, keeping its styles and legend:

````markdown
```mermaid
flowchart TB
  T01["T-01: Parse config"] --> T02["T-02: Validate config"]
  T01 --> T03["T-03: Document config"]

  classDef done fill:#2da44e,stroke:#116329,color:#ffffff,stroke-width:1px
  classDef inflight fill:#f5b942,stroke:#7d4e00,color:#000000,stroke-width:4px
  classDef todo fill:#cf222e,stroke:#82071e,color:#ffffff,stroke-width:2px,stroke-dasharray:6 4
  class T01 done
  class T02 inflight
  class T03 todo
```

🟢 done · 🔶 in flight · 🟥 not done

| Task | Prerequisites | Merge commit |
|---|---|---|
| 🟢 [T-01: Parse config](tasks/T-01-parse-config.md) | none | `abc1234` |
| 🔶 [T-02: Validate config](tasks/T-02-validate-config.md) | T-01 | |
| 🟥 [T-03: Document config](tasks/T-03-document-config.md) | T-01 | |
````

A task's status is one of these, written in the table and graph by its
name and in the task file's `Status:` line by the value in parentheses:

- **Not done** (`open`): not yet dispatched, whether ready or blocked.
- **In flight** (`claimed`): from dispatch until the merged result is green,
  including while a failed integration is under repair.
- **Done** (`resolved`): merged and green.

The table is the record of status; the graph's `class` lines and the task
files' `Status:` lines mirror it. List several tasks as
`class T01,T02 done`, and omit the line for a status no task has.

For code tasks, use the TDD skill to agree observable behaviors, test seams,
and concrete verification evidence. For broad refactors, use
expand-migrate-contract: add the new
form beside the old, migrate callers in bounded tasks, then remove the old
form after every migration has merged, keeping each merged result green. If no
safe split exists, propose one coherent task and explain its size for
approval.

Obtain approval of the whole task and verification plan (`tasks.md` and
every task file), then commit it before implementation.

## 3. Implementation

This conversation is the **coordinator**. It alone edits `tasks.md` and the
task files' `Status:` lines, on the epic branch, so parallel task branches
never conflict over tracking. It marks a task in flight when dispatching it,
and done with its merge commit once the merged result is green, updating
table, graph, and `Status:` line together and committing each status change.

A task is ready when its prerequisites are done. Dispatch ready tasks to
parallel agents, each in its own git worktree and task branch created from
the current epic branch. Serialize tasks with shared-code conflicts. Each
agent works only inside its own worktree; the main checkout belongs to the
coordinator. Give each agent the task file path, relevant context,
acceptance criteria, verification requirements, and its report path,
`reports/<ID>-<slug>.md`. The agent changes the work and its report only,
follows the TDD skill for code, and commits the work and report on its task
branch with `git-commit` once the branch is green.

Merge green task branches into the epic branch one at a time. Resolve
conflicts; the merged result must be green before the task is done or its
dependents are released. If integration fails, repair it before merging more
work, and retain the task's worktree and branch until the result is green.

After a green merge, delete that task's worktree and branch. First confirm
everything worth keeping is committed on the branch: a report, note, or
fixture that exists only in the worktree is gone with the directory, and
cleanup will not warn. Limit cleanup to worktrees and branches this workflow
created, and preserve any unmerged work.

**Sequential mode.** When the host cannot run parallel agents, or the user
asks for it, implement one ready task at a time directly on the epic branch
in the main checkout. The status, green, report, and commit rules stay the
same; the task's own commit is its merge commit.

## 4. Final review, demo, and changelog

After all tasks are done, invoke `code-review` for the whole epic. Supply
the recorded starting commit, the exact paths to the approved stories,
`tasks.md` and the task files, and any required tracker configuration; the
review skill does not discover documents under `docs/` on its own. If required
configuration is missing, inform the user and ask how to provide it.

Record findings and their resolution in `code-review.md`. Address actionable
findings through the same implementation, merge, and cleanup process.

After findings are resolved and the epic branch is green, create `demo.md` for
operator-visible changes, covering every new or changed feature and relevant
failure or recovery path. Include the starting revision, prerequisites, test
data and accounts, pasteable commands or precise UI steps, expected results at
each checkpoint, and cleanup or reset steps. Define environment-specific
values once. Run the guide from its documented starting conditions and record
the tested revision and results. Screenshots are mandatory for every
operator-visible UI change: store them in `screenshots/` in the epic directory
as numbered PNGs (capture method: `docs/agents/demo-screenshots.md`), take them during a run of the demo, and list each in the
demo with its step and what it shows. A demo without screenshots of its UI
steps is incomplete. Mark steps blocked by unavailable access,
credentials, or hardware as awaiting operator verification and state what they
require. Commit the review and demo.

Then add the epic's entry to `CHANGELOG.md` at the repository root, newest
first; create the file with a one-line introduction if it is missing. Head the
entry with the release version if the project has one, else the epic's date
and title. Below the heading, link the epic directory and, if the epic has
one, its `demo.md`. Write for the project's users and operators: one short
item per change rather than per task, without task IDs, linking
documentation for details. Use these sections in this order, omitting empty
ones:

1. **Security:** fixed vulnerabilities and new protections.
2. **⚠️ Action required:** breaking changes, migrations, and steps operators
   must take. Number the steps when their order matters.
3. **Features:** new or changed behavior that users can see.
4. **Infrastructure and cleanup:** refactors, tooling, tests, and internal
   changes.

Put an item that fits several sections in the first one, and name any operator
step it requires. Commit the entry on the epic branch.

Complete the epic when findings are resolved, the epic branch is green, the
changelog entry is committed, and any demo is verified as far as access
allows. Require operator sign-off only if the approved epic explicitly calls
for it.

## 5. Resume

Read the existing stories, reviews, task plan (`tasks.md` and the task
files), and approval history. Inspect Git history, the current checkout and
branch, active agents, worktrees, task branches, and available check
results. Reconcile status with that evidence: done tasks must be merged and
green. Correct the table, graph, and `Status:` lines where they disagree.
Identify in-flight, ready, and blocked tasks before dispatching; reuse
existing worktrees and avoid duplicate assignments. If no confirmed interview
or approved stories exist, generate the handover prompt again, including the
decisions recorded so far. Recover missing approval or verification before
continuing affected work. If all tasks are done, apply the final review,
demo, and changelog criteria before declaring completion.

## Attribution

Modified from [isotopp/kris-skill's specialization-workflow](https://github.com/isotopp/kris-skill/blob/0838a38a8461ea047b9e941305fb580a3436e654/specialization-workflow/SKILL.md).
The modifications require `grill-with-docs`, place workflow documents under
`docs/`, call tickets tasks, add optional features between epic and user
stories, keep one file per task with reports in `reports/`, and add a
sequential fallback to parallel worktree implementation. Distributed under
the GNU GPL-3.0; see the repository's `LICENSE`.
