# T-12: Rename the GitHub repository

Status: resolved

- **ID:** T-12
- **Stories:** US-01 (criterion 3)
- **Prerequisites:** T-11

## Outcome

The repository is `ThomasPiskol/ha-german-electricity-prices`, and every link
points to it.

## Acceptance criteria

1. The operator confirms the rename when this task is dispatched. The
   coordinator does this task itself.
2. The repository is renamed with `gh repo rename`, and the `origin` remote
   uses the new URL.
3. The manifest's `documentation` and `issue_tracker`, the README, CONTRIBUTING
   and HACS metadata use the new URL. Historical documents keep the old one.

## Verification

- `gh repo view` shows the new name, and `git ls-remote origin` succeeds.
- `git grep ha-european-electricity-prices` finds only historical documents.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
