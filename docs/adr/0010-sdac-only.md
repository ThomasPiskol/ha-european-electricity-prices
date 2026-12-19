# Use only the SDAC day-ahead auction

Status: accepted on 2026-12-19. Supersedes [ADR-0002](0002-select-day-ahead-auction-explicitly.md).

ADR-0002 let the operator choose between the SDAC and EXAA day-ahead auctions.
Only ENTSO-E publishes EXAA for DE-LU; SMARD and Energy-Charts publish SDAC
only. Keeping the choice would either mix two auctions in the combined price
schedule, which ADR-0002 forbids, or restrict the source priority to ENTSO-E
whenever EXAA is selected. The auction choice is removed and every data source
provides SDAC. ENTSO-E requests still ask for the SDAC sequence only and reject
any other, so prices from different auctions are still never mixed.
