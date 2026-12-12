# T-09 - Complete whole-epic review and repeatable demo

Status: resolved; criterion 7 was met by pull request #21, merged on 2026-12-12 with CI passing (see [report](../reports/T-09.md))
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** shared definition of done; US-06 demo.
**Prerequisites:** T-08.
**Outcome:** The integrated epic is reviewed against its approved spec and has
a repeatable, verified operator demonstration.
**Kind:** final integration/review gate and documentation.

## Acceptance criteria

1. Invoke the available code-review skill for the whole integration diff from
   the recorded actual starting commit, against approved stories/tickets.
   Save findings and resolutions in `code-review.md` in this epic.
2. Address actionable findings sequentially in the existing checkout, with
   separate commits on the integration branch and relevant integrated-result
   checks. Use TDD for behavioral fixes; update/approve the whole plan before
   any scope change. Record corrective commits/revisions as part of this
   ticket's evidence.
3. Run the final integration suite, Ruff and available packaging checks on
   the actual integrated revision. Do not declare completion on review alone.
4. Write `demo.md` covering every operator-visible story: prerequisites,
   revision, values defined once, pasteable commands/UI steps, expected
   checkpoints, failure/recovery paths and repeatable cleanup.
5. Run the demo from its stated starting conditions. Record revision/results;
   mark live ENTSO-E/token/public-HACS steps awaiting operator verification
   when access is unavailable, with precise requirements.
6. Confirm all ticket changes and reports are committed on the integration
   branch. Do not use or clean up worktrees or per-ticket branches.
   No mandatory operator sign-off was requested for this epic.
7. With operator authorization, push the epic branch and open a draft pull
   request to `main` so CI runs. Record the Ruff, client-test and hassfest
   results for the final revision; the HACS job remains gated while the
   repository is private. Without authorization, record CI as awaiting
   operator action rather than passed.

## Completion evidence

Final integration gate:

```bash
python -m pytest -q tests
python -m ruff check .
python -m ruff format . --check
```

Record available hassfest/HACS validation results separately, plus executed
demo checkpoints and unavailable live checks. These verify integrated code;
do not add artificial tests for review prose/demo text.

**Expected files:** epic `code-review.md`, `demo.md`, committed report and any
approved corrective implementation/test changes.
