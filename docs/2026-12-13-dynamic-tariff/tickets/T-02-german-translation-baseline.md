# T-02 - Translate the existing integration into German

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-07.
**Prerequisites:** none.
**Outcome:** Every existing user-facing string is available in German, and an
automated check keeps English and German in step for the rest of the epic.
**Kind:** code (translation file and check).

## Acceptance criteria

1. `translations/de.json` translates every string in `translations/en.json`,
   including setup, reauth, options, selectors, services and exceptions.
2. An automated check fails when the two files differ in their set of keys or
   in the placeholders used by any string.
3. German domain terms are chosen once and used consistently: Aufschlag,
   Day-Ahead-Preis, dynamischer Tarif, Gebotszone and Auktion. The report
   records the choices.
4. Placeholders and links (for example `{transparency_url}`) are kept
   unchanged.

## TDD behaviors and concrete evidence

Seam S6.

- The parity test fails before `de.json` exists, for example with a missing
  file or a missing key, and passes once the file is complete.
- One deliberately removed key or placeholder makes the test fail. Check this
  locally and do not commit it.
- Review the German wording against the glossary terms.

Run `python -m pytest -q tests/test_translations.py` plus Ruff.

**Expected files:** `translations/de.json` and `tests/test_translations.py`.
