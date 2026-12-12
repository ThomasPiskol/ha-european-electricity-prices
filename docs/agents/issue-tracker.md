# Issue tracker: Local Markdown

Tickets and specs live as markdown files inside their epic's directory under `docs/`.
This replaces the skill default `.scratch/` location. Where a skill says "issue", read "ticket".

## Terms

- **Epic**: the dated container for an approved body of work, `docs/<YYYY-MM-DD>-<epic-slug>/`.
  It holds stories, research, the ticket plan, tickets, reports and reviews.
- **Feature**: an optional named slice inside an epic, `docs/<epic>/<feature-slug>/`, with its own
  spec and tickets. A feature always belongs to an epic. An epic and a feature are not the same thing.
- `tickets` and `reports` are reserved names, not feature slugs.

## Conventions

- Epic tickets: one file per ticket at `docs/<epic>/tickets/<ID>-<slug>.md`, for example
  `T-01-verification-environment.md`. Keep the epic's assigned IDs (`T-NN`); never renumber an
  approved ticket.
- Epic plan: `docs/<epic>/tickets.md` is the plan index (dependency graph, shared rules, shared
  definition of done, integration record, approval record). It links to the ticket files and never
  contains ticket bodies.
- Feature spec: `docs/<epic>/<feature-slug>/spec.md`
- Feature tickets: `docs/<epic>/<feature-slug>/tickets/<NN>-<slug>.md`, numbered from `01`
- Record state on a `Status:` line near the top of each ticket file (`open`, `claimed`, or `resolved`).
  Verified commit SHAs go in the integration record in `tickets.md`.
- Comments and conversation history append to the bottom of the file under a `## Comments` heading
- Epic ticket reports: `docs/<epic>/reports/<ID>.md`

## When a skill says "publish to the issue tracker"

Create a new file under the owning epic (or feature) directory, creating directories as needed.
Do this only when asked, and never without knowing which epic the item belongs to; ask if unclear.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the ticket ID directly.
Resolve an ID within the current epic.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per ticket. The effort is a feature
inside an epic.

- **Map**: `docs/<epic>/<effort>/map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: `docs/<epic>/<effort>/tickets/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `docs/<epic>/<effort>/tickets/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then append a context pointer (gist + link) to the map's Decisions-so-far in `map.md`.

## Git and workflow constraints

Work sequentially in the existing checkout on the current integration branch. Never create, use,
inspect, or clean up Git worktrees, and never create per-ticket branches. Do not use
`implement-spec` or any skill that requires worktrees or per-ticket branches. Do not commit
or publish unless the user asks.
