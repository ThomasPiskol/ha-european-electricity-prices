# Security policy

## Supported versions

Only the latest release of European Electricity Prices receives security fixes.

## Reporting a vulnerability

Please report vulnerabilities **privately**, not in a public issue, discussion
or pull request.

Use GitHub's private vulnerability reporting: open the repository's
[Security tab](https://github.com/ThomasPiskol/ha-european-electricity-prices/security)
and choose **Report a vulnerability**.

Include:

- the affected version and Home Assistant version;
- what an attacker can do, and the steps to reproduce it;
- any relevant log excerpts, with secrets removed.

**Never include your ENTSO-E security token**, a URL that contains it, or
captured price data. If you have exposed your token, generate a new one in your
ENTSO-E Transparency Platform account settings and re-enter it in Home
Assistant.

You can expect an acknowledgement within 14 days. This is a hobby project
maintained in spare time, so fixes are made on a best-effort basis. Once a fix
is released, the report is published as a security advisory with credit to the
reporter, unless you prefer to stay anonymous.

## Scope

In scope are vulnerabilities in this integration's code, for example leaking
the ENTSO-E token into logs, diagnostics or entity attributes, or unsafe
handling of ENTSO-E responses.

Out of scope are vulnerabilities in Home Assistant itself, HACS, the
ENTSO-E Transparency Platform or apexcharts-card; report those to their
maintainers.
