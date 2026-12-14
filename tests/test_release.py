"""The release check (``scripts/release.py``): the tag, the manifest, the changelog, the notes and
the package."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import release

ROOT = Path(__file__).resolve().parents[1]


def make_root(tmp_path: Path, version: str, changelog: str) -> Path:
    """A repository with the integration's manifest at ``version`` and ``changelog``."""
    package = tmp_path / "custom_components" / release.DOMAIN
    package.mkdir(parents=True)
    (package / "manifest.json").write_text(json.dumps({"version": version}), encoding="utf-8")
    (package / "__init__.py").write_text('"""x"""\n', encoding="utf-8")
    cache = package / "__pycache__"
    cache.mkdir()
    (cache / "x.pyc").write_bytes(b"")
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return tmp_path


CHANGELOG = """# Changelog

## [Unreleased]

## [0.1.0-beta.1] - 2027-01-10

### Added
- The first beta: it watches
  and does not control.

## [0.0.9] - 2026-12-31

- Older.
"""


@pytest.mark.parametrize(
    ("tag", "version", "kind"),
    [
        ("v0.1.0", "0.1.0", None),
        ("v0.1.0-beta.1", "0.1.0-beta.1", "beta"),
        ("v1.2.3-rc.4", "1.2.3-rc.4", "rc"),
    ],
)
def test_version_of_a_release_tag(tag: str, version: str, kind: str | None) -> None:
    assert release.version_of(tag) == (version, kind)


@pytest.mark.parametrize(
    "tag", ["0.1.0", "v0.1", "v0.1.0-alpha.1", "v0.1.0-beta", "v0.1.0 ", "", "v01.0.x"]
)
def test_a_tag_that_is_no_version_is_refused(tag: str) -> None:
    """Negative: anything but v<MAJOR.MINOR.PATCH>[-beta.N|-rc.N]."""
    with pytest.raises(release.ReleaseError):
        release.version_of(tag)


def test_previous_tag_orders_betas_before_candidates_before_the_release() -> None:
    tags = ["v0.1.0-beta.1", "v0.1.0-beta.2", "v0.1.0-rc.1", "v0.0.9", "not-a-tag", "v0.2.0"]
    assert release.previous_tag("v0.1.0", tags) == "v0.1.0-rc.1"
    assert release.previous_tag("v0.1.0-rc.1", tags) == "v0.1.0-beta.2"
    assert release.previous_tag("v0.1.0-beta.1", tags) == "v0.0.9"
    assert release.previous_tag("v0.0.9", tags) is None


def test_prepare_a_beta(tmp_path: Path) -> None:
    root = make_root(tmp_path, "0.1.0-beta.1", CHANGELOG)
    prepared = release.prepare("v0.1.0-beta.1", root, tags=["v0.0.9"])
    assert prepared.title == "VTherm Fine-Grained Demand v0.1.0-beta.1"
    assert prepared.prerelease is True
    assert "- The first beta: it watches and does not control." in prepared.notes
    assert "Older." not in prepared.notes
    assert "pre-release" in prepared.notes
    assert prepared.notes.rstrip().endswith("compare/v0.0.9...v0.1.0-beta.1")


def test_prepare_a_release_without_an_earlier_tag(tmp_path: Path) -> None:
    root = make_root(tmp_path, "0.0.9", CHANGELOG)
    prepared = release.prepare("v0.0.9", root)
    assert prepared.prerelease is False
    assert prepared.title == "VTherm Fine-Grained Demand v0.0.9"
    assert prepared.notes.strip() == "- Older."


def test_a_tag_other_than_the_manifest_is_refused(tmp_path: Path) -> None:
    """Negative: the manifest says another version."""
    root = make_root(tmp_path, "0.1.0", CHANGELOG)
    with pytest.raises(release.ReleaseError, match=r"manifest\.json"):
        release.prepare("v0.1.0-beta.1", root)


@pytest.mark.parametrize(
    "changelog",
    [
        "# Changelog\n\n## [Unreleased]\n",
        "# Changelog\n\n## [0.1.0] - 2027-01-10\n\n## [0.0.9]\n- x\n",
    ],
)
def test_a_version_without_its_changelog_section_is_refused(tmp_path: Path, changelog: str) -> None:
    """Negative: no section, or an empty one."""
    root = make_root(tmp_path, "0.1.0", changelog)
    with pytest.raises(release.ReleaseError, match=r"CHANGELOG\.md"):
        release.prepare("v0.1.0", root)


def test_unwrap_keeps_blocks_on_their_own_lines() -> None:
    text = "A line\nwrapped.\n\n- item\n  goes on\n- next\n\n```\ncode\nkept\n```\n| a |\n| b |"
    assert release.unwrap(text) == (
        "A line wrapped.\n\n- item goes on\n- next\n\n```\ncode\nkept\n```\n| a |\n| b |"
    )


def test_package_zips_the_integration_without_caches(tmp_path: Path) -> None:
    root = make_root(tmp_path, "0.1.0", CHANGELOG)
    target = tmp_path / "out.zip"
    assert release.package(root, target) == ["__init__.py", "manifest.json"]
    with zipfile.ZipFile(target) as archive:
        assert sorted(archive.namelist()) == ["__init__.py", "manifest.json"]


def test_main_refuses_a_bad_tag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: the workflow fails with GitHub's error line, writing nothing."""
    notes = tmp_path / "notes.md"
    code = release.main(["v0.1", "--notes", str(notes), "--package", str(tmp_path / "x.zip")])
    assert code == 1
    assert capsys.readouterr().out.startswith("::error::")
    assert not notes.exists()


def test_the_repository_is_consistent() -> None:
    """The manifest's version is a version the release check takes."""
    manifest = json.loads(
        (ROOT / "custom_components" / release.DOMAIN / "manifest.json").read_text(encoding="utf-8")
    )
    assert release.version_of(f"v{manifest['version']}")[0] == manifest["version"]
