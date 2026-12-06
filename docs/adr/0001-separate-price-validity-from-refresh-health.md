# Separate price validity from refresh health

Status: accepted with the whole story set on 2026-12-06;
the ticket/verification plan was separately approved on 2026-12-06.

Known ENTSO-E intervals have explicit delivery times, so a failed request does
not itself invalidate a previously retrieved interval. Keep price validity
separate from refresh health: advance validated cached prices locally, preserve
bounded schedules across restarts, and expose retrieval failures explicitly.
Never extend an interval beyond its end or present cache restoration as a
successful new retrieval.

The alternative was the coordinator's default behavior of making all entities
unavailable after any failed refresh. The operator selected continued use of
valid known prices, including after an offline restart. This requires explicit
coverage checks and separate health reporting, not swallowing refresh errors.
See [US-03, US-05 and US-07](../2026-12-06-entsoe-day-ahead-prices/user-stories.md) and the
[Home Assistant coordinator guidance](https://contributors.home-assistant.io/core/integrations/fetching-data/).
