# Issue tracker: Local Markdown

Tasks and specs live as markdown files inside their epic's directory under `docs/`.
This replaces the skill default `.scratch/` location. Where a skill says "issue" or "ticket", read
"task".

## Terms

- **Epic**: the dated container for an approved body of work, `docs/<YYYY-MM-DD>-<epic-slug>/`.
  It holds stories, research, the task plan, tasks, reports and reviews.
- **Feature**: an optional named slice inside an epic, `docs/<epic>/<feature-slug>/`, with its own
  stories and tasks. A feature always belongs to an epic. An epic and a feature are not the same
  thing.
- `tasks` and `reports` are reserved names, not feature slugs.

## Conventions

- Epic tasks: one file per task at `docs/<epic>/tasks/<ID>-<slug>.md`, for example
  `T-01-verification-environment.md`. Keep the epic's assigned IDs (`T-NN`); never renumber an
  approved task, and retire removed IDs rather than reuse them.
- Epic plan: `docs/<epic>/tasks.md` is the plan index (dependency graph, status table, shared rules,
  shared definition of done, shared-code conflicts, epic branch and starting commit, approval
  record). It links to the task files and never contains task bodies.
- Feature stories: `docs/<epic>/<feature-slug>/user-stories.md`
- Feature tasks: `docs/<epic>/<feature-slug>/tasks/<ID>-<slug>.md`, using the epic's `T-NN` IDs
- Record state on a `Status:` line near the top of each task file (`open`, `claimed`, or `resolved`).
  The status table in `tasks.md` is the record of status and holds each task's merge commit.
- Comments and conversation history append to the bottom of the file under a `## Comments` heading
- Epic task reports: `docs/<epic>/reports/<ID>-<slug>.md`

Epics created before 2026-12-19 use the older `tickets/` and `tickets.md` names; leave them as
written.

## When a skill says "publish to the issue tracker"

Create a new file under the owning epic (or feature) directory, creating directories as needed.
Do this only when asked, and never without knowing which epic the item belongs to; ask if unclear.

## When a skill says "fetch the relevant ticket"

Read the task file at the referenced path. The user will normally pass the path or the task ID
directly.
Resolve an ID within the current epic.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per task. The effort is a feature
inside an epic.

- **Map**: `docs/<epic>/<effort>/map.md` (the Notes / Decisions-so-far / Fog body).
- **Child task**: `docs/<epic>/<effort>/tasks/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the task type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A task is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `docs/<epic>/<effort>/tasks/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then append a context pointer (gist + link) to the map's Decisions-so-far in `map.md`.

## Git and workflow constraints

Work sequentially in the existing checkout on the current integration branch. Never create, use,
inspect, or clean up Git worktrees, and never create per-task branches. Do not use
`implement-spec` or any skill that requires worktrees or per-task branches.

During epic work, commit on the epic branch at each approval (approved stories, approved task plan,
revised plans) and at each task status change, and commit each task's work with its report. Outside
epic work, do not commit or publish unless the user asks.
