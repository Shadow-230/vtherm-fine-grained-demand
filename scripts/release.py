"""Check a release tag and prepare its GitHub release; the release workflow runs it.

The repository owner pushes a tag ``v<version>`` on ``main``; no file changes for a release, and
the repository's ``manifest.json`` says ``0.0.0``. The workflow reads the published releases
(drafts left out) with ``gh api`` into a file. This checks the tag: a version the project uses,
newer than every published release, the changelog's ``[Unreleased]`` holding its notes and the
regular release before it filed under its own section. It then zips the integration's folder
from the tag's tree in git, never the working folder, with the tag's version written into the
zip's ``manifest.json``, reopens the zip and compares it with the tree, and writes the notes from
``[Unreleased]``. HACS installs that zip. The workflow drafts the release from
them; the owner reads the draft and publishes it. A refusal writes neither notes nor zip.

    release.py <tag> --published <file> [--ref <ref>] --notes <file> --package <file>
               [--output <file>]

After a regular release, ``release.py --file <tag> --date <YYYY-MM-DD>`` moves the items
``[Unreleased]`` held at the tag under a new ``## [<version>] — <date>`` in the working folder's
changelog; items added since stay.

It runs on the runner's own Python (3.12 on ubuntu-latest), so it keeps to what that version
reads.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import zipfile
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "vtherm_zone_boiler_demand"
PACKAGE = f"{DOMAIN}.zip"
# A number with no leading zero: "0", "7", "10", never "07".
_NUMBER = r"(?:0|[1-9][0-9]*)"
TAG = re.compile(
    rf"v(?P<version>(?P<major>{_NUMBER})\.(?P<minor>{_NUMBER})\.(?P<patch>{_NUMBER})"
    rf"(?:-(?P<kind>beta|rc)\.(?P<number>{_NUMBER}))?)"
)
# The product's name in a release's title: the short one, without "for Versatile Thermostat".
TITLE_NAME = "Zone Boiler Demand"
REPOSITORY = "https://github.com/Shadow-230/vtherm-zone-boiler-demand"
GUIDE = REPOSITORY + "/blob/{tag}/docs/en/user-guide/user-guide.md#installation"
# A regular version's filed section of the changelog: ``## [X.Y.Z]``, no beta or candidate.
FILED = re.compile(rf"## \[{_NUMBER}\.{_NUMBER}\.{_NUMBER}\]")
# A line that starts a block of its own in Markdown, rather than going on with the one above.
BLOCK = re.compile(r"(#|\||>|```|[-*+] |\d+\. )")
CHANGELOG = "CHANGELOG.md"
UNRELEASED = "## [Unreleased]"
FOLDER = f"custom_components/{DOMAIN}/"
MANIFEST = "manifest.json"
NO_MANIFEST = "manifest.json: no version for the zip"
PUBLISHED_ERROR = "the published releases could not be read: nothing checked, nothing drafted"
# Every entry of the zip carries this time, so the same tree gives the same zip.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
GIT_TIMEOUT = 60


class ReleaseError(Exception):
    """The tag cannot be released as it stands."""


class _GitFailed(ReleaseError):
    """Git ran and answered with an error."""


@dataclass(frozen=True)
class Release:
    """What the draft release is made of."""

    tag: str
    version: str
    prerelease: bool
    title: str
    notes: str


@dataclass(frozen=True)
class Published:
    """One published release: its tag and whether it is a pre-release."""

    tag: str
    prerelease: bool


def version_of(tag: str) -> tuple[str, str | None]:
    """The version a tag names, and its kind: beta, rc, or None for a release."""
    match = TAG.fullmatch(tag)
    if match is None:
        raise ReleaseError(
            f"{tag or 'an empty tag'}: a release tag is v<MAJOR.MINOR.PATCH>, with -beta.N or "
            "-rc.N for a pre-release, no number with a leading zero (CONTRIBUTING.md)"
        )
    return match["version"], match["kind"]


def _order(tag: str) -> tuple[int, int, int, int, int]:
    """Where a tag stands among the versions: a beta, then a release candidate, then the
    release, each by its number."""
    match = TAG.fullmatch(tag)
    if match is None:
        version_of(tag)  # raises
        raise AssertionError(tag)
    stage = {"beta": 0, "rc": 1, None: 2}[match["kind"]]
    return (
        int(match["major"]),
        int(match["minor"]),
        int(match["patch"]),
        stage,
        int(match["number"] or 0),
    )


def parse_published(text: str) -> list[Published]:
    """The published releases, one ``<tag> <true|false>`` per line, as ``gh api`` prints them.
    No line at all is an empty list: the repository's first release has none before it
    (``check_changelog`` decides whether that is believable)."""
    published: list[Published] = []
    seen: set[str] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = re.fullmatch(r"([^ \t]+)[ \t]([^ \t]+)", line)
        if match is None:
            raise ReleaseError(f"{PUBLISHED_ERROR} (line {number}: {line!r} is no tag and flag)")
        tag, flag = match[1], match[2]
        try:
            _, kind = version_of(tag)
        except ReleaseError as error:
            raise ReleaseError(f"{PUBLISHED_ERROR} (line {number}: {error})") from error
        if flag not in ("true", "false"):
            raise ReleaseError(
                f"{PUBLISHED_ERROR} (line {number}: {flag!r} is neither true nor false)"
            )
        if tag in seen:
            raise ReleaseError(f"{PUBLISHED_ERROR} (line {number}: {tag} is listed twice)")
        prerelease = flag == "true"
        if prerelease != (kind is not None):
            marked = "a pre-release" if prerelease else "a regular release"
            raise ReleaseError(
                f"{PUBLISHED_ERROR} (line {number}: {tag} is marked {marked}, its tag says not)"
            )
        seen.add(tag)
        published.append(Published(tag, prerelease))
    return published


def read_published(path: Path | None) -> list[Published]:
    """The published releases from the file ``--published`` names."""
    if path is None:
        raise ReleaseError(f"{PUBLISHED_ERROR} (--published is missing)")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ReleaseError(f"{PUBLISHED_ERROR} ({path}: {error})") from error
    return parse_published(text)


def check_order(tag: str, published: Sequence[Published]) -> None:
    """Refuse a tag that is not newer than every published release; the tag's own release,
    published already from GitHub's form, is left out."""
    current = _order(tag)
    others = [release.tag for release in published if release.tag != tag]
    if not others:
        return
    newest = max(others, key=_order)
    if current <= _order(newest):
        raise ReleaseError(f"{tag} is not newer than {newest}, the newest published release")


