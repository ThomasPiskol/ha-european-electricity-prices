# ruff: noqa: INP001
"""
Prepare a release: bump the manifest version and version the changelog.

Run by the Release workflow (.github/workflows/release.yml). It rewrites
manifest.json and CHANGELOG.md in place, writes the release notes to a file and
prints the new version. Committing, tagging and publishing are the workflow's job.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components" / "german_electricity_prices" / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"

BUMPS = ("patch", "minor", "major", "as-is")
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
MANIFEST_VERSION = re.compile(r'("version"\s*:\s*")([^"]*)(")')
UNRELEASED = "## Unreleased"


class ReleaseError(Exception):
    """The release cannot be prepared."""


def parse_version(text: str) -> tuple[int, int, int]:
    """Parse MAJOR.MINOR.PATCH; anything else is not a releasable version."""
    match = VERSION.fullmatch(text)
    if match is None:
        msg = f"{text!r} is not a MAJOR.MINOR.PATCH version"
        raise ReleaseError(msg)
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def bump_version(current: str, bump: str) -> str:
    """Return the version that follows `current` for the chosen bump."""
    major, minor, patch = parse_version(current)
    if bump == "major":
        return f"{major + 1}.0.0"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    if bump == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if bump == "as-is":
        return current
    msg = f"unknown bump {bump!r}; use one of {', '.join(BUMPS)}"
    raise ReleaseError(msg)


def check_tags(tags: list[str], current: str, new: str) -> None:
    """Refuse a release whose tag exists or whose manifest lags behind the tags."""
    if f"v{new}" in tags:
        msg = f"tag v{new} already exists"
        raise ReleaseError(msg)
    released = [
        parse_version(tag[1:])
        for tag in tags
        if tag.startswith("v") and VERSION.fullmatch(tag[1:])
    ]
    if released and max(released) != parse_version(current):
        latest = ".".join(str(part) for part in max(released))
        msg = (
            f"the latest tag is v{latest} but the manifest version is {current}; "
            "they must agree before releasing"
        )
        raise ReleaseError(msg)


def set_manifest_version(manifest: str, version: str) -> str:
    """Replace the manifest's version, keeping the rest of the file untouched."""
    updated, count = MANIFEST_VERSION.subn(
        lambda match: f"{match[1]}{version}{match[3]}", manifest, count=1
    )
    if count != 1:
        msg = "manifest.json has no version"
        raise ReleaseError(msg)
    return updated


def manifest_version(manifest: str) -> str:
    """Return the version recorded in the manifest."""
    match = MANIFEST_VERSION.search(manifest)
    if match is None:
        msg = "manifest.json has no version"
        raise ReleaseError(msg)
    return match[2]


def version_changelog(changelog: str, version: str, date: str) -> tuple[str, str]:
    """
    Rename the Unreleased section to the version and return the notes.

    A fresh empty Unreleased section is left on top for the next entries. The
    notes are empty when nothing was listed under Unreleased.
    """
    lines = changelog.splitlines()
    heading = f"## v{version} ({date})"
    start = next(
        (i for i, line in enumerate(lines) if line.rstrip() == UNRELEASED), None
    )
    if start is None:
        first = next(
            (i for i, line in enumerate(lines) if line.startswith("## ")), len(lines)
        )
        padding = [""] if first and lines[first - 1].strip() else []
        lines[first:first] = [*padding, UNRELEASED, "", heading, ""]
        notes = ""
    else:
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        notes = "\n".join(lines[start + 1 : end]).strip()
        lines[start : start + 1] = [UNRELEASED, "", heading]
    return "\n".join(lines).rstrip("\n") + "\n", notes


def prepare(
    bump: str, tags: list[str], date: str, manifest: str, changelog: str
) -> tuple[str, str, str, str]:
    """Return the new version, manifest, changelog and release notes."""
    current = manifest_version(manifest)
    new = bump_version(current, bump)
    check_tags(tags, current, new)
    new_changelog, notes = version_changelog(changelog, new, date)
    return new, set_manifest_version(manifest, new), new_changelog, notes


def main(argv: list[str] | None = None) -> int:
    """Prepare the release files and print the new version."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bump", choices=BUMPS, required=True)
    parser.add_argument("--tags", nargs="*", default=[], help="existing git tags")
    parser.add_argument("--date", default=datetime.now(UTC).date().isoformat())
    parser.add_argument("--notes-file", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        version, manifest, changelog, notes = prepare(
            args.bump,
            args.tags,
            args.date,
            MANIFEST.read_text(encoding="utf-8"),
            CHANGELOG.read_text(encoding="utf-8"),
        )
    except ReleaseError as err:
        sys.stderr.write(f"error: {err}\n")
        return 1

    MANIFEST.write_text(manifest, encoding="utf-8")
    CHANGELOG.write_text(changelog, encoding="utf-8")
    args.notes_file.write_text(notes, encoding="utf-8")
    sys.stdout.write(f"{version}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
