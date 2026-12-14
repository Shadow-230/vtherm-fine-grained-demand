"""Check a release tag and prepare its GitHub release; the release workflow runs it.

The repository owner pushes a tag ``v<version>`` on ``main``. This checks that the tag is a
version the project uses and the one in the manifest, with its section in the changelog, then
writes the release notes and packages the integration for a manual installation. The workflow
drafts the release from them; the owner reads the draft and publishes it.

It runs on the runner's own Python (3.12 on ubuntu-latest), so it keeps to what that version
reads.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "vtherm_fine_grained_demand"
PACKAGE = f"{DOMAIN}.zip"
TAG = re.compile(
    r"v(?P<version>(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)"
    r"(?:-(?P<kind>beta|rc)\.(?P<number>\d+))?)"
)
PRODUCT = "VTherm Fine-Grained Demand"
REPOSITORY = "https://github.com/Shadow-230/vtherm-fine-grained-demand"
GUIDE = REPOSITORY + "/blob/{tag}/README.md#installation"
# A line that starts a block of its own in Markdown, rather than going on with the one above.
BLOCK = re.compile(r"(#|\||>|```|[-*+] |\d+\. )")


class ReleaseError(Exception):
    """The tag cannot be released as it stands."""


@dataclass(frozen=True)
class Release:
    """What the draft release is made of."""

    tag: str
    version: str
    prerelease: bool
    title: str
    notes: str


def version_of(tag: str) -> tuple[str, str | None]:
    """The version a tag names, and its kind: beta, rc, or None for a release."""
    match = TAG.fullmatch(tag)
    if match is None:
        raise ReleaseError(
            f"{tag}: a release tag is v<MAJOR.MINOR.PATCH>, with -beta.N or -rc.N for a "
            "pre-release (CONTRIBUTING.md)"
        )
    return match["version"], match["kind"]


def _order(tag: str) -> tuple[int, int, int, int, int] | None:
    """Where a tag stands among the versions: a beta, then a release candidate, then the
    release; None for a tag that is no version."""
    match = TAG.fullmatch(tag)
    if match is None:
        return None
    stage = {"beta": 0, "rc": 1, None: 2}[match["kind"]]
    return (
        int(match["major"]),
        int(match["minor"]),
        int(match["patch"]),
        stage,
        int(match["number"] or 0),
    )


def previous_tag(tag: str, tags: Iterable[str]) -> str | None:
    """The newest version tag before this one, of any kind; None for the first."""
    current = _order(tag)
    earlier: list[tuple[tuple[int, int, int, int, int], str]] = []
    for other in tags:
        order = _order(other)
        if order is not None and current is not None and order < current:
            earlier.append((order, other))
    return max(earlier)[1] if earlier else None


def unwrap(text: str) -> str:
    """Join the lines the changelog wraps at 100 characters: GitHub shows every line break of
    a release's notes. Headings, list items, tables, quotes and code keep their own lines."""
    lines: list[str] = []
    code = False
    for line in text.splitlines():
        stripped = line.strip()
        joins = (
            not code
            and bool(stripped)
            and bool(lines)
            and bool(lines[-1].strip())
            and BLOCK.match(stripped) is None
            and not lines[-1].lstrip().startswith(("#", "|", "```"))
        )
        if stripped.startswith("```"):
            code = not code
        if joins:
            lines[-1] = f"{lines[-1].rstrip()} {stripped}"
        else:
            lines.append(line)
    return "\n".join(lines)


def changelog_section(changelog: str, version: str) -> str:
    """The text of the changelog's section for this version, its heading left out."""
    lines = changelog.splitlines()
    heading = f"## [{version}]"
    start = next((i for i, line in enumerate(lines) if line.startswith(heading)), None)
    if start is None:
        raise ReleaseError(f"CHANGELOG.md has no section {heading}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")), len(lines))
    section = "\n".join(lines[start + 1 : end]).strip()
    if not section:
        raise ReleaseError(f"CHANGELOG.md: the section {heading} is empty")
    return section


def prepare(tag: str, root: Path = ROOT, tags: Iterable[str] = ()) -> Release:
    """Check the tag against the manifest and the changelog; the title and the notes, with a
    link comparing it with the version before it among ``tags``."""
    version, kind = version_of(tag)
    manifest_path = root / "custom_components" / DOMAIN / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("version") != version:
        raise ReleaseError(
            f"{tag}: manifest.json says {manifest.get('version')!r}, the tag {version!r}"
        )
    section = changelog_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    # "VTherm Fine-Grained Demand v<version>", a beta's and a release candidate's too; the
    # notes begin with their sections, the title saying the version already.
    title = f"{PRODUCT} {tag}"
    notes: list[str] = []
    if kind:
        notes += [
            "A pre-release, for testing. Home Assistant offers it only once the repository's "
            f"pre-release switch is on: [installation]({GUIDE.format(tag=tag)}).",
            "",
        ]
    notes += [unwrap(section), ""]
    if (previous := previous_tag(tag, tags)) is not None:
        notes += [f"**Full Changelog**: {REPOSITORY}/compare/{previous}...{tag}", ""]
    return Release(tag, version, kind is not None, title, "\n".join(notes))


def git_tags(root: Path = ROOT) -> list[str]:
    """The repository's version tags; none where git cannot list them."""
    try:
        listed = subprocess.run(
            ["git", "tag", "--list", "v*"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except OSError:
        return []
    except subprocess.SubprocessError:
        return []
    return listed.stdout.split()


def package(root: Path, target: Path) -> list[str]:
    """Zip the integration's folder, its files at the archive's top; the names written."""
    source = root / "custom_components" / DOMAIN
    names: list[str] = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_dir() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            name = path.relative_to(source).as_posix()
            archive.write(path, name)
            names.append(name)
    return names


def main(argv: list[str] | None = None) -> int:
    """Check the tag, write the notes and the package, and tell the workflow the rest."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("tag", help="the pushed tag, e.g. v0.1.0-beta.1")
    parser.add_argument("--notes", type=Path, required=True, help="where to write the notes")
    parser.add_argument("--package", type=Path, required=True, help="where to write the zip")
    parser.add_argument("--output", type=Path, help="the step's $GITHUB_OUTPUT")
    args = parser.parse_args(argv)
    try:
        release = prepare(args.tag, tags=git_tags())
    except ReleaseError as error:
        print(f"::error::{error}")
        return 1
    args.notes.write_text(release.notes, encoding="utf-8")
    package(ROOT, args.package)
    outputs = f"title={release.title}\nprerelease={str(release.prerelease).lower()}\n"
    if args.output is None:
        print(outputs, end="")
    else:
        with args.output.open("a", encoding="utf-8") as output:
            output.write(outputs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
