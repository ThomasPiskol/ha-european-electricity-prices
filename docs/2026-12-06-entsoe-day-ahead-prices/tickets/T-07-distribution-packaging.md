# T-07 - Prepare distributable packaging

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-06 packaging.
**Prerequisites:** T-03.
**Outcome:** Manual/HACS-ready packaging describes the real single integration
without template ownership or branding exceptions.
**Kind:** configuration/assets; no behavior tests.

## Acceptance criteria

1. Verify manifest domain/name/owner/documentation/issue/version metadata and
   HACS metadata against the chosen repository and preserved minimum runtime.
2. Only `grid_price` is distributed; all runtime requirements are contained in
   its component directory. Do not delete ignored user bytecode as cleanup.
3. Add an original project icon that does not imply ENTSO-E endorsement; verify
   current accepted asset location/format against the pinned validator.
4. Remove the template's HACS brands-ignore exception after assets satisfy the
   requirement. Keep the explicit private-repository validation gate from T-01.
5. No automatic public-repository creation, visibility changes, HACS
   default-list submission or release publication.

## Completion evidence

Inspect installed/distributable structure; validate JSON/YAML and image
format/dimensions with existing tooling; run available hassfest/HACS packaging
validators. If private access prevents HACS validation, record the unavailable
check and exact owner action needed, not a passing result. Repeat available
packaging checks after integration on the epic branch. Add/run no tests for this configuration-only work.

**Expected files:** manifest/HACS metadata, original brand assets, focused
validation workflow settings.