def release_before(tag: str, published: Sequence[Published]) -> str | None:
    """The newest published regular release older than the tag; None where there is none."""
    current = _order(tag)
    older = [
        release.tag
        for release in published
        if not release.prerelease and _order(release.tag) < current
    ]
    return max(older, key=_order) if older else None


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


def _unreleased_lines(lines: list[str]) -> tuple[int, int]:
    """Where ``[Unreleased]`` stands: its heading's line, and the line its section ends before."""
    sections = [i for i, line in enumerate(lines) if line.startswith("## [")]
    heads = [i for i in sections if lines[i].startswith(UNRELEASED)]
    if not heads:
        raise ReleaseError("CHANGELOG.md: [Unreleased] is empty: nothing to release")
    if len(heads) > 1 or heads[0] != sections[0]:
        raise ReleaseError("CHANGELOG.md: [Unreleased] must be one, and first")
    end = sections[1] if len(sections) > 1 else len(lines)
    return heads[0], end


def _level(line: str) -> int:
    """A Markdown heading's level; 0 for a line that is no heading."""
    stripped = line.lstrip()
    return len(stripped) - len(stripped.lstrip("#")) if stripped.startswith("#") else 0


def _drop_empty_headings(body: list[str]) -> list[str]:
    """The lines with every ``###`` (or deeper) heading that has nothing under it left out, and
    the blank lines after it: an empty ``### Changed`` must not reach the notes."""
    while True:
        kept: list[str] = []
        code = False
        i = 0
        while i < len(body):
            line = body[i]
            if line.lstrip().startswith("```"):
                code = not code
            elif not code and _level(line) >= 3:
                after = i + 1
                while after < len(body) and not body[after].strip():
                    after += 1
                if after == len(body) or 0 < _level(body[after]) <= _level(line):
                    i = after
                    continue
            kept.append(line)
            i += 1
        if kept == body:
            return kept
        body = kept


