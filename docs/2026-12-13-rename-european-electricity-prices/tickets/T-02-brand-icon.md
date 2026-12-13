# T-02 - Brand icon

Status: resolved
Epic: `rename-european-electricity-prices`; plan, dependency graph and
integration record in [tickets.md](../tickets.md).

**Stories:** US-02.
**Prerequisites:** T-01 (assets live in the renamed component directory).
**Outcome:** The integration's brand icon fits the new name.
**Kind:** assets; no behavior tests.

## Acceptance criteria

1. At least three icon proposals are generated and shown to the maintainer.
   None uses grid imagery (pylons, power lines, network meshes), the ENTSO-E
   logo or EU flag symbolism implying official status.
2. Nothing is committed before the maintainer selects a proposal. Unselected
   proposals stay in the session workspace, not the repository.
3. The selected design replaces
   `custom_components/european_electricity_prices/brand/icon.png` (256×256)
   and `icon@2x.png` (512×512): square PNG with a transparent background,
   still legible at small sizes.

## Verification evidence

Image format, dimensions and alpha channel checked with existing tooling
(for example Python Pillow from the dev environment); hassfest in CI or locally
if available; maintainer's selection recorded in the report.
