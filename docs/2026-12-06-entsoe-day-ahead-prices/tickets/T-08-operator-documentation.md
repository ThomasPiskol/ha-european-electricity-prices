# T-08 - Write operator installation and usage documentation

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-06 documentation; explains US-01 through US-07.
**Prerequisites:** T-05, T-06, T-07.
**Outcome:** Operators have accurate setup, usage and recovery instructions for
the implemented integration.
**Kind:** documentation; no behavior tests.

## Acceptance criteria

1. Replace template README usage with actual manual installation, token
   onboarding, supported DE-LU market, preserved runtime requirements and
   conditional public HACS custom-repository instructions.
2. Explain native intervals, UTC versus Berlin delivery days, negative prices,
   source-currency/kWh conversion, wholesale-only meaning, daily statistics,
   cached validity versus health and offline restart behavior.
3. Include a pasteable response-variable automation example that checks
   complete schedule and refresh context and handles absence/failure without
   turning unavailable prices into zero. No device control is added to runtime.
4. Document no-data/authentication/rate-limit/cache/ambiguity failures and
   recovery, attribution/no-endorsement, operator data-rights responsibility
   and no project-hosted relay.
5. Align all examples with actual action/entity IDs/contracts and link to the
   epic, approved stories and research. No credentials or real captured price
   fixtures appear in documentation.

## Completion evidence

Review links, examples and YAML/schema syntax against the implemented public
interfaces and cited sources. Exercise documentation steps against the already
running integration where available, recording any credential/access blockers.
Repeat consistency review after integration on the epic branch; no tests are added/run for prose.

**Expected files:** README and directly related contributor/usage instructions.
