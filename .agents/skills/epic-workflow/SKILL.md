---
description: Orchestrate a repository epic through a grill-with-docs interview, approved stories and dependency-mapped tickets, sequential implementation, and final review. Use to plan, implement, or resume an epic with this workflow, not for unrelated interviews, debugging, experiments, or ad-hoc fixes.
metadata:
    github-path: epic-workflow
    github-ref: refs/heads/main
    github-repo: https://github.com/ThomasPiskol/epic-workflow-skill
    github-repo-id: "1486015853"
    github-tree-sha: 1ef7c8c8ef84d18b995bb295a03d4fbddf8e1122
name: epic-workflow
---
# Epic workflow

This skill owns the epic's sequence, artifacts, and approval gates. It uses
other skills for the interview, TDD, and review rather than repeating their
methods.

## Context and guardrails

Reuse the epic identified by the conversation or existing work; if several
are plausible, ask which one. For a new epic, use
`docs/<YYYY-MM-DD>-<epic-slug>/`. For a resumption, follow **Resume** first.

An **epic** is the dated container for an approved body of work. A **feature**
is an optional named slice inside an epic, `docs/<epic>/<feature-slug>/`, with
its own spec and tickets; it always belongs to an epic. They are not
synonyms. The names `tickets` and `reports` are reserved and cannot be feature
slugs.

Read relevant existing `AGENTS.md` and `CLAUDE.md` instructions and their linked
configuration for repository-specific facts. Do not create or change that
configuration, run setup, or publish tracker items unless the user asks.

All new workflow documents, including those produced by collaborating skills,
belong under `docs/`. Use `docs/GLOSSARY.md` for the shared glossary,
`docs/adr/` for ADRs, and the epic directory for stories, the ticket plan
`tickets.md`, one file per ticket in `tickets/`, reports in `reports/`, reviews,
and any demo. Discover and reference existing glossaries and ADRs elsewhere
rather than duplicating or moving them.

```text
docs/
├── GLOSSARY.md
├── adr/
│   └── 0001-<decision-title>.md
└── <YYYY-MM-DD>-<epic-slug>/
    ├── user-stories.md
    ├── tickets.md            (plan index, dependency graph, integration record)
    ├── tickets/
    │   └── T-01-<slug>.md
    ├── reports/              (one report per implemented ticket)
    ├── code-review.md
    ├── demo.md               (when operator-visible behavior changes)
    ├── …planning reviews…
    └── <feature-slug>/       (optional)
        ├── spec.md
        └── tickets/
            └── 01-<slug>.md
```

Pass these paths to collaborating skills instead of relying on their defaults.
If their instructions or repository configuration conflict with this workflow
and cannot be reconciled, inform the user and pause before writing. In
particular, do not run a workflow that requires worktrees or publishes
individual tracker items as a substitute for this workflow's local plan.

Use the existing checkout and one epic integration branch. Do not run
`git worktree` or create, use, inspect, or clean up additional worktrees. Never
dispatch concurrent agents to modify the shared checkout. Before switching or
creating a branch, inspect the current branch and working tree. Preserve
unrelated changes; if switching is unsafe, ask the user rather than stashing,
discarding, or overwriting them. Choose or create the epic branch and retain
its exact starting commit before the interview creates artifacts or planning
commits are made.

## Collaborating skills

`grill-with-docs` may be invocable only by the user, so hand the interview
over rather than invoking it. When the interview is due, select the epic and
branch as above, then stop and give the user a complete prompt to copy and
paste into this conversation, in one fenced `text` block. Start the prompt
with `/grill-with-docs` and include:

- the epic's goal in one or two sentences, and its directory, branch, and
  starting commit;
- the context gathered so far: relevant code areas, existing glossaries, ADRs,
  and `AGENTS.md` or `CLAUDE.md` guidance, by path, plus known constraints and
  open questions;
- `docs/GLOSSARY.md` for glossary entries and `docs/adr/` for ADRs, overriding
  the skill's default locations, and existing documentation elsewhere to
  reference rather than duplicate;
- that the interview ends when the user confirms shared understanding, without
  writing stories, specs, or tickets, because this workflow drafts those next.

Keep applying this workflow during the interview and preserve that skill's
interview process. If the user prefers `grill-me`, generate the same prompt
starting with `/grill-me` and omit glossary and ADR instructions. When the
user confirms shared understanding, resume with **1. User stories**.

Use the environment's available TDD skill for code story planning, ticket
planning, and implementation, and `code-review` for the final review. If a
required skill is missing or cannot be invoked, inform the user and ask how to
proceed before the affected work. For documentation, research, and
configuration work, plan appropriate non-test verification instead of tests.

## Planning and approval

Hand over the interview as described in **Collaborating skills** and continue
it to shared understanding, recording glossary entries and ADRs in the
locations above as decisions warrant them. Once the user confirms that
understanding, draft the stories. Confirmation of an interview does not approve
an unseen story document.

Approve stories and tickets as whole sets, never one item at a time. If the
user requests reconsideration, revise and present the whole set again. Obtain
approval before committing each set.

Give stories and tickets stable IDs unique within the epic, such as `US-01` and
`T-01`; qualify IDs with the epic slug outside its directory. Keep IDs when
reordering and retire removed IDs rather than reuse them. Acceptance criteria
state required outcomes; the definition of done requires evidence, passing
verification, and successful integration. State shared requirements once.

