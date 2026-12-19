# T-12 report: Rename the GitHub repository

Done by the coordinator after the operator confirmed the rename on 2026-12-19.

## Changes

- `gh repo rename ha-german-electricity-prices --yes` renamed
  `ThomasPiskol/ha-european-electricity-prices` to
  `ThomasPiskol/ha-german-electricity-prices`.
- `origin` now points to `https://github.com/ThomasPiskol/ha-german-electricity-prices.git`.
- Updated links in the manifest (`documentation`, `issue_tracker`), README,
  SECURITY.md, the issue templates and the devcontainer name. CONTRIBUTING and
  `hacs.json` held no repository URL.
- Historical documents and ADR-0005 keep the old URL.

## Verification

- `gh repo view` shows `ThomasPiskol/ha-german-electricity-prices`;
  `git ls-remote origin HEAD` succeeds.
- `git grep -il ha-european-electricity-prices` finds only files under `docs/`
  (historical epics, ADR-0005, this epic's documents).
- `python -m pytest -q`: 411 passed. `python -m ruff check .` and
  `python -m ruff format . --check` (206 files) pass.
