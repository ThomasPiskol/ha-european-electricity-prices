# Refresh around the expected publication time

Status: accepted on 2026-12-12.

The first refresh policy refetched every hour for corrections. It also capped
every wait at the next Berlin midnight and polled every 15 minutes while
tomorrow was incomplete. As a result, each midnight started about 13 hours of
requests that could not succeed, from every install at the same instant,
because the next day's prices do not exist until after the auction.

A complete price schedule is now treated as final and is never refetched on the
timer. SDAC results are firm once NEMOs send the final confirmation
([SDAC_NOR_02](https://eepublicdownloads.entsoe.eu/clean-documents/Network%20codes%20documents/NC%20CACM/SDAC%202022/SDAC_NOR_02%20-%20Final%20Confirmation%20of%20the%20Results.pdf)).
ENTSO-E revisions exist to fix data errors, and we found no evidence that they
happen routinely. A restart or reload refetches, which is how a rare correction
would reach us. Each refresh requests only incomplete delivery days. An
incomplete today is polled every 15 minutes. A missing tomorrow is not
requested before the SDAC expected publication time, one hour after its gate
closure ([Article 12.1.D](https://transparencyplatform.zendesk.com/hc/en-us/articles/16647234190100-Energy-Prices-12-1-D)):
13:00 Berlin. EXAA, with 11:15, was dropped by
[ADR-0010](0010-sdac-only.md). After that time it is polled every
15 minutes, including through SDAC fallback delays up to 20:00. Clock-anchored
refreshes get 0-5 minutes of random jitter. The day rollover at midnight is
local and fetches nothing.

This narrows the research's "no fixed publication instant" stance. The expected
publication time only decides when to look; it never makes missing or late
prices count as invalid or zero. Failure backoff and Retry-After are unchanged.