In each planning document, include **Open questions** and **Notes** only when
non-empty. Propose an answer and reason for each question, or state what
evidence is missing. Resolve questions affecting scope, acceptance criteria, or
dependencies before approval. Use notes for assumptions, concerns, challenges
to premises, and suggestions; suggestions become scope only through approval.

## 1. User stories

Begin `user-stories.md` with a **Problem statement** and **Out of scope**, then
add stories with IDs, outcomes, and acceptance criteria. For code stories, use
the TDD skill to suggest behavior-level acceptance evidence; leave detailed
test planning for tickets. Put relevant planning reviews in the epic directory.

Obtain approval of the whole story set and commit it with the supporting
planning artifacts before creating tickets.

## 2. Tickets

Derive the ticket plan from the approved stories and reviews. Each ticket is
its own file, `tickets/<ID>-<slug>.md` (for example `T-01-verification-environment.md`),
beginning with its title and a `Status:` line (`open`, `claimed`, or
`resolved`). It has an ID, one coherent outcome, story references, acceptance
criteria, explicit prerequisite IDs or `none`, and a definition of done. Order
prerequisites first and record shared-code conflicts separately. Keep tickets
independently reviewable and complete enough to deliver their outcomes.

`tickets.md` is the plan index: it links to every ticket file and holds the
dependency graph, shared rules and definition of done, shared-code conflicts,
the integration record, and the approval record. It never contains ticket
bodies. For a feature, its tickets live in `<feature-slug>/tickets/`, numbered
from `01`, beside its `spec.md`.

Start `tickets.md` with a Mermaid `flowchart TB` graph: include every ticket, label nodes
with IDs and short titles, and draw arrows from each direct prerequisite to its
dependent. Update it when tickets or dependencies change.

For code tickets, use the TDD skill to agree observable behaviors, test seams,
and concrete verification evidence. Each ticket requires verification of its
integrated result. For broad refactors, use expand-migrate-contract and keep
each integrated ticket green; if no safe split exists, propose one coherent
ticket and explain its size for approval.

Record the epic branch and starting commit in `tickets.md`. Obtain approval of
the whole ticket and verification plan (`tickets.md` and every ticket file),
then commit it before implementation.

## 3. Implementation

Implement one ready ticket at a time on the epic branch; a ticket is ready when
its prerequisites are integrated and verified. Give any agent used for a ticket
the approved ticket, relevant context, acceptance criteria, and verification
requirements. Follow the TDD skill and run the required project checks for code;
perform the planned non-test verification for other work.

Commit each ticket with its report in the epic's `reports/` directory. Verify
the integrated result before marking it complete or starting a dependent
ticket; repair failures before continuing. Record the verified ticket commit
in the integration record in `tickets.md` and update the ticket file's
`Status:` line in a subsequent tracking commit.

If scope, acceptance criteria, or dependencies change, pause affected work,
revise the whole ticket plan, obtain approval of that plan, and commit it before
resuming. Progress updates alone do not require renewed approval.

## 4. Final review and demo

After all tickets are integrated, invoke `code-review` for the whole epic.
Supply the recorded starting commit, the exact paths to the approved stories,
`tickets.md` and the ticket files, and any required tracker configuration; do
not rely on the review skill discovering documents under `docs/`. If required configuration is
missing, inform the user and ask how to provide it.

Record findings and their resolution in `code-review.md`. Address actionable
findings sequentially in the same checkout, commit fixes, and verify the
integrated result. Scope changes require renewed plan approval.

After findings are resolved and final checks pass, create `demo.md` for
operator-visible changes, covering every new or changed feature and relevant
failure or recovery path. Include the starting revision, prerequisites, test
data and accounts, pasteable commands or precise UI steps, expected results at
each checkpoint, and cleanup or reset steps. Define environment-specific
values once. Run the guide from its documented starting conditions and record
the tested revision and results. Mark steps blocked by unavailable access,
credentials, or hardware as awaiting operator verification and state what they
require. Commit the review and demo.

Complete the epic when findings are resolved, final checks pass, and any demo
is verified as far as access allows. Require operator sign-off only if the
approved epic explicitly calls for it.

## 5. Resume

Read the existing stories, reviews, ticket plan (`tickets.md` and the ticket
files), and approval history. Inspect
Git history, the current checkout and branch, active agents, and available
check results. Reconcile status with evidence: completed tickets must be
integrated and verified. Identify active, ready, and blocked tickets and avoid
duplicate assignments. If no confirmed interview or approved stories exist,
generate the handover prompt again, including the decisions recorded so far.
Recover missing approval or verification before continuing affected work. If all tickets are integrated, apply the final
review and demo criteria before declaring completion.

## Attribution

Modified from [isotopp/kris-skill's specialization-workflow](https://github.com/isotopp/kris-skill/blob/9170f182ec140968b5f3973feb735ceb61f81d7b/specialization-workflow/SKILL.md).
The modifications require `grill-with-docs`, place workflow documents under
`docs/`, keep one file per ticket, and use sequential implementation in one
checkout. Distributed under
the GNU GPL-3.0; see the repository's `LICENSE`.