def unreleased(changelog: str) -> str:
    """The text of ``[Unreleased]``, its heading and its empty ``###`` headings left out."""
    lines = changelog.splitlines()
    start, end = _unreleased_lines(lines)
    body = lines[start + 1 : end]
    if all(not line.strip() or line.lstrip().startswith("###") for line in body):
        raise ReleaseError("CHANGELOG.md: [Unreleased] is empty: nothing to release")
    return "\n".join(_drop_empty_headings(body)).strip()


def check_changelog(changelog: str, tag: str, published: Sequence[Published]) -> str:
    """Check the changelog for this tag; ``[Unreleased]``'s text, the release's notes. An empty
    list of published releases passes only while the changelog has no filed regular version: this
    repository's first release. Once one is filed, an empty list is a wrong read and is refused,
    as the tag's order could not be checked."""
    version, _ = version_of(tag)
    text = unreleased(changelog)
    lines = changelog.splitlines()
    if any(line.startswith(f"## [{version}]") for line in lines):
        raise ReleaseError(f"CHANGELOG.md already has [{version}]: filed before")
    if not published and any(FILED.match(line) for line in lines):
        raise ReleaseError(f"{PUBLISHED_ERROR} (no release listed)")
    before = release_before(tag, published)
    if before is not None:
        before_version, _ = version_of(before)
        try:
            changelog_section(changelog, before_version)
        except ReleaseError as error:
            raise ReleaseError(
                f"CHANGELOG.md has no section [{before_version}]: file {before_version}'s "
                "bookkeeping first, or its notes repeat"
            ) from error
    return text


def _git(root: Path, *args: str) -> bytes:
    """Run git in ``root``; its output, or a refusal on any failure, never an empty answer."""
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        message = error.stderr.decode("utf-8", "replace").strip()
        raise _GitFailed(f"git {args[0]} failed: {message or error}") from error
    except subprocess.TimeoutExpired as error:
        raise ReleaseError(f"git {args[0]} took over {GIT_TIMEOUT} s") from error
    except OSError as error:
        raise ReleaseError(f"git cannot run here: {error}") from error
    return done.stdout


def _commit(root: Path, ref: str) -> str:
    """The commit a tag or commit names; a refusal where git cannot read it."""
    if not ref or ref.startswith("-"):
        raise ReleaseError(f"{ref or 'an empty ref'}: git cannot read it here")
    try:
        out = _git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    except _GitFailed as error:
        raise ReleaseError(f"{ref}: git cannot read it here") from error
    commit = out.decode("ascii", "replace").strip()
    if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit) is None:
        raise ReleaseError(f"{ref}: git cannot read it here")
    return commit


def _changelog_at(root: Path, ref: str, commit: str) -> str:
    """The changelog in a commit's tree."""
    try:
        return _git(root, "cat-file", "blob", f"{commit}:{CHANGELOG}").decode("utf-8")
    except _GitFailed as error:
        raise ReleaseError(f"{ref}: no {CHANGELOG} in its tree") from error
    except UnicodeDecodeError as error:
        raise ReleaseError(f"{ref}: its {CHANGELOG} is not UTF-8") from error


def _tree(root: Path, commit: str) -> dict[str, tuple[str, str]]:
    """The integration's files in a commit's tree, each name in the folder with its mode and
    object. A link or a submodule refuses; no ``__pycache__``, no ``.pyc``."""
    out = _git(root, "ls-tree", "-r", "-z", "--full-tree", commit, "--", FOLDER)
    files: dict[str, tuple[str, str]] = {}
    for entry in out.split(b"\0"):
        if not entry:
            continue
        info, _, raw = entry.partition(b"\t")
        path = raw.decode("utf-8", "surrogateescape")
        if not path.startswith(FOLDER):
            continue
        mode, kind, obj = info.decode("ascii").split(" ")
        name = path[len(FOLDER) :]
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ReleaseError(f"{path}: not a regular file in the tree (mode {mode}): no zip")
        if "__pycache__" in name.split("/") or name.endswith(".pyc"):
            continue
        files[name] = (mode, obj)
    if not files:
        raise ReleaseError(f"{FOLDER} is not in the tree: no zip")
    return files


