"""Tests for the release preparation script."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent


def _load_release() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "release", ROOT / "scripts" / "release.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = _load_release()

CHANGELOG = """# Changelog

Intro mentioning `## Unreleased` in prose.

## Unreleased

### Features

- Something new.

## v0.1.0 (2026-12-01)

- First.
"""


@pytest.mark.parametrize(
    ("bump", "expected"),
    [
        ("patch", "1.2.4"),
        ("minor", "1.3.0"),
        ("major", "2.0.0"),
        ("as-is", "1.2.3"),
    ],
)
def test_bump_version(bump: str, expected: str) -> None:
    """Each bump resets the lower parts, and as-is keeps the version."""
    assert release.bump_version("1.2.3", bump) == expected


@pytest.mark.parametrize("version", ["1.2", "1.2.3b1", "v1.2.3"])
def test_bump_rejects_versions_that_are_not_releasable(version: str) -> None:
    """Pre-release or malformed manifest versions stop the release."""
    with pytest.raises(release.ReleaseError):
        release.bump_version(version, "patch")


def test_check_tags_accepts_first_release_without_tags() -> None:
    """With no tag yet, the manifest version can be released as-is."""
    release.check_tags([], "0.1.0", "0.1.0")


def test_check_tags_refuses_existing_tag() -> None:
    """Releasing a version that is already tagged fails."""
    with pytest.raises(release.ReleaseError, match="already exists"):
        release.check_tags(["v0.1.0"], "0.1.0", "0.1.0")


def test_check_tags_refuses_manifest_that_disagrees_with_latest_tag() -> None:
    """The latest semantic tag, not the newest by name, must match the manifest."""
    with pytest.raises(release.ReleaseError, match=r"latest tag is v0\.10\.0"):
        release.check_tags(["v0.9.0", "v0.10.0", "nightly"], "0.9.0", "0.9.1")


def test_prepare_bumps_manifest_and_versions_changelog() -> None:
    """The manifest keeps its formatting and Unreleased becomes the version."""
    manifest = '{\n  "domain": "x",\n  "version": "0.1.0"\n}\n'

    version, new_manifest, changelog, notes = release.prepare(
        "minor", ["v0.1.0"], "2026-12-20", manifest, CHANGELOG
    )

    assert version == "0.2.0"
    assert new_manifest == '{\n  "domain": "x",\n  "version": "0.2.0"\n}\n'
    assert json.loads(new_manifest)["version"] == "0.2.0"
    assert "## Unreleased\n\n## v0.2.0 (2026-12-20)\n\n### Features" in changelog
    assert "Intro mentioning `## Unreleased` in prose." in changelog
    assert "## v0.1.0 (2026-12-01)" in changelog
    assert notes == "### Features\n\n- Something new."


def test_empty_unreleased_gives_empty_notes() -> None:
    """The workflow falls back to generated notes when nothing is listed."""
    changelog = "# Changelog\n\n## Unreleased\n\n## v0.1.0 (2026-12-01)\n\n- First.\n"

    new_changelog, notes = release.version_changelog(changelog, "0.1.1", "2026-12-20")

    assert notes == ""
    assert "## Unreleased\n\n## v0.1.1 (2026-12-20)\n\n## v0.1.0" in new_changelog


def test_missing_unreleased_heading_is_added() -> None:
    """A changelog without the heading still gets the version and a new Unreleased."""
    new_changelog, notes = release.version_changelog(
        "# Changelog\n\nIntro.\n", "0.1.0", "2026-12-20"
    )

    assert notes == ""
    assert (
        new_changelog
        == "# Changelog\n\nIntro.\n\n## Unreleased\n\n## v0.1.0 (2026-12-20)\n"
    )


def test_main_writes_files_and_prints_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command line rewrites both files and the notes file."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"version": "0.1.0"}\n', encoding="utf-8")
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    notes_file = tmp_path / "notes.md"
    monkeypatch.setattr(release, "MANIFEST", manifest)
    monkeypatch.setattr(release, "CHANGELOG", changelog)

    code = release.main(
        [
            "--bump",
            "patch",
            "--tags",
            "v0.1.0",
            "--date",
            "2026-12-20",
            "--notes-file",
            str(notes_file),
        ]
    )

    assert code == 0
    assert capsys.readouterr().out == "0.1.1\n"
    assert manifest.read_text(encoding="utf-8") == '{"version": "0.1.1"}\n'
    assert "## v0.1.1 (2026-12-20)" in changelog.read_text(encoding="utf-8")
    assert notes_file.read_text(encoding="utf-8").startswith("### Features")


def test_main_reports_errors_without_touching_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A refused release exits non-zero and leaves the files alone."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"version": "0.1.0"}\n', encoding="utf-8")
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    monkeypatch.setattr(release, "MANIFEST", manifest)
    monkeypatch.setattr(release, "CHANGELOG", changelog)

    code = release.main(
        ["--bump", "as-is", "--tags", "v0.1.0", "--notes-file", str(tmp_path / "n.md")]
    )

    assert code == 1
    assert "already exists" in capsys.readouterr().err
    assert changelog.read_text(encoding="utf-8") == CHANGELOG
