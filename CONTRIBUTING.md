# Contribution guidelines

Contributing to this project should be as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## Github is used for everything

Github is used to host code, to track issues and feature requests, as well as accept pull requests.

Pull requests are the best way to propose changes to the codebase.

1. Fork the repo and create your branch from `main`.
2. If you've changed something, update the documentation.
3. Make sure your code lints (using `scripts/lint`).
4. Test you contribution.
5. Issue that pull request!

## Any contributions you make will be under the MIT Software License

In short, when you submit code changes, your submissions are understood to be under the same [MIT License](http://choosealicense.com/licenses/mit/) that covers the project. Feel free to contact the maintainers if that's a concern.

## Report bugs using Github's [issues](../../issues)

GitHub issues are used to track public bugs.
Report a bug by [opening a new issue](../../issues/new/choose); it's that easy!

## Write bug reports with detail, background, and sample code

**Great Bug Reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

People *love* thorough bug reports. I'm not even kidding.

## Use a Consistent Coding Style

Use [Ruff](https://docs.astral.sh/ruff/) to check and format code.

## Test your code modification

This custom component is based on [integration_blueprint template](https://github.com/ludeeus/integration_blueprint).

It comes with development environment in a container, easy to launch
if you use Visual Studio Code. With this container you will have a stand alone
Home Assistant instance running and already configured with the included
[`configuration.yaml`](./config/configuration.yaml)
file.

### Verification environment

Use the existing Debian devcontainer with Python 3.14.2 or newer in the 3.14
series, matching Home Assistant 2026.10.4. Native Windows/Python 3.13 is not an
equivalent Home Assistant test environment.
Select the devcontainer's Python 3.14 interpreter in VS Code as well; native
Python 3.13 analysis reports valid Python 3.14 exception syntax as errors.

From a clean checkout in the devcontainer:

```bash
scripts/setup
python -m pip check
python -m ruff check .
python -m ruff format . --check
```

The development requirements pin `pytest-homeassistant-custom-component` to
0.13.375, whose Home Assistant requirement is exactly 2026.10.4. It supplies the
compatible pytest and Home Assistant test fixtures; do not upgrade it
independently of the Home Assistant runtime.

The development requirements also pin `home-assistant-frontend` to 20260930.5,
the version Home Assistant 2026.10.4 requires. The tests do not need it; it lets
a disposable Home Assistant serve its dashboard for the demos. Update it together
with Home Assistant.

`scripts/setup` also downloads the
[apexcharts-card](https://github.com/RomRider/apexcharts-card) release pinned in
that script (version and SHA-256) to `config/www/`, and `config/configuration.yaml`
loads it through `frontend: extra_module_url`, so the example chart renders in
the development instance without HACS or a YAML-mode dashboard. Renovate proposes
new versions; update the checksum in the same pull request
(`sha256sum apexcharts-card.js` of the release asset). If the download fails,
setup warns and continues, because the tests do not need the card.

Run the smallest relevant selector:

```bash
python -m pytest -q tests/test_price_client.py
```

Use one invocation with multiple test files when a change spans boundaries.
Do not treat pytest's "no tests collected" exit as a passing test suite. The
test CI job runs the full suite (`python -m pytest -q`) with the same pinned
development tooling; run it locally before opening a pull request.
Documentation/configuration-only tickets use their stated non-test checks.

ENTSO-E client tests use synthetic XML through localhost HTTP fixtures. They
require no security token and permit sockets only to `127.0.0.1`; upstream requests
must not be enabled. Suppress fixture-server access logs because the API
credentials are query parameters. SMARD and Energy-Charts client tests use
`aioclient_mock` with recorded responses under `tests/fixtures/`. No test
contacts a real API.

Refresh, retry and cache behavior is tested for any data source with the
scripted `FakeUpstream` in `tests/conftest.py`, which implements the
`PriceSource` interface (`custom_components/german_electricity_prices/price_source.py`).
A data source's client raises only the `PriceSourceError` hierarchy; HTTP
decoding is tested in the client's own tests. The `sources` fixture replaces
the request boundary of all three clients with one `FakeUpstream` each, so
config-flow and entry-setup tests choose which data sources work or fail; the
`upstream` fixture is the ENTSO-E one.

The options flow for data sources and their priority is tested in
`tests/test_options_sources.py` through `hass.config_entries.options`, the
entity registry, `hass_storage` and `hass.states` after the reload.

Entities are tested through `hass.states` with the `sources` fixture
(`tests/test_source_entities.py`): a data source's entities read only its own
coordinator, and the combined entities read the combined price schedule
(`ElectricityPricesData.combined_schedules`) and listen to every coordinator.
Entities of a source take the source's name from the `{data_source}` translation
placeholder.

For DE-LU, test both live-response parsing and cache restoration against the
zone's EUR currency. No-data schedules have no currency. When testing reloads,
verify each cached day independently: a failed day must not cause a completed
day to be fetched again.

### Development secrets

Only two development activities use a real ENTSO-E security token: the local
Home Assistant instance and the operator-run live smoke check. The test suite
and CI stay token-free. Use your own token; never share it.

The token lives only in your **host** environment as `ENTSOE_SECURITY_TOKEN`.
`.devcontainer.json` forwards it into the container via `remoteEnv`. Do not put
it in `.env` files, `config/secrets.yaml` or any other workspace file.

`${localEnv:...}` reads the environment of the host VS Code process, so VS Code
must start with the variable already set:

- macOS/Linux: add `export ENTSOE_SECURITY_TOKEN='...'` to your shell profile,
  open a new terminal and start VS Code with `code .`. Launching from the Dock or
  a desktop launcher may skip your profile; on macOS
  `launchctl setenv ENTSOE_SECURITY_TOKEN '...'` is an alternative.
- Windows: `setx ENTSOE_SECURITY_TOKEN "..."`, then open a new terminal.

After setting or rotating the token, fully quit VS Code and reopen the
container; a window reload is not enough. Verify inside the container without
revealing it:

```bash
test -n "$ENTSOE_SECURITY_TOKEN" && echo set || echo missing
```

An unset or empty token does not affect building the container, running Home
Assistant or the test suite; the live smoke check skips ENTSO-E and says so.

- **Local Home Assistant** (`scripts/develop`): select ENTSO-E in the
  integration's config flow and paste the token into its token step. It is stored in `config/.storage`, which is
  gitignored and survives container rebuilds; re-enter it only after deleting
  `config/`.
- **Live smoke check** (`scripts/live-check`, run it from the repository root
  with `python scripts/live-check`): checks every data source against its real
  API through the integration's own clients and reports, for today and tomorrow,
  the status, the number of intervals, the nulls (missing intervals) and the
  resolution of each. Energy-Charts requests are spaced to stay within its limit
  of 2 requests per minute, so the run takes about a minute. ENTSO-E is checked
  only with `ENTSOE_SECURITY_TOKEN`, which it reads from the environment, and is
  otherwise skipped and marked as awaiting operator verification. It prints only
  counts, status/reason codes and a shape summary, never prices, the token,
  token-bearing URLs or raw bodies.

Never print the token, dump `env`, or run token-handling commands under
`set -x`.

Lint and hassfest CI jobs have read-only repository contents permission so
checkout can access this private repository. A successful local check does not
prove CI checkout passed; confirm an actual run after an authorized push.

HACS action validation is explicitly skipped while the repository is private:
the upstream action supports only public repositories. Packaging can be reviewed
locally, but public HACS validation/installation requires an owner-controlled
public repository. A skipped job is not a passed validation, and contributors
must not change visibility to make it run.

## Releases

Users get updates through HACS and the Home Assistant Marketplace, which use the
tag of the latest **published GitHub release** as the version. Releases follow
[Semantic Versioning](https://semver.org); while the version is `0.x`, a breaking
change bumps the minor version.

- Add changes to `CHANGELOG.md` under `## Unreleased` as you merge them. That
  section becomes the release notes users read in the update entity, so put
  required user actions first.
- To release, run the **Release** workflow from `main` in the Actions tab and
  pick `patch`, `minor` or `major`. Choose `as-is` to release the version in
  `manifest.json` unchanged, as for the first release. Tick `dry_run` to only
  see the next version, the notes and the file changes.
- The workflow first runs lint, tests and the hassfest and HACS validation. It
  then bumps `manifest.json`, renames `## Unreleased` to the version in
  `CHANGELOG.md`, commits that to `main`, tags `vX.Y.Z` and publishes the
  release. With nothing under `## Unreleased` GitHub generates the notes.
- `manifest.json` holds the current version. The workflow refuses to release if
  the tag already exists or the latest tag differs from the manifest version, so
  never edit the version by hand or tag manually.
- `main` is protected by the "Protect main" ruleset, which requires a pull
  request. The workflow pushes the release commit with a deploy key that the
  ruleset lets bypass it: the public key is a write deploy key of the repository,
  the private key is the `RELEASE_DEPLOY_KEY` secret, and the key is a bypass
  actor ("Deploy keys") on the ruleset. The workflow's `GITHUB_TOKEN` cannot
  bypass it and only publishes the release.

`scripts/release.py` does the version and changelog work; its tests are in
`tests/test_release.py`. See [ADR-0012](docs/adr/0012-release-by-manual-workflow-from-manifest-version.md).

## Dependency updates

The repository ships configuration for **two** dependency update tools. Use
**one** and remove or disable the other:

- **Renovate** (`.github/renovate.json`) is enabled. It does not update
  `homeassistant` or `pytest-homeassistant-custom-component`, and it skips
  major and minor Python updates, because all three must follow the Home
  Assistant version recorded in `hacs.json`. Raise them together by hand.
- **Dependabot** (`.github/_dependabot.yml`) is disabled: the `_` prefix makes
  GitHub ignore it. To use it instead, rename it to `.github/dependabot.yml`
  and delete `.github/renovate.json`. Its pip ignore rule keeps Home Assistant
  at the version recorded as `homeassistant` in `hacs.json`.

## License

By contributing, you agree that your contributions will be licensed under its MIT License.