def _manifest(data: bytes) -> dict[str, object]:
    """The manifest's JSON object, with a string ``version``."""
    try:
        manifest = json.loads(data.decode("utf-8"))
    except ValueError as error:  # UnicodeDecodeError too
        raise ReleaseError(NO_MANIFEST) from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("version"), str):
        raise ReleaseError(NO_MANIFEST)
    return manifest


def _render_manifest(manifest: dict[str, object], version: str) -> bytes:
    """The manifest with only its version replaced, key order kept."""
    written = dict(manifest)
    written["version"] = version
    return (json.dumps(written, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _contents(root: Path, ref: str, version: str) -> dict[str, tuple[str, bytes]]:
    """What the zip must hold: each name with its mode and bytes, the manifest's version set."""
    tree = _tree(root, _commit(root, ref))
    if MANIFEST not in tree:
        raise ReleaseError(NO_MANIFEST)
    contents: dict[str, tuple[str, bytes]] = {}
    for name, (mode, obj) in sorted(tree.items()):
        data = _git(root, "cat-file", "blob", obj)
        if name == MANIFEST:
            data = _render_manifest(_manifest(data), version)
        contents[name] = (mode, data)
    return contents


def prepare(
    tag: str, published: Sequence[Published], root: Path = ROOT, ref: str | None = None
) -> Release:
    """Check the tag, its order among the published releases, and the changelog and the
    manifest in the ref's tree (the tag's by default); the title and the notes."""
    version, kind = version_of(tag)
    check_order(tag, published)
    source = tag if ref is None else ref
    commit = _commit(root, source)
    text = check_changelog(_changelog_at(root, source, commit), tag, published)
    tree = _tree(root, commit)
    if MANIFEST not in tree:
        raise ReleaseError(NO_MANIFEST)
    _manifest(_git(root, "cat-file", "blob", tree[MANIFEST][1]))
    # "Zone Boiler Demand v<version>", a beta's and a release candidate's too; the notes begin with
    # their sections, the title saying the version already.
    title = f"{TITLE_NAME} {tag}"
    notes: list[str] = []
    if kind:
        notes += [
            "A pre-release, for testing. Home Assistant offers it only once the repository's "
            f"pre-release switch is on: [installation]({GUIDE.format(tag=tag)}).",
            "",
        ]
    notes += [unwrap(text), ""]
    if (before := release_before(tag, published)) is not None:
        notes += [f"**Full Changelog**: {REPOSITORY}/compare/{before}...{tag}", ""]
    return Release(tag, version, kind is not None, title, "\n".join(notes))


def _remove(path: Path) -> None:
    """Delete a file this script writes; a folder there, or a file that cannot be deleted,
    refuses."""
    if path.is_dir() and not path.is_symlink():
        raise ReleaseError(f"{path}: a folder, not a file: nothing written")
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise ReleaseError(f"{path}: cannot be deleted: {error}") from error


def _discard(paths: Sequence[Path], error: BaseException) -> None:
    """Delete what a refused run wrote; where that fails too, say so with the refusal."""
    problems: list[str] = []
    for path in paths:
        try:
            _remove(path)
        except ReleaseError as problem:
            problems.append(str(problem))
    if problems and isinstance(error, ReleaseError):
        raise ReleaseError(f"{error}; and {'; '.join(problems)}") from error


def package(root: Path, ref: str, target: Path, version: str) -> list[str]:
    """Zip the integration's folder from the ref's tree, its files at the archive's top and the
    manifest's version set; the names written. A zip begun and not finished is deleted."""
    contents = _contents(root, ref, version)
    names = sorted(contents)
    if target.is_dir() and not target.is_symlink():
        raise ReleaseError(f"{target}: a folder, not a file: nothing written")
    try:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                mode, data = contents[name]
                info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100000 | int(mode[-3:], 8)) << 16
                archive.writestr(info, data)
    # OSError: the file; ValueError (UnicodeError among them): a name the zip cannot hold.
    except (OSError, ValueError) as error:
        refusal = ReleaseError(f"{target}: the zip cannot be written: {error}")
        _discard([target], refusal)
        raise refusal from error
    except BaseException as error:
        _discard([target], error)
        raise
    return names


def verify_package(root: Path, ref: str, target: Path, version: str) -> None:
    """Reopen the zip and compare it with the ref's tree: the manifest's version is the tag's,
    every other name and byte is the tree's, no name more and none less."""
    expected = _contents(root, ref, version)
    try:
        with zipfile.ZipFile(target) as archive:
            listed = archive.namelist()
            found = {name: archive.read(name) for name in listed}
    # What zipfile raises for a file it cannot open, a member it cannot unpack (an unknown or
    # encrypted method, a bad checksum, a broken stream) or a name it cannot decode.
    except (
        OSError,
        EOFError,
        KeyError,
        NotImplementedError,
        RuntimeError,
        ValueError,
        zipfile.BadZipFile,
        zlib.error,
    ) as error:
        raise ReleaseError(f"{target}: the zip cannot be read back: {error}") from error
    if MANIFEST in found:
        try:
            said = json.loads(found[MANIFEST].decode("utf-8"))
        except ValueError:  # UnicodeDecodeError too; one class keeps Python 3.12's syntax
            said = None
        written = said.get("version") if isinstance(said, dict) else None
        if written != version:
            raise ReleaseError(f"the zip's manifest says {written!r}, the tag {version!r}")
    differ = {name for name in listed if listed.count(name) > 1}
    differ |= set(found) ^ set(expected)
    differ |= {name for name in set(found) & set(expected) if found[name] != expected[name][1]}
    if differ:
        raise ReleaseError(f"the zip differs from {ref}'s tree: {', '.join(sorted(differ))}")


def _groups(body: list[str], where: str) -> list[tuple[str, list[str]]]:
    """``[Unreleased]``'s lines as its ``###`` headings, each with its items in order. An item is
    a line starting ``- `` and the lines after it up to the next item, heading or blank line."""
    groups: list[tuple[str, list[list[str]]]] = []
    item: list[str] | None = None
    for line in body:
        if line.startswith("###"):
            groups.append((line.rstrip(), []))
            item = None
        elif not line.strip():
            item = None
        elif line.startswith("- "):
            if not groups:
                raise ReleaseError(
                    f"CHANGELOG.md{where}: an item in [Unreleased] stands under no ### heading: "
                    "file it by hand"
                )
            item = [line]
            groups[-1][1].append(item)
        elif item is not None:
            item.append(line)
        else:
            raise ReleaseError(
                f"CHANGELOG.md{where}: [Unreleased] holds {line!r}, no item: file it by hand"
            )
    return [(heading, ["\n".join(lines) for lines in items]) for heading, items in groups]


def file_release(root: Path, tag: str, date: str) -> None:
    """Move the items ``[Unreleased]`` held at the tag under ``## [<version>] — <date>`` in the
    working folder's changelog; items added since stay. A refusal writes nothing."""
    version, kind = version_of(tag)
    if kind is not None:
        raise ReleaseError(
            f"{tag}: a beta or a release candidate gets no bookkeeping: [Unreleased] stays for "
            "the release"
        )
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date) is None:
            raise ValueError(date)
        datetime.date.fromisoformat(date)
    except ValueError as error:
        raise ReleaseError(
            f"--date {date or '(missing)'}: the release's date is YYYY-MM-DD"
        ) from error
    try:
        commit = _commit(root, f"refs/tags/{tag}")
    except ReleaseError as error:
        raise ReleaseError(f"{tag}: no such tag here: fetch it first") from error
    at_tag = _changelog_at(root, tag, commit).splitlines()
    start, end = _unreleased_lines(at_tag)
    held = _groups(at_tag[start + 1 : end], f" at {tag}")
    if not any(items for _, items in held):
        raise ReleaseError(f"CHANGELOG.md at {tag}: [Unreleased] is empty: nothing to file")

    path = root / CHANGELOG
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise ReleaseError(f"{path}: cannot be read: {error}") from error
    if any(line.startswith(f"## [{version}]") for line in lines):
        raise ReleaseError(f"CHANGELOG.md already has [{version}]: filed before")
    start, end = _unreleased_lines(lines)
    current = _groups(lines[start + 1 : end], "")

    moved: list[tuple[str, list[str]]] = []
    for heading, items in held:
        for item in items:
            group = next(
                (kept for title, kept in current if title == heading and item in kept), None
            )
            if group is None:
                first = item.splitlines()[0]
                raise ReleaseError(
                    f"CHANGELOG.md: an item {tag} held is no longer in [Unreleased] under "
                    f"{heading}: {first[:80]!r}: file it by hand"
                )
            group.remove(item)
            into = next((kept for title, kept in moved if title == heading), None)
            if into is None:
                into = []
                moved.append((heading, into))
            into.append(item)

    written: list[str] = [*lines[: start + 1], ""]
    for heading, items in current:
        if items:
            written += [heading, "", *items, ""]
    written += [f"## [{version}] — {date}", ""]
    for heading, items in moved:
        written += [heading, "", *items, ""]
    rest = lines[end:]
    if rest:
        written += rest
    else:
        while written and not written[-1]:
            written.pop()
    try:
        path.write_text("\n".join(written) + "\n", encoding="utf-8")
    except OSError as error:
        raise ReleaseError(f"{path}: cannot be written: {error}") from error


