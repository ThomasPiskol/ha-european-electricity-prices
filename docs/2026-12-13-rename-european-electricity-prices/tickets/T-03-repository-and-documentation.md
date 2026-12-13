# T-03 - Repository and documentation

Status: resolved
Epic: `rename-european-electricity-prices`; plan, dependency graph and
integration record in [tickets.md](../tickets.md).

**Stories:** US-03 criteria 1 and 2.
**Prerequisites:** T-01 (documentation shows the new domain and entity IDs).
**Outcome:** The project is found under its new name everywhere outside the
historical record.
**Kind:** documentation and configuration; no behavior tests.

## Acceptance criteria

1. The GitHub repository is renamed with
   `gh repo rename ha-european-electricity-prices`; `origin` is set to
   `https://github.com/ThomasPiskol/ha-european-electricity-prices.git` and
   `git fetch` succeeds. Visibility stays private.
2. Manifest `documentation` and `issue_tracker`, `hacs.json` `name`,
   `.devcontainer.json`, both issue templates, the README and CONTRIBUTING use
   the new name, domain, action, entity IDs and URLs. The README keeps its
   ENTSO-E attribution and non-affiliation statement.
3. ADR 0004's references to the action and default entity ID are updated to
   the new domain, since they describe a live contract; its decision is
   unchanged.
4. The leftover-name check from [tickets.md](../tickets.md) prints nothing.

## Verification evidence

`gh repo view --json name,visibility`; `git remote -v`; JSON/YAML validity of
the edited files; the leftover-name check; spot-check rendered README links to
the new repository. The repository rename is an external action and is
performed only after T-01 is integrated.