def _release(args: argparse.Namespace, root: Path) -> None:
    """Check the tag, write the zip and check it, then the notes and the outputs. The notes and
    the zip an earlier run left at the paths given are deleted first, so a refusal at any point
    leaves neither."""
    targets = [path for path in (args.notes, args.package) if path is not None]
    for path in targets:
        _remove(path)
    try:
        if args.tag is None:
            raise ReleaseError("no tag given: release.py <tag> --published <file> …")
        if args.notes is None or args.package is None:
            raise ReleaseError(f"{args.tag}: --notes and --package are needed")
        if args.date is not None:
            raise ReleaseError("--date goes only with --file")
        published = read_published(args.published)
        ref = args.tag if args.ref is None else args.ref
        release = prepare(args.tag, published, root, ref)
        package(root, ref, args.package, release.version)
        verify_package(root, ref, args.package, release.version)
        outputs = f"title={release.title}\nprerelease={str(release.prerelease).lower()}\n"
        try:
            args.notes.write_text(release.notes, encoding="utf-8")
            if args.output is None:
                print(outputs, end="")
            else:
                with args.output.open("a", encoding="utf-8") as output:
                    output.write(outputs)
        except OSError as error:
            raise ReleaseError(f"the notes or the outputs cannot be written: {error}") from error
    except BaseException as error:
        _discard(targets, error)
        raise


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """Check the tag, write the notes and the zip, and tell the workflow the rest; or, with
    ``--file``, file a published release's items in the changelog."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("tag", nargs="?", help="the pushed tag, e.g. v0.2.7")
    parser.add_argument("--published", type=Path, help="the published releases, from gh api")
    parser.add_argument("--ref", help="the tag or commit whose tree is released (the tag)")
    parser.add_argument("--notes", type=Path, help="where to write the notes")
    parser.add_argument("--package", type=Path, help="where to write the zip")
    parser.add_argument("--output", type=Path, help="the step's $GITHUB_OUTPUT")
    parser.add_argument("--file", metavar="TAG", help="file this published release's items")
    parser.add_argument("--date", help="the release's publication date, YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        if args.file is not None:
            others = (args.tag, args.published, args.ref, args.notes, args.package, args.output)
            if any(value is not None for value in others):
                raise ReleaseError("--file takes only --date")
            file_release(root, args.file, "" if args.date is None else args.date)
        else:
            _release(args, root)
    except ReleaseError as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
