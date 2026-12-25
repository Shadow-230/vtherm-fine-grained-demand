"""The documents' guards (DC5, ``docs/en/development/plans/plan-dc-docs-corrections.md``).

Plain file reads, no Home Assistant, a few seconds long. Every check is a function that takes a
root folder and returns findings (file, line, message), so the same check runs on the real
repository (DC5.1) and on made-up document trees that hold the fault it looks for (DC5.2).

The checks:

1. every internal link and anchor of every tracked Markdown file resolves: Markdown links and
   pictures, the ``src`` and ``href`` of ``<img>`` and ``<a>``, and the full GitHub addresses of
   the repository's own files (``blob``, ``tree``, raw);
2. which documents are current is read from the maps' status column; every current document has
   its Polish twin, with the same headings by count, level and number; the README pair too;
3. the map lists every document under ``docs/<language>/``; each board (English and Polish)
   links every plan in exactly one row; the reviews' index lists every review;
4. every entity name and repair title of the translations stands in the user guide as the guide
   marks names (in bold, or as a table's first cell), and the number a "(N variants)" note gives
   equals the number of repair issues with that base;
5. no current document says "before the first release" or "not released", nor the Polish for
   each;
6. the user guide, English and Polish, in plain words (DR.16,
   ``docs/en/development/plans/plan-dr-docs-second-correction.md``): no sentence over 40 words
   and no block over 150 words in a section a pass has finished, and in the rest of the guide
   no more of them than the ceilings the last pass reached.
"""

from __future__ import annotations

import json
import posixpath
import re
import subprocess
import textwrap
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO = Path(__file__).resolve().parents[1]

LANGUAGES = ("en", "pl")
TRANSLATIONS = "custom_components/vtherm_smart_boiler/translations"
BOARD = "docs/en/development/plan.md"
BOARD_PL = "docs/pl/development/plan.md"
BOARDS = (BOARD, BOARD_PL)
PLANS_DIR = "docs/en/development/plans"
REVIEWS_DIR = "docs/en/development/reviews"

# Links that leave a tracked file pointing at what the repository does not hold, each with its
# reason: (the file that links, the path it links, resolved from the repository's root).
LINK_ALLOW_LIST: Mapping[tuple[str, str], str] = {
    ("CLAUDE.md", "home-assessment.md"): (
        "the author's own assessment: private and git-ignored on purpose; the file says so"
    ),
}

# Current documents with no Polish twin, each with its reason (path under docs/en/).
ENGLISH_ONLY_CURRENT: Mapping[str, str] = {
    "testing/reports/unreleased.md": (
        "every test report is English only, the one in work too (the owner, 2026-12-20, DC-D3)"
    ),
}

# Documents outside docs/ that are current too (the maps' text says so: "the other files at the
# top of the repository"). CLAUDE.md and the changelog are not among them.
TOP_LEVEL_CURRENT = ("README.md", "README.pl.md", "CONTRIBUTING.md")

# Entities and repair issues the guide leaves out on purpose, each with its reason. The key is
# the translation's path (entity.<platform>.<key>, issues.<key>). The comfort correction is not
# offered (the owner's decision of 2026-12-08, scope.md), so its entities are not described.
GUIDE_LEFT_OUT: Mapping[str, str] = {
    "entity.binary_sensor.alarm_correction_at_limit": "the comfort correction is not offered",
    "entity.button.reset_comfort_correction": "the comfort correction is not offered",
    # Both come up only with the comfort correction at its limit for three hours (control.py,
    # _follow_curve_too_low); they get their rows when the correction is offered again.
    "issues.curve_too_low": "the comfort correction is not offered",
    "issues.room_short_at_limit": "the comfort correction is not offered",
}

# The labels of the boards' first column for a row that was never in a release (lower case).
BOARD_LABELS = ("not released", "niewydane")

_STATUSES = {
    "current": "current",
    "aktualny": "current",
    "history": "history",
    "historia": "history",
}

# What a current document must not say, per language.
_FORBIDDEN: tuple[tuple[str, str], ...] = (
    ("en", r"before\s+the\s+first\s+release"),
    # "not released", "not yet released", "has not been released", "was not yet been released",
    # "isn't released": `not` (or `n't`), then `yet` and `been` in any order, then `released`.
    ("en", r"(?:\bnot|n['’]t)\s+(?:(?:yet|been)\s+){0,2}released\b"),  # noqa: RUF001
    ("pl", r"przed\s+pierwszym\s+wydaniem"),
    # "nie wyszła", "jeszcze nie wyszło", "nie wyszedł" (the version): not "nie wyszły osobno"
    # (the plural, "did not come out apart", of the board's note on 0.1 and 0.2).
    ("pl", r"\bnie(?:\s+jeszcze)?\s+wysz(?:ła|ło|edł)\b"),
    # "niewydane", "nie wydano", "nie jest wydany"; not "włącznie wydane" nor the noun "nie
    # wydanie" ("not the release").
    (
        "pl",
        r"\bnie(?:\s+(?:jest|są|został\w*))?(?:\s+jeszcze)?\s*"
        r"(?:wydano\b|wydan(?:y|a|e|i|o|ych|ymi)\b)",
    ),
)


@dataclass(frozen=True)
class Finding:
    """One thing a check found: the file, the line (1-based) and what is wrong."""

    file: str
    line: int
    message: str
    key: str = ""  # what the finding is about, where a list of known gaps names it

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


def _show(findings: list[Finding]) -> str:
    return "\n".join(str(f) for f in findings)


# ---------------------------------------------------------------------------------------------
# The tree: which files a root holds, and how Markdown is read
# ---------------------------------------------------------------------------------------------


class Tree:
    """The files of a root, as paths relative to it, written with ``/``.

    A real repository (it has ``.git``) holds what git tracks, so a file that exists only on this
    machine cannot make a link pass; a made-up tree holds every file in it.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        if (root / ".git").exists():
            out = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            names = [n for n in out.split("\0") if n and (root / n).is_file()]
        else:
            names = [
                p.relative_to(root).as_posix()
                for p in root.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(root).parts
            ]
        self.files: list[str] = sorted(names)
        self.file_set = set(self.files)
        self.dirs: set[str] = {"."}
        for name in self.files:
            parent = posixpath.dirname(name)
            while parent:
                self.dirs.add(parent)
                parent = posixpath.dirname(parent)
        self._text: dict[str, str] = {}
        self._anchors: dict[str, set[str]] = {}

    def text(self, rel: str) -> str:
        if rel not in self._text:
            self._text[rel] = (self.root / rel).read_text(encoding="utf-8")
        return self._text[rel]

    def exists(self, rel: str) -> bool:
        return rel in self.file_set or rel in self.dirs

    def markdown(self) -> list[str]:
        return [f for f in self.files if f.endswith(".md")]

    def under(self, prefix: str) -> list[str]:
        return [f for f in self.files if f.startswith(prefix.rstrip("/") + "/")]

    def children(self, folder: str) -> list[str]:
        return [f for f in self.under(folder) if "/" not in f[len(folder) + 1 :]]

    def anchors(self, rel: str) -> set[str]:
        """The anchors GitHub gives a Markdown file: heading slugs and explicit ids."""
        if rel not in self._anchors:
            self._anchors[rel] = heading_anchors(self.text(rel))
        return self._anchors[rel]


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\1(?!`)", re.DOTALL)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def mask_fences(text: str) -> str:
    """The text with the lines of fenced code blocks emptied; the line count is kept."""
    out: list[str] = []
    fence = ""
    for line in text.split("\n"):
        m = _FENCE.match(line)
        if not fence:
            if m:
                fence = m.group(1)
                out.append("")
            else:
                out.append(line)
        else:
            out.append("")
            if (
                m is not None
                and m.group(1)[0] == fence[0]
                and len(m.group(1)) >= len(fence)
                and line.strip() == m.group(1)
            ):
                fence = ""
    return "\n".join(out)


def mask_code(text: str) -> str:
    """The text with fenced code, inline code and HTML comments blanked, newlines kept."""
    text = mask_fences(text)
    text = _HTML_COMMENT.sub(_blank, text)
    return _INLINE_CODE.sub(_blank, text)


_INLINE_LINK = re.compile(
    r"""!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*"""
    r"""(<[^>\n]*>|[^()\s]*(?:\([^()\s]*\)[^()\s]*)*)"""
    r"""(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)"""
)
_REFERENCE_DEFINITION = re.compile(r"^ {0,3}\[[^\]\n]+\]:[ \t]*(<[^>\n]*>|\S+)", re.MULTILINE)
# The only schemes of links that leave the repository and are not followed. Any other
# "name:" ("technical.md:12") is a relative path, so a mistake in it is found.
_SCHEME = re.compile(r"^(?:(?:https?|mailto):|//)", re.IGNORECASE)
# The ``src`` of ``<img>`` and the ``href`` of ``<a>``, quoted.
_HTML_LINK = re.compile(
    r"""<(?:img|a)\b[^>]*?(?<![\w-])(?:src|href)\s*=\s*(?:"([^"]*)"|'([^']*)')""",
    re.IGNORECASE | re.DOTALL,
)

REPO_SLUG = "Shadow-230/vtherm-smart-boiler"
_GITHUB_FILE = re.compile(
    rf"^https?://(?:www\.)?github\.com/{REPO_SLUG}/(blob|tree)/([^/?#]+)(?:/([^?#]*))?"
    r"(?:\?[^#]*)?(?:#(.*))?$",
    re.IGNORECASE,
)
_GITHUB_RAW = re.compile(
    rf"^https?://raw\.githubusercontent\.com/{REPO_SLUG}/([^/?#]+)/([^?#]+)(?:\?[^#]*)?(?:#(.*))?$",
    re.IGNORECASE,
)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _inline_links(masked: str, offset: int = 0) -> list[tuple[int, str]]:
    """The targets of the inline links of ``masked`` with their offsets, and those of the
    pictures inside a link's text: ``[![a](x.png)](y.md)`` holds two."""
    found: list[tuple[int, str]] = []
    for m in _INLINE_LINK.finditer(masked):
        raw = m.group(1)
        start = m.start(1)
        if raw.startswith("<") and raw.endswith(">"):
            raw, start = raw[1:-1], start + 1
        found.append((offset + start, raw))
        opening = masked.index("[", m.start())
        found.extend(_inline_links(masked[opening + 1 : m.start(1)], offset + opening + 1))
    return found


def link_targets(text: str) -> list[tuple[int, str]]:
    """Every link target of a Markdown text with its line: inline links, the pictures inside a
    link's text, images, reference definitions, and the ``src`` of ``<img>`` and ``href`` of
    ``<a>``. Code is not searched."""
    masked = mask_code(text)
    found: list[tuple[int, str]] = [
        (_line_of(masked, index), raw) for index, raw in _inline_links(masked)
    ]
    for m in _REFERENCE_DEFINITION.finditer(masked):
        raw = m.group(1)
        if raw.startswith("<") and raw.endswith(">"):
            raw = raw[1:-1]
        found.append((_line_of(masked, m.start(1)), raw))
    for m in _HTML_LINK.finditer(masked):
        group = 1 if m.group(1) is not None else 2
        found.append((_line_of(masked, m.start(group)), m.group(group)))
    found.sort()
    return found


def repo_link(raw: str) -> tuple[str, str, str] | None:
    """A full GitHub address of one of this repository's files as (kind, path, anchor), kind
    "blob", "tree" or "raw"; None for every other address. A ``tree`` with no path after its
    branch is the branch's page, not a file: None too."""
    m = _GITHUB_FILE.match(raw)
    if m:
        kind, path, anchor = m.group(1).lower(), unquote(m.group(3) or "").strip("/"), m.group(4)
        if kind == "tree" and not path:
            return None
        return kind, path, unquote(anchor or "")
    m = _GITHUB_RAW.match(raw)
    if m:
        return "raw", unquote(m.group(2)), ""
    return None


_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_EXPLICIT_ID = re.compile(
    r"""<(?:\w+)\s[^>]*?\bid\s*=\s*["']([^"']+)["']|<a\s[^>]*?\bname\s*=\s*["']([^"']+)["']"""
)


@dataclass(frozen=True)
class Heading:
    line: int
    level: int
    text: str

    @property
    def number(self) -> str:
        """The heading's leading number: "4.1" of "4.1 Monitoring", "7" of "7. Alarms"."""
        m = re.match(r"(\d+(?:\.\d+)*)\.?(?:\s|$)", self.text)
        return m.group(1) if m else ""


def headings(text: str) -> list[Heading]:
    """ATX headings outside code fences."""
    found: list[Heading] = []
    for number, line in enumerate(mask_fences(text).split("\n"), start=1):
        m = _ATX.match(line)
        if m:
            found.append(Heading(number, len(m.group(1)), m.group(2).strip()))
    return found


def slug(heading_text: str) -> str:
    """GitHub's anchor of a heading: lower case, punctuation (emoji, dashes, dots) dropped, spaces
    turned into hyphens; letters of any language stay."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading_text)
    t = re.sub(r"<[^>]+>", "", t)
    # Code is literal: "`_attr`" keeps its underscore. Outside code, an underscore at the edge of
    # a word is emphasis and goes; one inside a word ("snake_case") stays.
    parts = re.split(r"(`+)(.+?)\1", t)  # text, ticks, code, text, ticks, code, text …
    plain = [
        parts[i] if i % 3 == 2 else re.sub(r"(?<!\w)_|_(?!\w)", "", parts[i])
        for i in range(len(parts))
        if i % 3 != 1
    ]
    t = "".join(plain)
    t = t.lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.replace(" ", "-")


def heading_anchors(text: str) -> set[str]:
    """The anchors GitHub gives the headings of a text: the slug, and for a slug already used
    "-1", "-2" …, each tried in turn until one is free — so a heading "foo-1" between two "foo"
    leaves "foo-2" to the second."""
    anchors: set[str] = set()
    used: dict[str, int] = {}
    for h in headings(text):
        base = slug(h.text)
        candidate = base
        while candidate in used:
            used[base] = used.get(base, 0) + 1
            candidate = f"{base}-{used[base]}"
        used[candidate] = 0
        anchors.add(candidate)
    for m in _EXPLICIT_ID.finditer(mask_fences(text)):
        anchors.add(m.group(1) or m.group(2))
    return anchors


def split_cells(line: str) -> list[str]:
    """The cells of a table row; a ``|`` inside code or escaped stays in its cell."""
    body = line.strip()
    body = (
        body.removeprefix("|").removesuffix("|") if body.endswith("|") else body.removeprefix("|")
    )
    cells: list[str] = []
    cur: list[str] = []
    in_code = False
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            cur.append(body[i : i + 2])
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


_SEPARATOR_ROW = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


@dataclass(frozen=True)
class Row:
    line: int
    cells: list[str]


@dataclass(frozen=True)
class Table:
    """A table of a Markdown text: its header's line, the header cells and the body rows."""

    line: int
    header: list[str]
    rows: list[Row]


def tables(text: str) -> list[Table]:
    out: list[Table] = []
    block: list[tuple[int, str]] = []

    def flush() -> None:
        if len(block) >= 2 and _SEPARATOR_ROW.match(block[1][1]):
            out.append(
                Table(
                    block[0][0],
                    split_cells(block[0][1]),
                    [Row(n, split_cells(t)) for n, t in block[2:]],
                )
            )
        block.clear()

    for number, line in enumerate(mask_fences(text).split("\n"), start=1):
        if line.lstrip().startswith("|"):
            block.append((number, line))
        else:
            flush()
    flush()
    return out


def first_link(cell: str) -> str | None:
    m = _INLINE_LINK.search(mask_code(cell))
    if not m:
        return None
    raw = m.group(1)
    return raw[1:-1] if raw.startswith("<") and raw.endswith(">") else raw


def resolve(source: str, target: str) -> str | None:
    """A link's path as a path from the root, or None where it leaves the root. ``target`` has no
    scheme and no anchor."""
    if target.startswith("/"):
        joined = target.lstrip("/")
    else:
        joined = posixpath.join(posixpath.dirname(source), target)
    norm = posixpath.normpath(joined)
    if norm == ".." or norm.startswith("../"):
        return None
    return norm


# ---------------------------------------------------------------------------------------------
# Check 1: links and anchors
# ---------------------------------------------------------------------------------------------


def check_links(root: Path) -> list[Finding]:
    tree = Tree(root)
    findings: list[Finding] = []
    for source in tree.markdown():
        for line, raw in link_targets(tree.text(source)):
            kind = ""
            full = repo_link(raw)
            if full is not None:  # the repository's own file as a full GitHub address
                kind, target_path, anchor = full
                target: str | None = target_path
                if not target_path:
                    findings.append(Finding(source, line, f"the link '{raw}' names no path"))
                    continue
            elif not raw or _SCHEME.match(raw):
                continue
            else:
                path_part, _, anchor = raw.partition("#")
                path_part, anchor = unquote(path_part), unquote(anchor)
                target = source if not path_part else resolve(source, path_part)
            if target is None:
                findings.append(Finding(source, line, f"the link '{raw}' leaves the repository"))
                continue
            if (source, target) in LINK_ALLOW_LIST:
                continue
            if not tree.exists(target):
                findings.append(Finding(source, line, f"the link '{raw}' points to no file"))
                continue
            if kind in {"blob", "raw"} and target not in tree.file_set:
                findings.append(Finding(source, line, f"the link '{raw}' points to a folder"))
                continue
            is_markdown = target in tree.file_set and target.endswith(".md")
            if kind == "raw":
                continue  # a raw file has no headings: an anchor on it means nothing
            if anchor and is_markdown and anchor not in tree.anchors(target):
                findings.append(
                    Finding(
                        source,
                        line,
                        f"the anchor '#{anchor}' of the link '{raw}' matches no heading "
                        f"or id of {target}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------------------------
# The maps (docs/<language>/README.md): their status column
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MapRow:
    line: int
    target: str  # the document's path from the root, no trailing slash
    status: str  # "current" or "history"


@dataclass(frozen=True)
class DocMap:
    path: str
    line: int  # the line of the documents table's header
    rows: list[MapRow]


def read_map(tree: Tree, lang: str) -> tuple[DocMap | None, list[Finding]]:
    """The map's table of documents: the one whose second column is headed "Status"."""
    path = f"docs/{lang}/README.md"
    if path not in tree.file_set:
        return None, [Finding(path, 1, "the map of the documents is missing")]
    findings: list[Finding] = []
    for table in tables(tree.text(path)):
        if len(table.header) < 2 or table.header[1].strip().lower() != "status":
            continue
        rows: list[MapRow] = []
        for row in table.rows:
            status = _STATUSES.get(row.cells[1].strip().lower()) if len(row.cells) > 1 else None
            if status is None:
                findings.append(
                    Finding(
                        path, row.line, f"unknown status '{row.cells[1:2]}': current or history"
                    )
                )
                continue
            raw = first_link(row.cells[0])
            target = resolve(path, unquote(raw.partition("#")[0])) if raw else None
            if target is None:
                findings.append(
                    Finding(path, row.line, "the row links no document of the repository")
                )
                continue
            if target in {".", "docs", f"docs/{lang}"}:  # an empty path, "./": the folder itself
                findings.append(
                    Finding(
                        path,
                        row.line,
                        f"the row links '{raw}', no document but the whole of docs/{lang}: "
                        "it would count as listing every document",
                    )
                )
                continue
            rows.append(MapRow(row.line, target, status))
        return DocMap(path, table.line, rows), findings
    return None, [*findings, Finding(path, 1, "no table of documents with a Status column")]


# ---------------------------------------------------------------------------------------------
# Check 2: the Polish twins
# ---------------------------------------------------------------------------------------------


def _compare_headings(en_path: str, en_text: str, pl_path: str, pl_text: str) -> list[Finding]:
    en = headings(en_text)
    pl = headings(pl_text)
    key_en = [(h.level, h.number) for h in en]
    key_pl = [(h.level, h.number) for h in pl]
    findings: list[Finding] = []
    matcher = SequenceMatcher(a=key_en, b=key_pl, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        for h in en[i1:i2]:
            findings.append(
                Finding(
                    en_path,
                    h.line,
                    f"the heading '{'#' * h.level} {h.text}' has no counterpart (same level and "
                    f"number) in {pl_path}",
                )
            )
        for h in pl[j1:j2]:
            findings.append(
                Finding(
                    pl_path,
                    h.line,
                    f"the heading '{'#' * h.level} {h.text}' has no counterpart (same level and "
                    f"number) in {en_path}",
                )
            )
    if len(en) != len(pl) and not findings:  # pragma: no cover - the opcodes cover a count gap
        findings.append(Finding(en_path, 1, f"{len(en)} headings against {len(pl)} in {pl_path}"))
    return findings


def check_twins(root: Path) -> list[Finding]:
    tree = Tree(root)
    en_map, findings = read_map(tree, "en")
    pl_map, pl_findings = read_map(tree, "pl")
    findings = [*findings, *pl_findings]
    if en_map is None:
        return findings
    pl_status = {r.target: r for r in pl_map.rows} if pl_map else {}
    pairs: list[tuple[str, str, str, int]] = [
        ("docs/en/README.md", "docs/pl/README.md", "docs/en/README.md", 1),
        ("README.md", "README.pl.md", "README.md", 1),
    ]
    for row in en_map.rows:
        if row.status != "current":
            continue
        if not row.target.startswith("docs/en/"):
            findings.append(
                Finding(en_map.path, row.line, f"the current {row.target} is not under docs/en/")
            )
            continue
        rel = row.target[len("docs/en/") :]
        if rel in ENGLISH_ONLY_CURRENT:
            continue
        pairs.append((row.target, f"docs/pl/{rel}", en_map.path, row.line))
    for en_path, pl_path, map_path, map_line in pairs:
        if not tree.exists(en_path):
            continue  # check 1 and 3 name a link to nothing
        if not tree.exists(pl_path):
            findings.append(
                Finding(
                    map_path,
                    map_line,
                    f"the current document {en_path} has no Polish twin at {pl_path}",
                )
            )
            continue
        twin_row = pl_status.get(pl_path)
        if twin_row is not None and twin_row.status != "current":
            findings.append(
                Finding(
                    pl_map.path if pl_map else map_path,
                    twin_row.line,
                    f"the Polish map calls {pl_path} history while the English map calls "
                    f"{en_path} current",
                )
            )
        if en_path.endswith(".md") and pl_path.endswith(".md"):
            findings.extend(
                _compare_headings(en_path, tree.text(en_path), pl_path, tree.text(pl_path))
            )
    return findings


# ---------------------------------------------------------------------------------------------
# Check 3: the map, the board and the reviews' index list everything
# ---------------------------------------------------------------------------------------------


def check_map_lists_every_document(root: Path) -> list[Finding]:
    tree = Tree(root)
    findings: list[Finding] = []
    for lang in LANGUAGES:
        doc_map, problems = read_map(tree, lang)
        findings.extend(problems)
        if doc_map is None:
            continue
        listed = {r.target for r in doc_map.rows}
        for doc in tree.under(f"docs/{lang}"):
            if doc == doc_map.path:
                continue
            covered = any(doc == t or (t in tree.dirs and doc.startswith(t + "/")) for t in listed)
            if not covered:
                findings.append(
                    Finding(doc_map.path, doc_map.line, f"{doc} is not listed in the map")
                )
    return findings


def _row_links(source: str, line_text: str) -> set[str]:
    """The files a table row links, anchors dropped."""
    found: set[str] = set()
    masked = mask_code(line_text)
    for m in _INLINE_LINK.finditer(masked):
        raw = m.group(1)
        if _SCHEME.match(raw):
            continue
        target = resolve(source, unquote(raw.partition("#")[0]))
        if target is not None:
            found.add(target)
    return found


def check_board_rows(root: Path) -> list[Finding]:
    """Each board, the English and the Polish (CLAUDE.md asks for a plan's row in both), links
    every file of the plans' folder in exactly one table row. A plan with no row is reported at
    the line of the board's first table, where its row belongs."""
    tree = Tree(root)
    findings: list[Finding] = []
    for board in BOARDS:
        if board not in tree.file_set:
            findings.append(Finding(board, 1, "the board is missing"))
            continue
        text = tree.text(board)
        lines_of_text = text.split("\n")
        board_tables = tables(text)
        rows_of: dict[str, list[int]] = {}
        for table in board_tables:
            for row in table.rows:
                for target in _row_links(board, lines_of_text[row.line - 1]):
                    rows_of.setdefault(target, []).append(row.line)
        first_table = board_tables[0].line if board_tables else 1
        for plan in tree.children(PLANS_DIR):
            lines = rows_of.get(plan, [])
            if not lines:
                findings.append(Finding(board, first_table, f"{plan} has no row on the board"))
            elif len(lines) > 1:
                findings.append(
                    Finding(
                        board,
                        lines[1],
                        f"{plan} has {len(lines)} rows on the board (lines "
                        f"{', '.join(map(str, lines))}): one",
                    )
                )
    return findings


def check_reviews_index(root: Path) -> list[Finding]:
    """The reviews' index lists every review; one that is missing is reported at the line of the
    index's first table."""
    tree = Tree(root)
    index = f"{REVIEWS_DIR}/README.md"
    if index not in tree.file_set:
        return [Finding(index, 1, "the reviews' index is missing")]
    listed: set[str] = set()
    lines = tree.text(index).split("\n")
    index_tables = tables(tree.text(index))
    for table in index_tables:
        for row in table.rows:
            listed |= _row_links(index, lines[row.line - 1])
    first_table = index_tables[0].line if index_tables else 1
    return [
        Finding(index, first_table, f"{review} is not listed in the reviews' index")
        for review in tree.children(REVIEWS_DIR)
        if review != index and review not in listed
    ]


# ---------------------------------------------------------------------------------------------
# Check 4: the guide names every entity and repair issue
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Name:
    key: str  # the translation's path
    kind: str  # "entity" or "repair issue"
    text: str
    line: int  # its line in the translation file


def translation_names(raw: str) -> list[Name]:
    """The names of the entities and the titles of the repair issues, with their lines."""
    data = json.loads(raw)
    lines = raw.split("\n")

    def line_of(field: str, value: str) -> int:
        needle = f'"{field}": {json.dumps(value, ensure_ascii=False)}'
        for number, line in enumerate(lines, start=1):
            if line.strip().startswith(needle):
                return number
        return 1

    names: list[Name] = []
    for platform, items in data.get("entity", {}).items():
        for key, body in items.items():
            if isinstance(body, dict) and isinstance(body.get("name"), str):
                names.append(
                    Name(
                        f"entity.{platform}.{key}",
                        "entity",
                        body["name"],
                        line_of("name", body["name"]),
                    )
                )
    for key, body in data.get("issues", {}).items():
        if isinstance(body, dict) and isinstance(body.get("title"), str):
            names.append(
                Name(
                    f"issues.{key}",
                    "repair issue",
                    body["title"],
                    line_of("title", body["title"]),
                )
            )
    return names


_PLACEHOLDER = re.compile(r"(\{[A-Za-z_0-9]+\})")
# What may follow a name in a cell or a bold span, as the guides write it: a mark in italics
# that says the entity is hidden or disabled by default (``*hidden*``, ``*disabled*``; the Polish
# ``*ukryta*``, ``*ukryty*``, ``*ukryte*``, ``*wyłączona*`` …) and a note in parentheses with no
# parenthesis inside ("(24 h)", "(3 variants)"). Any other italic text is not part of a name.
_MARKS = {"en": r"hidden|disabled", "pl": r"ukryt[aey]|wyłączon[aey]"}
_VARIANTS_WORD = r"(?:variants?|wariant\w*)"


def _name_tail(lang: str) -> str:
    return rf"(?:\s+\*(?:{_MARKS[lang]})\*|\s+\([^()]*\))*"


_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "‘": "'", "’": "'"})  # noqa: RUF001
_VARIANTS_NOTE = rf"\s+\([^()]*{_VARIANTS_WORD}[^()]*\)"


def straight(text: str) -> str:
    """Typographic quotes as plain ones: the translations use one kind, the guide may use the
    other."""
    return text.translate(_QUOTES)


def _regex_of(name: str) -> str:
    return "".join(
        ".+?" if _PLACEHOLDER.fullmatch(part) else re.escape(part)
        for part in _PLACEHOLDER.split(name)
        if part
    )


def name_pattern(name: str, *, title: bool = False, lang: str = "en") -> re.Pattern[str]:
    """A name as the guide may write it: whole, or one of a list separated by commas, a title's
    placeholders matching any words. A repair title of the form "Base: what happened" that has
    variants may also stand as its base with a note that says so: "Base (3 variants)". After
    either, only what the guides use may follow: the marks of ``_MARKS`` and parenthesised notes."""
    name = straight(name)
    tail = _name_tail(lang)
    alternatives = [f"{_regex_of(name)}{tail}"]
    if title and ": " in name:
        alternatives.append(f"{_regex_of(name.split(': ', 1)[0])}{_VARIANTS_NOTE}{tail}")
    return re.compile(rf"(?:^|, )(?:{'|'.join(alternatives)})(?:$|, )")


_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)


# The ids both guides carry right before the headings of the alarms and repair issues section and
# of the entities section: the Polish names are searched in the tables of these two.
GUIDE_SECTION_IDS = ("alarms-and-repair-issues", "entities")


def _section_ranges(
    text: str, ids: Sequence[str] = GUIDE_SECTION_IDS
) -> tuple[list[tuple[int, int]], list[str]]:
    """The line ranges of the sections that start at the ids (``GUIDE_SECTION_IDS`` unless others
    are given, as DR.16's passed sections are): from the id's line to the line before the next
    level-2 heading after the section's own. The second list holds the ids with no
    ``<a id="…"></a>`` line, or with no level-2 heading after it."""
    masked = mask_fences(text)
    level_two = [h.line for h in headings(text) if h.level == 2]
    ranges: list[tuple[int, int]] = []
    missing: list[str] = []
    for anchor_id in ids:
        found = re.search(
            rf"""^[ \t]*<a\s+id\s*=\s*["']{re.escape(anchor_id)}["']\s*>\s*</a>[ \t]*$""",
            masked,
            re.MULTILINE,
        )
        later = [n for n in level_two if found and n > _line_of(masked, found.start())]
        if not found or not later:
            missing.append(anchor_id)
            continue
        end = later[1] - 1 if len(later) > 1 else len(masked.split("\n"))
        ranges.append((_line_of(masked, found.start()), end))
    return ranges, missing


def _marked_names(text: str, lang: str) -> tuple[list[tuple[int, str]], list[str]]:
    """The spans the guide uses to name things, each with its line, and the ids of sections the
    guide lacks. English: every bold span and every table's first cell. Polish bends names in
    running text, so only the first cells of the tables of the alarms and the entities sections
    are read, where the names stand unbent; the sections are found by their ids
    (``GUIDE_SECTION_IDS``), not by their numbers."""
    spans: list[tuple[int, str]] = []
    if lang == "en":
        masked = mask_code(text)
        spans.extend(
            (_line_of(masked, m.start(1)), " ".join(m.group(1).split()))
            for m in _BOLD.finditer(masked)
        )
        for table in tables(text):
            spans.extend((r.line, r.cells[0]) for r in table.rows if r.cells)
        return spans, []
    ranges, missing = _section_ranges(text)
    for table in tables(text):
        if any(start <= table.line <= end for start, end in ranges):
            spans.extend((r.line, r.cells[0]) for r in table.rows if r.cells)
    return spans, missing


def _guide_files(tree: Tree, lang: str) -> tuple[str, str] | None:
    guide = f"docs/{lang}/user-guide/user-guide.md"
    translation = f"{TRANSLATIONS}/{lang}.json"
    if guide in tree.file_set and translation in tree.file_set:
        return guide, translation
    return None


def check_guide_names(root: Path, left_out: Mapping[str, str] = GUIDE_LEFT_OUT) -> list[Finding]:
    tree = Tree(root)
    findings: list[Finding] = []
    for lang in LANGUAGES:
        files = _guide_files(tree, lang)
        if files is None:
            guide = f"docs/{lang}/user-guide/user-guide.md"
            findings.append(
                Finding(guide, 1, f"the guide or {TRANSLATIONS}/{lang}.json is missing")
            )
            continue
        guide, translation = files
        marked, missing = _marked_names(tree.text(guide), lang)
        if missing:
            findings.extend(
                Finding(
                    guide,
                    1,
                    f'no <a id="{anchor_id}"></a> line before a "## " heading: the names of '
                    "its section cannot be found",
                )
                for anchor_id in missing
            )
            continue
        spans = [straight(span) for _, span in marked]
        for name in translation_names(tree.text(translation)):
            if name.key in left_out:
                continue
            pattern = name_pattern(name.text, title=name.kind == "repair issue", lang=lang)
            if not any(pattern.search(span) for span in spans):
                where = (
                    "in bold or as a table's first cell"
                    if lang == "en"
                    else "as the first cell of a table of the alarms or the entities section"
                )
                findings.append(
                    Finding(
                        translation,
                        name.line,
                        f"the {name.kind} '{name.text}' ({name.key}) is not named {where} in "
                        f"{guide}",
                        name.key,
                    )
                )
    return findings


_NUMBER_WORDS = {
    "en": {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6},
    "pl": {"dwa": 2, "trzy": 3, "cztery": 4, "pięć": 5, "sześć": 6},
}
_VARIANTS_COUNT = re.compile(rf"(\d+|[^\W\d_]+)\s+{_VARIANTS_WORD}", re.IGNORECASE)


def _variants_number(note: str, lang: str) -> int | None:
    """The number a "(N variants)" note gives, in digits or in the words the guides use."""
    for m in _VARIANTS_COUNT.finditer(note):
        word = m.group(1).lower()
        if word.isdigit():
            return int(word)
        if word in _NUMBER_WORDS[lang]:
            return _NUMBER_WORDS[lang][word]
    return None


def check_guide_variants(root: Path) -> list[Finding]:
    """A repair issue the guide names by its base with a note, "Base (3 variants)", must say how
    many repair issues the language's translations hold with that base (the title's text before
    its first ": "; a title with no ": " is its own base). A note that gives no number, or a wrong
    one, is a finding at the guide's line."""
    tree = Tree(root)
    findings: list[Finding] = []
    for lang in LANGUAGES:
        files = _guide_files(tree, lang)
        if files is None:
            continue  # check_guide_names reports it
        guide, translation = files
        marked, missing = _marked_names(tree.text(guide), lang)
        if missing:
            continue  # check_guide_names reports it
        counts: dict[str, int] = {}
        for name in translation_names(tree.text(translation)):
            if name.kind == "repair issue":
                base = straight(name.text).partition(": ")[0]
                counts[base] = counts.get(base, 0) + 1
        for base, count in counts.items():
            pattern = re.compile(
                rf"(?:^|, )(?:{_regex_of(base)})(?:\s+\*(?:{_MARKS[lang]})\*)*"
                rf"\s+\(([^()]*{_VARIANTS_WORD}[^()]*)\)"
            )
            for line, span in marked:
                m = pattern.search(straight(span))
                if m is None:
                    continue
                number = _variants_number(m.group(1), lang)
                if number == count:
                    continue
                said = "gives no number" if number is None else f"says {number}"
                findings.append(
                    Finding(
                        guide,
                        line,
                        f"the note '({m.group(1)})' of '{base}' {said}, but {translation} holds "
                        f"{count} repair issue(s) with that base",
                        f"variants:{base}",
                    )
                )
    return findings


def check_left_out(root: Path, left_out: Mapping[str, str] = GUIDE_LEFT_OUT) -> list[Finding]:
    """Every key of the left-out list stands in both translation files, and the guide really
    leaves it out: the names check run without the list reports it. An entry whose name the guide
    has since described, or whose key the translations dropped, must go from the list."""
    tree = Tree(root)
    findings: list[Finding] = []
    reported = check_guide_names(root, {})
    unexempted = {(f.file, f.key) for f in reported}
    broken = {f.file for f in reported if not f.key}  # a guide or section that is missing
    for key in left_out:
        for lang in LANGUAGES:
            translation = f"{TRANSLATIONS}/{lang}.json"
            if (
                translation not in tree.file_set
                or f"docs/{lang}/user-guide/user-guide.md" in broken
            ):
                continue  # check_guide_names reports it
            names = {n.key: n for n in translation_names(tree.text(translation))}
            if key not in names:
                findings.append(
                    Finding(
                        translation,
                        1,
                        f"'{key}' is on the guide's left-out list but is in no {lang} "
                        "translation: drop it from the list",
                        key,
                    )
                )
            elif (translation, key) not in unexempted:
                findings.append(
                    Finding(
                        translation,
                        names[key].line,
                        f"'{key}' is on the guide's left-out list but the guide names "
                        f"'{names[key].text}': drop it from the list",
                        key,
                    )
                )
    return findings


# ---------------------------------------------------------------------------------------------
# Check 5: what a current document must not say
# ---------------------------------------------------------------------------------------------


def current_documents(tree: Tree) -> list[str]:
    """The files the rows of the two maps call current (the English map's and the Polish map's own
    rows, each read by itself: a twin is searched only where its map calls it current), the two
    maps, and the top-level documents of ``TOP_LEVEL_CURRENT``; only files the tree holds, so a
    current row that links a folder adds nothing."""
    docs: set[str] = set()
    for lang in LANGUAGES:
        doc_map, _ = read_map(tree, lang)
        if doc_map is None:
            continue
        docs.add(doc_map.path)
        docs.update(r.target for r in doc_map.rows if r.status == "current")
    docs.update(f for f in TOP_LEVEL_CURRENT if f in tree.file_set)
    return sorted(d for d in docs if d in tree.file_set)


def cell_at(line: str, column: int) -> tuple[int, str] | None:
    """The index and the text of the cell of a table row that holds the character at ``column``;
    None where the line is no table row. Cells are cut as ``split_cells`` cuts them."""
    stripped = line.lstrip()
    if not stripped.startswith("|"):
        return None
    begin = len(line) - len(stripped) + 1
    cells: list[tuple[int, int]] = []
    in_code = False
    i = begin
    while i < len(line):
        ch = line[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append((begin, i))
            begin = i + 1
        i += 1
    cells.append((begin, len(line)))
    for index, (start, end) in enumerate(cells):
        if start <= column <= end:
            return index, line[start:end].strip()
    return None


def _is_board_label(doc: str, text: str, number: int, column: int, said: str) -> bool:
    """True where the match is the whole first cell of a body row of one of the two boards: the
    "Not released" / "Niewydane" label of a row that was never in a release."""
    if doc not in BOARDS:
        return False
    if not any(row.line == number for table in tables(text) for row in table.rows):
        return False
    cell = cell_at(text.split("\n")[number - 1], column)
    if cell is None or cell[0] != 0:
        return False
    label = " ".join(cell[1].split()).lower()
    return label in BOARD_LABELS and label == said.lower()


def check_forbidden_phrases(root: Path) -> list[Finding]:
    """No current document says "before the first release" or "not (yet) released", nor the
    Polish. One exception: the first cell of a body row of a board (``BOARDS``) that holds only
    the label "Not released" / "Niewydane" is a label (the board's "Release" column), not a
    sentence; the cell that holds the match is tested, not the line."""
    tree = Tree(root)
    findings: list[Finding] = []
    for doc in current_documents(tree):
        text = tree.text(doc)
        for _lang, phrase in _FORBIDDEN:
            for m in re.finditer(phrase, text, re.IGNORECASE):
                number = _line_of(text, m.start())
                said = " ".join(m.group(0).split())
                column = m.start() - (text.rfind("\n", 0, m.start()) + 1)
                if _is_board_label(doc, text, number, column, said):
                    continue
                findings.append(
                    Finding(
                        doc,
                        number,
                        f"a current document says '{said}': it is released",
                        said.lower(),
                    )
                )
    return findings


# ---------------------------------------------------------------------------------------------
# DR.16: the user guide in plain words (plan-dr-docs-second-correction.md, Part F, DR-D9 (i))
# ---------------------------------------------------------------------------------------------

PLAIN_SENTENCE_WORDS = 40
PLAIN_BLOCK_WORDS = 150

# The sections a pass has put into plain language, by the ids both guides carry on a line of
# their own right before the level-2 heading: no sentence over 40 words, no block over 150 words
# may come back into them, in English or in Polish. A later pass adds its section's id.
PLAIN_SECTION_IDS = ("how-it-works", "alarms-and-repair-issues")

# The rest of the guide, per language: (sentences over 40 words, blocks over 150 words) at most,
# as the last pass reached them. The counts may not rise. Each later pass lowers these ceilings;
# a count below its ceiling passes, so lower the ceiling then, or the room it leaves is spent by
# the next long sentence.
PLAIN_CEILINGS: Mapping[str, tuple[int, int]] = {"en": (36, 3), "pl": (22, 2)}

# What does not end a sentence, per language (compared without case; the full stop is the one
# after the abbreviation).
_PLAIN_ABBREVIATIONS: Mapping[str, tuple[str, ...]] = {
    "en": ("e.g", "i.e", "approx", "vs", "min", "max"),
    "pl": ("np", "m.in", "tzw", "itd", "itp", "ok", "godz", "tj", "tzn", "maks", "min"),
}
_PLAIN_ABBREVIATION: Mapping[str, re.Pattern[str]] = {
    lang: re.compile(r"\b(" + "|".join(re.escape(a) for a in words) + r")\.", re.IGNORECASE)
    for lang, words in _PLAIN_ABBREVIATIONS.items()
}
# A sentence ends after . ! or ? and white space, before a capital (the Polish ones too), an
# opening quote, *, a backtick, [ or (. Not before a dash or a colon, nor a lower-case letter.
_PLAIN_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZŁŚŻŹĆÓ„\"*`\[(])")
_PLAIN_LIST_ITEM = re.compile(r"[ \t]*(?:[-*]|\d+\.)[ \t]+")
_PLAIN_LINK_ADDRESS = re.compile(r"\]\([^)]*\)")
_PLAIN_WORD = re.compile(
    r"[^\W\d_]+(?:[-'\N{RIGHT SINGLE QUOTATION MARK}][^\W\d_]+)*|\d+(?:[.,]\d+)?"
)


@dataclass(frozen=True)
class PlainBlock:
    """A paragraph, a list item or a table cell: the line it starts at, and its text."""

    line: int
    text: str


def plain_blocks(text: str) -> list[PlainBlock]:
    """The blocks of a Markdown text. A paragraph is the lines that follow one another, joined; a
    list item (its marker ``-``, ``*`` or ``1.``) is its line and its continuation lines, a nested
    item a block of its own; a table cell is one block, the separator line skipped. Left out:
    fenced code, headings, blank lines, and lines that start with ``<a `` or ``![``."""
    blocks: list[PlainBlock] = []
    pending: tuple[int, list[str]] | None = None

    def flush() -> None:
        nonlocal pending
        if pending is not None:
            blocks.append(PlainBlock(pending[0], " ".join(pending[1])))
        pending = None

    for number, raw in enumerate(mask_fences(text).split("\n"), start=1):
        line = raw.strip()
        if not line or _ATX.match(raw) or line.startswith(("<a ", "![")):
            flush()
        elif line.startswith("|"):
            flush()
            if not _SEPARATOR_ROW.match(line):
                blocks.extend(PlainBlock(number, c) for c in split_cells(line) if c)
        elif item := _PLAIN_LIST_ITEM.match(raw):
            flush()
            pending = (number, [raw[item.end() :].strip()])
        elif pending is None:
            pending = (number, [line])
        else:
            pending[1].append(line)
    flush()
    return blocks


def _plain_clean(text: str) -> str:
    """Inline code is one word (``code``), and a link's address (``](…)``) none."""
    return _PLAIN_LINK_ADDRESS.sub("]", _INLINE_CODE.sub("`code`", text))


def plain_words(text: str) -> int:
    """The words of a text: a run of letters, joined by a hyphen or an apostrophe, or a number
    (digits with one ``.`` or ``,`` inside)."""
    return len(_PLAIN_WORD.findall(_plain_clean(text)))


def plain_sentences(text: str, lang: str = "en") -> list[str]:
    """The sentences of a block, with inline code and links as ``plain_words`` reads them."""
    cleaned = _PLAIN_ABBREVIATION[lang].sub(r"\1", _plain_clean(text))
    return [s for s in _PLAIN_SENTENCE_END.split(cleaned) if s.strip()]


def _first_words(text: str) -> str:
    return " ".join(text.split()[:8]) + " …"


def check_guide_plain(
    root: Path,
    passed: Sequence[str] = PLAIN_SECTION_IDS,
    ceilings: Mapping[str, tuple[int, int]] = PLAIN_CEILINGS,
) -> list[Finding]:
    """The guides' sentences and blocks, per language. In a passed section (``passed``: the ids
    of its ``<a id="…"></a>`` line, from there to the line before the next level-2 heading after
    its own) every sentence over 40 words and every block over 150 words is a finding at the
    line its block starts at. In the rest of the guide the counts of both may not pass the
    language's ceilings; a count over its ceiling is one finding that lists every offender of
    the rest."""
    tree = Tree(root)
    findings: list[Finding] = []
    for lang in LANGUAGES:
        guide = f"docs/{lang}/user-guide/user-guide.md"
        if guide not in tree.file_set:
            findings.append(Finding(guide, 1, "the guide is missing"))
            continue
        text = tree.text(guide)
        absent = False
        sections: list[tuple[str, int, int]] = []
        for anchor_id in passed:
            ranges, missing = _section_ranges(text, (anchor_id,))
            if missing:
                findings.append(
                    Finding(
                        guide,
                        1,
                        f'no <a id="{anchor_id}"></a> line before a "## " heading: the section '
                        "a pass has finished cannot be found",
                    )
                )
                absent = True
            else:
                sections.append((anchor_id, *ranges[0]))
        if absent:
            continue
        rest_sentences: list[str] = []
        rest_blocks: list[str] = []
        for block in plain_blocks(text):
            home = next((s for s, first, last in sections if first <= block.line <= last), None)
            count = plain_words(block.text)
            sentences = [
                (plain_words(s), s)
                for s in plain_sentences(block.text, lang)
                if plain_words(s) > PLAIN_SENTENCE_WORDS
            ]
            if home is not None:
                findings.extend(
                    Finding(
                        guide,
                        block.line,
                        f"sentence of {n} words, over the {PLAIN_SENTENCE_WORDS} a section a "
                        f'pass has finished allows ({home}): "{_first_words(s)}"',
                    )
                    for n, s in sentences
                )
                if count > PLAIN_BLOCK_WORDS:
                    findings.append(
                        Finding(
                            guide,
                            block.line,
                            f"block of {count} words, over the {PLAIN_BLOCK_WORDS} a section a "
                            f'pass has finished allows ({home}): "{_first_words(block.text)}"',
                        )
                    )
                continue
            rest_sentences.extend(
                f'line {block.line}: sentence of {n} words: "{_first_words(s)}"'
                for n, s in sentences
            )
            if count > PLAIN_BLOCK_WORDS:
                rest_blocks.append(
                    f'line {block.line}: block of {count} words: "{_first_words(block.text)}"'
                )
        max_sentences, max_blocks = ceilings[lang]
        for kind, limit, ceiling, found in (
            ("sentences over", PLAIN_SENTENCE_WORDS, max_sentences, rest_sentences),
            ("blocks over", PLAIN_BLOCK_WORDS, max_blocks, rest_blocks),
        ):
            if len(found) > ceiling:
                findings.append(
                    Finding(
                        guide,
                        1,
                        f"the rest of the guide holds {len(found)} {kind} {limit} words, the "
                        f"ceiling is {ceiling}; the counts may not rise. All of them:\n  "
                        + "\n  ".join(found),
                    )
                )
    return findings


# ---------------------------------------------------------------------------------------------
# DC5.1: the checks on the real repository
# ---------------------------------------------------------------------------------------------

# A real finding the documents still hold is listed here with what is wrong, not hidden, and the
# check does not weaken: it still fails on every other finding, and it fails on a gap listed here
# that is gone (so the entry goes the day the document is put right). Key: (file, finding's key).
KNOWN_GAPS: Mapping[tuple[str, str], str] = {}


def _assert_none(findings: list[Finding]) -> None:
    """No finding that is not a known gap, and no known gap that is no longer found."""
    unknown = [f for f in findings if (f.file, f.key) not in KNOWN_GAPS]
    assert not unknown, "\n" + _show(unknown)


def _assert_known_gaps_are_real(findings: list[Finding], scope: set[str]) -> None:
    found = {(f.file, f.key) for f in findings}
    stale = sorted(g for g in KNOWN_GAPS if g[0] in scope and g not in found)
    assert not stale, f"documents are put right, drop these from KNOWN_GAPS: {stale}"


def test_every_internal_link_and_anchor_resolves() -> None:
    _assert_none(check_links(REPO))


def test_every_current_document_has_its_polish_twin_with_the_same_headings() -> None:
    _assert_none(check_twins(REPO))


def test_the_map_lists_every_document() -> None:
    _assert_none(check_map_lists_every_document(REPO))


def test_the_board_has_one_row_for_every_plan() -> None:
    _assert_none(check_board_rows(REPO))


def test_the_reviews_index_lists_every_review() -> None:
    _assert_none(check_reviews_index(REPO))


def test_the_guide_names_every_entity_and_repair_issue() -> None:
    findings = check_guide_names(REPO)
    _assert_none(findings)
    _assert_known_gaps_are_real(findings, {f"{TRANSLATIONS}/{lang}.json" for lang in LANGUAGES})


def test_a_variants_note_of_the_guide_gives_the_number_of_repair_issues_it_names() -> None:
    _assert_none(check_guide_variants(REPO))


def test_the_left_out_list_holds_no_key_that_is_gone_or_has_been_described() -> None:
    assert GUIDE_LEFT_OUT
    _assert_none(check_left_out(REPO))
    findings = check_guide_names(REPO, {})
    for key in GUIDE_LEFT_OUT:
        for lang in LANGUAGES:
            assert (f"{TRANSLATIONS}/{lang}.json", key) in {(f.file, f.key) for f in findings}


def test_no_current_document_says_it_is_not_released() -> None:
    findings = check_forbidden_phrases(REPO)
    _assert_none(findings)
    tree = Tree(REPO)
    _assert_known_gaps_are_real(findings, set(current_documents(tree)))


def test_the_checks_read_the_real_repository_and_do_not_pass_for_want_of_input() -> None:
    tree = Tree(REPO)
    assert len(tree.markdown()) > 80
    assert sum(len(link_targets(tree.text(f))) for f in tree.markdown()) > 500
    for readme in ("README.md", "README.pl.md"):
        # the repository's own files as full GitHub addresses, which check 1 follows
        assert sum(repo_link(raw) is not None for _, raw in link_targets(tree.text(readme))) > 10
    for board in BOARDS:
        assert board in tree.file_set
    for guide in (GUIDE_EN, GUIDE_PL):
        assert not _section_ranges(tree.text(guide))[1]
    for lang in LANGUAGES:
        doc_map, problems = read_map(tree, lang)
        assert not problems
        assert doc_map is not None
        assert len([r for r in doc_map.rows if r.status == "current"]) >= 8
        assert len(translation_names(tree.text(f"{TRANSLATIONS}/{lang}.json"))) > 100
    assert "docs/en/user-guide/user-guide.md" in current_documents(tree)
    assert "docs/pl/user-guide/user-guide.md" in current_documents(tree)
    assert len(tree.children(PLANS_DIR)) > 40
    assert len(tree.children(REVIEWS_DIR)) > 3


def test_the_private_assessment_is_the_one_link_to_a_file_the_repository_does_not_hold() -> None:
    assert set(LINK_ALLOW_LIST) == {("CLAUDE.md", "home-assessment.md")}
    assert not (Tree(REPO).exists("home-assessment.md"))


# ---------------------------------------------------------------------------------------------
# DC5.2: each check on a made-up tree that holds the fault it looks for
# ---------------------------------------------------------------------------------------------

EN_MAP = "docs/en/README.md"
PL_MAP = "docs/pl/README.md"
GUIDE_EN = "docs/en/user-guide/user-guide.md"
GUIDE_PL = "docs/pl/user-guide/user-guide.md"
EN_JSON = f"{TRANSLATIONS}/en.json"
PL_JSON = f"{TRANSLATIONS}/pl.json"
PLAN_A = f"{PLANS_DIR}/plan-a.md"
PLAN_B = f"{PLANS_DIR}/plan-b.md"
PLAN_C = f"{PLANS_DIR}/plan-c.md"
REVIEW_1 = f"{REVIEWS_DIR}/review-1.md"
REVIEW_2 = f"{REVIEWS_DIR}/review-2.md"
REVIEWS_INDEX = f"{REVIEWS_DIR}/README.md"

_FILES: dict[str, str] = {
    EN_MAP: """# Documentation

## The documents

| Document | Status | Polish |
|---|---|---|
| [User guide](user-guide/user-guide.md) | current | [yes](../pl/user-guide/user-guide.md) |
| [Development plan](development/plan.md) | current | [yes](../pl/development/plan.md) |
| [Release plans](development/plans/) | history | no |
| [Code reviews](development/reviews/) | history | no |
""",
    PL_MAP: """# Dokumentacja

## Dokumenty

| Dokument | Status | Wersja angielska |
|---|---|---|
| [Przewodnik](user-guide/user-guide.md) | aktualny | [tak](../en/user-guide/user-guide.md) |
| [Plan rozwoju](development/plan.md) | aktualny | [tak](../en/development/plan.md) |
| [Plany wydań](../en/development/plans/) | historia | tylko po angielsku |
""",
    GUIDE_EN: """# User guide

## 1. Start

See [the alarms](#7-alarms) and [the plan](../development/plan.md).

<a id="how-it-works"></a>

## 4. How it works

Each room asks for heat. The boiler answers.

<a id="alarms-and-repair-issues"></a>

## 7. Alarms

| Alarm | Meaning |
|---|---|
| Water pressure low | too low |

| Repair issue | Meaning and what to do |
|---|---|
| Circuit … has no rooms | no room is on it |

<a id="entities"></a>

## 9. Entities

| Entity | What it shows |
|---|---|
| Diagnosis | a verdict |
""",
    GUIDE_PL: """# Przewodnik

## 1. Start

Zobacz [alarmy](#7-alarmy) i [plan](../development/plan.md).

<a id="how-it-works"></a>

## 4. Jak to działa

Każdy pokój prosi o ciepło. Kocioł odpowiada.

<a id="alarms-and-repair-issues"></a>

## 7. Alarmy

| Alarm | Znaczenie |
|---|---|
| Niskie ciśnienie wody | za niskie |

| Zgłoszenie | Znaczenie i co robić |
|---|---|
| Obwód … nie ma pokoi | żaden pokój nie jest na nim |

<a id="entities"></a>

## 9. Encje

| Encja | Co pokazuje |
|---|---|
| Diagnoza | werdykt |
""",
    "docs/en/development/plan.md": """# Development plan

## In work

| Code | What | Plan |
|---|---|---|
| A | the first | [`plan-a.md`](plans/plan-a.md) |
| B | the second | [`plan-b.md`](plans/plan-b.md) |
""",
    BOARD_PL: """# Plan rozwoju

## W pracy

| Kod | Co | Plan |
|---|---|---|
| A | pierwszy | [`plan-a.md`](../../en/development/plans/plan-a.md) |
| B | drugi | [`plan-b.md`](../../en/development/plans/plan-b.md) |
""",
    PLAN_A: "# Plan A\n",
    f"{PLANS_DIR}/plan-b.md": "# Plan B\n",
    REVIEWS_INDEX: """# Code reviews

| Date | Review |
|---|---|
| 2026-01-01 | [`review-1.md`](review-1.md) |
""",
    REVIEW_1: "# Review 1\n",
    EN_JSON: json.dumps(
        {
            "entity": {
                "sensor": {"diagnosis": {"name": "Diagnosis"}},
                "binary_sensor": {"pressure_low": {"name": "Water pressure low"}},
            },
            "issues": {"circuit_empty": {"title": "Circuit {circuit} has no rooms"}},
        },
        indent=2,
        ensure_ascii=False,
    ),
    PL_JSON: json.dumps(
        {
            "entity": {
                "sensor": {"diagnosis": {"name": "Diagnoza"}},
                "binary_sensor": {"pressure_low": {"name": "Niskie ciśnienie wody"}},
            },
            "issues": {"circuit_empty": {"title": "Obwód {circuit} nie ma pokoi"}},
        },
        indent=2,
        ensure_ascii=False,
    ),
}

_ALL_CHECKS = [
    check_links,
    check_twins,
    check_map_lists_every_document,
    check_board_rows,
    check_reviews_index,
    check_guide_names,
    check_guide_variants,
    check_forbidden_phrases,
    check_guide_plain,
]


def put(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def edit(root: Path, rel: str, old: str, new: str) -> None:
    text = (root / rel).read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in {rel}"
    (root / rel).write_text(text.replace(old, new, 1), encoding="utf-8")


def line_of(root: Path, rel: str, needle: str) -> int:
    for number, line in enumerate((root / rel).read_text(encoding="utf-8").split("\n"), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} is not in {rel}")


def build(tmp_path: Path) -> Path:
    for rel, text in _FILES.items():
        put(tmp_path, rel, text)
    return tmp_path


def _where(findings: list[Finding]) -> list[tuple[str, int]]:
    return [(f.file, f.line) for f in findings]


def _only(findings: list[Finding]) -> Finding:
    assert len(findings) == 1, "\n" + _show(findings)
    finding = findings[0]
    # A finding names a file of the tree (a path from the root, not an absolute one), a real
    # line (1-based) and says what is wrong.
    assert finding.file
    assert not finding.file.startswith("/")
    assert finding.line >= 1
    assert finding.message.strip()
    return finding


@pytest.mark.parametrize("check", _ALL_CHECKS, ids=lambda c: c.__name__)
def test_the_made_up_good_tree_passes_every_check(
    tmp_path: Path, check: Callable[[Path], list[Finding]]
) -> None:
    assert check(build(tmp_path)) == []


# --- check 1: links and anchors ---------------------------------------------------------------


def test_a_link_to_no_file_fails_with_its_file_and_line(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 7. Alarms", "A [broken](gone.md) link.\n\n## 7. Alarms")
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "broken"))
    assert "gone.md" in finding.message


def test_a_link_to_a_folder_with_files_resolves_and_an_empty_one_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "[plans](../development/plans/) [no](../nothing/)\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert "../nothing/" in finding.message


def test_an_anchor_to_no_heading_fails_in_the_same_file_and_in_another(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "[a](#no-such) [b](../development/plan.md#no-such-either) "
        "[c](../development/plan.md#in-work)\n\n## 7. Alarms",
    )
    findings = check_links(root)
    line = line_of(root, GUIDE_EN, "no-such")
    assert _where(findings) == [(GUIDE_EN, line), (GUIDE_EN, line)]
    assert "#no-such" in findings[0].message
    assert "#no-such-either" in findings[1].message


def test_anchors_with_polish_letters_resolve_as_written_and_percent_encoded(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_PL,
        "## 7. Alarmy",
        "### Ściąga: łódź i żaba\n\n[a](#ściąga-łódź-i-żaba) "
        "[b](#%C5%9Bci%C4%85ga-%C5%82%C3%B3d%C5%BA-i-%C5%BCaba) [c](#sciaga-lodz-i-zaba)"
        "\n\n## 7. Alarmy",
    )
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_PL, line_of(root, GUIDE_PL, "[c]"))
    assert "#sciaga-lodz-i-zaba" in finding.message


def test_anchors_of_repeated_headings_and_explicit_ids(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        '## Same\n\n## Same\n\n<a id="my-id"></a>\n\n'
        "[ok](#same) [ok](#same-1) [ok](#my-id) [bad](#same-2)\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert "#same-2" in finding.message


def test_a_heading_that_is_another_headings_numbered_slug_pushes_the_next_one_on() -> None:
    # GitHub: foo, "foo-1" (its own slug), then foo again: "foo-1" is taken, so "foo-2".
    assert heading_anchors("# foo\n\n# foo-1\n\n# foo\n") == {"foo", "foo-1", "foo-2"}
    assert heading_anchors("# foo\n\n# foo\n\n# foo\n") == {"foo", "foo-1", "foo-2"}
    assert heading_anchors("# foo\n\n# foo\n\n# foo-1\n") == {"foo", "foo-1", "foo-1-1"}
    assert heading_anchors("# Same\n\n# same\n") == {"same", "same-1"}


def test_the_third_of_three_equal_headings_is_the_second_numbered_anchor(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "## Foo\n\n## foo-1\n\n## Foo\n\n[ok](#foo) [ok](#foo-1) [ok](#foo-2) [bad](#foo-3)"
        "\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "[bad]"))
    assert "#foo-3" in finding.message


def test_a_heading_that_is_code_keeps_the_underscores_of_its_code(tmp_path: Path) -> None:
    assert slug("`_attr`") == "_attr"
    assert slug("The `_attr_name_` entry") == "the-_attr_name_-entry"
    assert slug("_emphasis_ and `x_y`") == "emphasis-and-x_y"
    assert slug("a snake_case word") == "a-snake_case-word"
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "## `_attr`\n\n[ok](#_attr) [bad](#attr)\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "[bad]"))


def test_a_heading_with_emoji_dash_and_code_gets_githubs_anchor() -> None:
    assert slug("7. Alarms and repair issues") == "7-alarms-and-repair-issues"
    assert slug("🔒 Step — the `core` part") == "-step--the-core-part"
    assert slug("Ściąga: łódź i żaba") == "ściąga-łódź-i-żaba"
    assert slug("A [link](x.md) and _emphasis_") == "a-link-and-emphasis"


def test_code_fences_inline_code_and_comments_are_not_links_or_headings(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "```\n[x](gone.md)\n# Not a heading\n```\n\n"
        "Inline `[y](gone.md)` and ``[z](gone.md)`` and <!-- [w](gone.md) --> are not links.\n\n"
        "[to the fenced one](#not-a-heading)\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert "#not-a-heading" in finding.message


def test_a_reference_style_definition_is_a_link(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        '[good]: ../development/plan.md\n[ref]: gone.md "Title"\n\n## 7. Alarms',
    )
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "[ref]:"))


def test_a_link_text_wrapped_over_lines_is_still_read(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 7. Alarms", "A [long\ntext](gone.md) here.\n\n## 7. Alarms")
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "text](gone.md)"))


def test_web_and_mail_links_are_not_followed(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "[a](https://example.invalid/x#y) [b](mailto:someone@example.invalid) "
        "[c](http://example.invalid)\n\n## 7. Alarms",
    )
    assert check_links(root) == []


def test_the_private_assessment_link_passes_only_from_claude_md(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "CLAUDE.md", "# Rules\n\n[private](home-assessment.md)\n")
    assert check_links(root) == []
    put(root, "CLAUDE.md", "# Rules\n\n[private](home-assessment.md) [other](missing.md)\n")
    assert "missing.md" in _only(check_links(root)).message
    put(root, "CLAUDE.md", "# Rules\n")
    edit(root, GUIDE_EN, "## 7. Alarms", "[p](../../../home-assessment.md)\n\n## 7. Alarms")
    assert "home-assessment.md" in _only(check_links(root)).message


def test_a_link_out_of_the_repository_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 7. Alarms", "[up](../../../../outside.md)\n\n## 7. Alarms")
    assert "leaves the repository" in _only(check_links(root)).message


def test_a_link_to_a_file_only_this_machine_holds_fails_in_a_git_tree(tmp_path: Path) -> None:
    root = build(tmp_path)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    put(root, "untracked.md", "# Only here\n")
    edit(root, GUIDE_EN, "## 7. Alarms", "[u](../../../untracked.md)\n\n## 7. Alarms")
    subprocess.run(["git", "-C", str(root), "add", GUIDE_EN], check=True)
    assert "untracked.md" in _only(check_links(root)).message


def _readme(root: Path, *lines: str) -> int:
    """Write README.md with the lines one per line after a title; the line of the first one."""
    put(root, "README.md", "# Plugin\n\n" + "\n".join(lines) + "\n")
    return 3


_HOME = "https://github.com/Shadow-230/vtherm-smart-boiler"
_RAW = "https://raw.githubusercontent.com/Shadow-230/vtherm-smart-boiler"


def test_full_github_addresses_of_the_repositorys_own_files_that_exist_pass(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, "assets/logo.png", "not a picture")
    _readme(
        root,
        f"[a]({_HOME}/blob/main/docs/en/user-guide/user-guide.md)",
        f"[b]({_HOME}/blob/qas/docs/en/user-guide/user-guide.md#7-alarms)",
        f"[c]({_HOME}/blob/main/docs/en/user-guide/user-guide.md#alarms-and-repair-issues)",
        f"[d]({_HOME}/tree/main/docs/en/user-guide) [e]({_HOME}/tree/main/docs/en/)",
        f"[f]({_HOME}/tree/main/docs/en/user-guide/user-guide.md)",
        f'<img src="{_RAW}/main/assets/logo.png" width="40">',
        f"[g]({_HOME}/blob/main/docs/en/user-guide/user-guide.md?plain=1#7-alarms)",
        f"[h]({_HOME}/blob/main/docs/pl/user-guide/user-guide.md#7-alarmy)",
        f"[i]({_HOME}/blob/main/assets/logo.png#L10)",
    )
    assert check_links(root) == []


def test_full_github_addresses_that_are_not_files_of_the_repository_are_not_followed(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    _readme(
        root,
        f"[a]({_HOME}/tree/qas) [b]({_HOME}/tree/qas/) [c]({_HOME}/commits/qas)",
        f"[d]({_HOME}/releases) [e]({_HOME}/issues) [f](https://github.com/Shadow-230)",
        "[g](https://github.com/other/project/blob/main/gone.md)",
        f"[h]({_HOME}/pull/12) [i](mailto:someone@example.invalid)",
    )
    assert check_links(root) == []


def test_a_github_address_of_a_file_the_repository_does_not_hold_fails_at_its_line(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        "[ok](docs/en/README.md)",
        f"[blob]({_HOME}/blob/main/docs/en/gone.md)",
        f"[raw]({_RAW}/main/docs/en/gone.png)",
        f"[tree]({_HOME}/tree/main/docs/nothing/here)",
        f"[twice]({_HOME}/blob/main/docs/en/gone.md#x)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + n) for n in (1, 2, 3, 4)]
    assert all("points to no file" in f.message for f in findings)
    assert "blob/main/docs/en/gone.md" in findings[0].message


def test_a_github_address_with_an_anchor_that_matches_no_heading_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        f"[ok]({_HOME}/blob/main/docs/en/user-guide/user-guide.md#7-alarms)",
        f"[bad]({_HOME}/blob/main/docs/en/user-guide/user-guide.md#no-such-heading)",
        f"[bad2]({_HOME}/blob/main/docs/pl/user-guide/user-guide.md#7-alarms)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + 1), ("README.md", first + 2)]
    assert "#no-such-heading" in findings[0].message
    assert "#7-alarms" in findings[1].message
    assert "docs/pl/user-guide/user-guide.md" in findings[1].message


def test_a_blob_address_of_a_folder_or_with_no_path_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        f"[folder]({_HOME}/blob/main/docs/en/user-guide)",
        f"[nothing]({_HOME}/blob/main)",
        f"[nothing2]({_HOME}/blob/main/)",
        f"[rawfolder]({_RAW}/main/docs/en/user-guide)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + n) for n in range(4)]
    assert "folder" in findings[0].message
    assert "no path" in findings[1].message
    assert "no path" in findings[2].message
    assert "folder" in findings[3].message


def test_a_github_address_in_an_html_picture_or_a_link_is_checked_like_a_markdown_one(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        f'<p><img src="{_RAW}/main/docs/en/gone.png" alt="x"></p>',
        f'<a href="{_HOME}/blob/main/docs/en/gone.md">gone</a>',
    )
    assert _where(check_links(root)) == [("README.md", first), ("README.md", first + 1)]


def test_a_github_address_passes_the_allow_list_only_by_its_path(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "CLAUDE.md", f"# Rules\n\n[private]({_HOME}/blob/main/home-assessment.md)\n")
    assert check_links(root) == []
    put(root, "README.md", f"# Plugin\n\n[private]({_HOME}/blob/main/home-assessment.md)\n")
    assert _where(check_links(root)) == [("README.md", 3)]


def test_a_colon_after_a_file_name_is_not_a_scheme(tmp_path: Path) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        "[ok](docs/en/README.md)",
        "[a](docs/en/README.md:12)",
        "[b](technical.md:12)",
        "[c](tel:0123)",
        "[d](HTTPS://example.invalid/x) [e](MAILTO:someone@example.invalid)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + n) for n in (1, 2, 3)]
    assert "README.md:12" in findings[0].message
    assert "technical.md:12" in findings[1].message


def test_a_picture_inside_a_link_is_checked_as_well_as_the_link(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "assets/logo.png", "not a picture")
    first = _readme(
        root,
        "[![ok](assets/logo.png)](docs/en/README.md)",
        "[![bad picture](assets/gone.png)](docs/en/README.md)",
        "[![ok picture](assets/logo.png)](docs/en/gone.md)",
        "[![both bad](assets/gone.png)](docs/en/gone.md) [![ok](assets/logo.png)](README.md)",
        "[<img src='assets/gone.png'>](docs/en/README.md)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + n) for n in (1, 2, 3, 3, 4)]
    assert "assets/gone.png" in findings[0].message
    assert "docs/en/gone.md" in findings[1].message
    assert {findings[2].message.split("'")[1], findings[3].message.split("'")[1]} == {
        "assets/gone.png",
        "docs/en/gone.md",
    }


def test_the_src_and_href_of_html_tags_are_links_like_any_other(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "assets/logo.png", "not a picture")
    first = _readme(
        root,
        '<img src="assets/logo.png" width="10"> <a href="docs/en/README.md">ok</a>',
        '<img alt="x" src="assets/gone.png">',
        "<a class='x' href='docs/en/gone.md'>gone</a>",
        '<a href="#no-such-heading">anchor</a> <a href="#plugin">fine</a>',
        '<img\n  src="assets/gone-two.png"\n  alt="wrapped">',
    )
    findings = check_links(root)
    assert _where(findings) == [
        ("README.md", first + 1),
        ("README.md", first + 2),
        ("README.md", first + 3),
        ("README.md", first + 5),
    ]
    assert "assets/gone-two.png" in findings[3].message


def test_html_that_is_not_a_relative_link_is_not_followed(tmp_path: Path) -> None:
    root = build(tmp_path)
    _readme(
        root,
        '<a id="somewhere"></a> <a name="other"></a> <a href="">empty</a>',
        '<a href="https://example.invalid/x">web</a> <img src="https://example.invalid/a.png">',
        '<a href="mailto:someone@example.invalid">mail</a> <img data-src="gone.png">',
        "`<img src=\"gone.png\">` and <!-- <a href='gone.md'> --> in code and comments",
        '```html\n<img src="gone.png">\n```',
    )
    assert check_links(root) == []


# --- check 2: the Polish twins ----------------------------------------------------------------


def test_a_current_document_with_no_twin_fails_at_its_map_row(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/extra.md", "# Extra\n")
    edit(
        root, EN_MAP, "| [Release plans]", "| [Extra](extra.md) | current | no |\n| [Release plans]"
    )
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (EN_MAP, line_of(root, EN_MAP, "[Extra]"))
    assert "docs/pl/extra.md" in finding.message


def test_only_the_listed_english_only_document_may_lack_a_twin(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/testing/reports/unreleased.md", "# In work\n")
    edit(
        root,
        EN_MAP,
        "| [Release plans]",
        "| [In work](testing/reports/unreleased.md) | current | no |\n| [Release plans]",
    )
    assert check_twins(root) == []
    put(root, "docs/en/testing/reports/other.md", "# Other\n")
    edit(
        root,
        EN_MAP,
        "| [Release plans]",
        "| [Other](testing/reports/other.md) | current | no |\n| [Release plans]",
    )
    assert "docs/pl/testing/reports/other.md" in _only(check_twins(root)).message


def test_which_documents_are_current_is_read_from_the_map_not_from_the_folder(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    (root / GUIDE_PL).unlink()
    edit(root, EN_MAP, "user-guide.md) | current |", "user-guide.md) | history |")
    edit(
        root,
        PL_MAP,
        "| [Przewodnik](user-guide/user-guide.md) | aktualny |"
        " [tak](../en/user-guide/user-guide.md) |\n",
        "",
    )
    assert check_twins(root) == []


def test_a_twin_with_a_heading_missing_fails_at_the_english_heading(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_PL, "## 9. Encje\n\n", "")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "## 9. Entities"))
    assert GUIDE_PL in finding.message


def test_a_heading_only_the_twin_has_fails_at_the_twins_line(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_PL, "## 9. Encje", "### 7.1 Dodatek\n\n## 9. Encje")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (GUIDE_PL, line_of(root, GUIDE_PL, "### 7.1 Dodatek"))
    assert GUIDE_EN in finding.message


def test_a_twin_heading_of_another_level_or_number_fails_both_ways(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_PL, "## 9. Encje", "### 9. Encje")
    assert _where(check_twins(root)) == [
        (GUIDE_EN, line_of(root, GUIDE_EN, "## 9. Entities")),
        (GUIDE_PL, line_of(root, GUIDE_PL, "### 9. Encje")),
    ]
    edit(root, GUIDE_PL, "### 9. Encje", "## 8. Encje")
    assert _where(check_twins(root)) == [
        (GUIDE_EN, line_of(root, GUIDE_EN, "## 9. Entities")),
        (GUIDE_PL, line_of(root, GUIDE_PL, "## 8. Encje")),
    ]


def test_a_heading_inside_a_code_fence_is_not_counted(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 9. Entities", "```\n# a comment\n```\n\n## 9. Entities")
    assert check_twins(root) == []


def test_a_map_row_with_an_unknown_status_or_no_link_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, EN_MAP, "user-guide.md) | current |", "user-guide.md) | curent |")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (EN_MAP, line_of(root, EN_MAP, "curent"))
    root2 = build(tmp_path / "second")
    edit(root2, EN_MAP, "| [Release plans](development/plans/) |", "| Release plans |")
    assert "links no document" in _only(check_twins(root2)).message


def test_the_polish_map_calling_a_twin_history_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        PL_MAP,
        "| [Przewodnik](user-guide/user-guide.md) | aktualny",
        "| [Przewodnik](user-guide/user-guide.md) | historia",
    )
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (PL_MAP, line_of(root, PL_MAP, "Przewodnik"))


def test_the_maps_own_headings_must_match_too(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, PL_MAP, "## Dokumenty\n\n", "")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (EN_MAP, line_of(root, EN_MAP, "## The documents"))


def test_a_missing_map_fails_instead_of_passing_for_want_of_input(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / EN_MAP).unlink()
    findings = check_twins(root)
    assert findings
    assert findings[0].file == EN_MAP


_README_EN = "# Plugin\n\n## Install\n\nText.\n\n### From HACS\n\nText.\n\n## Use\n\nText.\n"
_README_PL = "# Wtyczka\n\n## Instalacja\n\nTekst.\n\n### Z HACS\n\nTekst.\n\n## Użycie\n\nTekst.\n"


def test_the_readme_pair_with_the_same_headings_passes(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    put(root, "README.pl.md", _README_PL)
    assert check_twins(root) == []


def test_a_readme_heading_missing_from_the_polish_readme_fails_at_the_english_line(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    put(root, "README.pl.md", _README_PL.replace("## Użycie\n\nTekst.\n", ""))
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == ("README.md", line_of(root, "README.md", "## Use"))
    assert "README.pl.md" in finding.message


def test_a_heading_only_the_polish_readme_has_fails_at_its_line(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    put(root, "README.pl.md", _README_PL + "\n## Licencja\n\nTekst.\n")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (
        "README.pl.md",
        line_of(root, "README.pl.md", "Licencja"),
    )
    assert "README.md" in finding.message


def test_a_readme_heading_of_another_level_fails_both_ways(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    put(root, "README.pl.md", _README_PL.replace("## Użycie", "### Użycie"))
    assert _where(check_twins(root)) == [
        ("README.md", line_of(root, "README.md", "## Use")),
        ("README.pl.md", line_of(root, "README.pl.md", "### Użycie")),
    ]


def test_an_english_readme_with_no_polish_one_fails_at_its_first_line(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == ("README.md", 1)
    assert "README.pl.md" in finding.message


def test_a_heading_inside_a_readmes_code_fence_is_not_counted(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN + "\n```\n# a comment\n```\n")
    put(root, "README.pl.md", _README_PL)
    assert check_twins(root) == []


# --- check 3: the map, the board, the reviews' index -------------------------------------------


def test_a_document_the_map_does_not_list_fails_in_each_language(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/stray.md", "# Stray\n")
    put(root, "docs/pl/zabłąkany.md", "# Zabłąkany\n")
    findings = check_map_lists_every_document(root)
    assert _where(findings) == [
        (EN_MAP, line_of(root, EN_MAP, "| Document |")),
        (PL_MAP, line_of(root, PL_MAP, "| Dokument |")),
    ]
    assert "docs/en/stray.md" in findings[0].message
    assert "docs/pl/zabłąkany.md" in findings[1].message


def test_a_file_in_a_listed_folder_is_listed_with_it_but_not_one_beside_it(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, f"{PLANS_DIR}/plan-new.md", "# New\n")
    assert check_map_lists_every_document(root) == []
    put(root, "docs/en/development/plans-extra/x.md", "# X\n")
    assert "plans-extra/x.md" in _only(check_map_lists_every_document(root)).message


@pytest.mark.parametrize(
    "link", ["#documents", "./", ".", "", "../en/", "../en", "/docs/en/", "../", "README.md/.."]
)
def test_a_map_row_that_links_the_languages_own_folder_covers_no_document(
    tmp_path: Path, link: str
) -> None:
    root = build(tmp_path)
    put(root, "docs/en/stray.md", "# Stray\n")
    edit(
        root, EN_MAP, "| [Release plans]", f"| [Index]({link}) | history | no |\n| [Release plans]"
    )
    findings = check_map_lists_every_document(root)
    row = line_of(root, EN_MAP, "[Index]")
    # the row itself is refused, and the stray document is still not listed
    assert _where(findings) == [(EN_MAP, row), (EN_MAP, line_of(root, EN_MAP, "| Document |"))]
    assert "whole of docs/en" in findings[0].message or "no document" in findings[0].message
    assert "docs/en/stray.md" in findings[1].message


def test_a_map_row_that_links_the_own_folder_is_a_finding_for_the_twins_check_too(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    edit(
        root, PL_MAP, "| [Plany wydań]", "| [Spis](#dokumenty) | historia | nie |\n| [Plany wydań]"
    )
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (PL_MAP, line_of(root, PL_MAP, "[Spis]"))


def test_a_map_row_for_a_subfolder_or_the_other_languages_folder_still_counts(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, "docs/en/development/reviews/review-9.md", "# R\n")
    assert check_map_lists_every_document(root) == []
    edit(
        root, EN_MAP, "| [Release plans]", "| [Polish](../pl/) | history | no |\n| [Release plans]"
    )
    assert check_map_lists_every_document(root) == []


def test_a_plan_not_on_the_board_fails_naming_the_plan_on_each_board(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, PLAN_C, "# Plan C\n")
    findings = check_board_rows(root)
    # at the header of each board's table, where the plan's row belongs
    assert _where(findings) == [
        (BOARD, line_of(root, BOARD, "| Code |")),
        (BOARD_PL, line_of(root, BOARD_PL, "| Kod |")),
    ]
    assert all(PLAN_C in f.message for f in findings)


def test_a_plan_on_the_english_board_only_fails_at_the_polish_board(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, BOARD_PL, "| B | drugi | [`plan-b.md`](../../en/development/plans/plan-b.md) |", "")
    finding = _only(check_board_rows(root))
    assert (finding.file, finding.line) == (BOARD_PL, line_of(root, BOARD_PL, "| Kod |"))
    assert PLAN_B in finding.message


def test_a_plan_in_two_rows_of_the_polish_board_fails_at_its_second_row(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        BOARD_PL,
        "| B | drugi",
        "| A2 | jeszcze raz | [`plan-a.md`](../../en/development/plans/plan-a.md) |\n| B | drugi",
    )
    finding = _only(check_board_rows(root))
    assert (finding.file, finding.line) == (BOARD_PL, line_of(root, BOARD_PL, "| A2 |"))
    assert PLAN_A in finding.message


def test_a_missing_polish_board_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / BOARD_PL).unlink()
    finding = _only(check_board_rows(root))
    assert (finding.file, finding.line) == (BOARD_PL, 1)
    assert "board is missing" in finding.message


def test_a_plan_in_two_rows_fails_at_the_second_row(tmp_path: Path) -> None:
    root = build(tmp_path)
    board = "docs/en/development/plan.md"
    edit(
        root,
        board,
        "| B | the second",
        "| A2 | again | [`plan-a.md`](plans/plan-a.md#x) |\n| B | the second",
    )
    finding = _only(check_board_rows(root))
    assert (finding.file, finding.line) == (board, line_of(root, board, "| A2 |"))
    assert PLAN_A in finding.message
    assert "2 rows" in finding.message


def test_a_plan_named_only_in_prose_or_twice_in_one_row_is_counted_as_it_stands(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    board = "docs/en/development/plan.md"
    put(root, PLAN_C, "# Plan C\n")
    edit(
        root,
        BOARD_PL,
        "| B | drugi",
        "| C | trzeci | [`plan-c.md`](../../en/development/plans/plan-c.md) |\n| B | drugi",
    )
    edit(
        root,
        board,
        "## In work",
        "Also see [`plan-c.md`](plans/plan-c.md) in the text.\n\n## In work",
    )
    finding = _only(check_board_rows(root))
    assert PLAN_C in finding.message
    assert (finding.file, finding.line) == (board, line_of(root, board, "| Code |"))
    edit(
        root,
        board,
        "| B | the second",
        "| C | third | [`plan-c.md`](plans/plan-c.md) and [again](plans/plan-c.md#x) |\n"
        "| B | the second",
    )
    assert check_board_rows(root) == []


def test_a_missing_board_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / "docs/en/development/plan.md").unlink()
    assert "board is missing" in _only(check_board_rows(root)).message


def test_a_review_the_index_does_not_list_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, REVIEW_2, "# Review 2\n")
    edit(
        root,
        REVIEWS_INDEX,
        "# Code reviews",
        "# Code reviews\n\nSee also [`review-2.md`](review-2.md).",
    )
    finding = _only(check_reviews_index(root))
    # at the header of the index's table, where the review's row belongs
    assert (finding.file, finding.line) == (REVIEWS_INDEX, line_of(root, REVIEWS_INDEX, "| Date |"))
    assert REVIEW_2 in finding.message


# --- check 4: the guide names every entity and repair issue -----------------------------------


def _json_line(root: Path, rel: str, needle: str) -> int:
    return line_of(root, rel, needle)


def test_an_entity_named_only_inside_another_name_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Boiler Diagnosis | a verdict |")
    finding = _only(check_guide_names(root))
    assert (finding.file, finding.line) == (
        EN_JSON,
        _json_line(root, EN_JSON, '"name": "Diagnosis"'),
    )
    assert "'Diagnosis'" in finding.message
    assert GUIDE_EN in finding.message


def test_an_entity_named_only_in_a_sentence_fails_and_in_bold_passes(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "| Diagnosis | a verdict |",
        "| Boiler Diagnosis | a verdict |\n\nThe Diagnosis tells all.",
    )
    assert "'Diagnosis'" in _only(check_guide_names(root)).message
    edit(root, GUIDE_EN, "The Diagnosis tells all.", "The **Diagnosis** tells all.")
    assert check_guide_names(root) == []


def test_a_repair_title_with_a_placeholder_must_stand_whole_around_it(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Circuit … has no rooms |", "| Circuit has no rooms |")
    finding = _only(check_guide_names(root))
    assert (finding.file, finding.line) == (
        EN_JSON,
        _json_line(root, EN_JSON, '"title": "Circuit {circuit} has no rooms"'),
    )
    assert "Circuit {circuit} has no rooms" in finding.message
    edit(root, GUIDE_EN, "| Circuit has no rooms |", "| Circuit 2 has no rooms |")
    assert check_guide_names(root) == []


def test_a_repair_title_in_a_sentence_only_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "| Circuit … has no rooms | no room is on it |",
        "| Something else | Circuit 3 has no rooms, it says. |",
    )
    assert "has no rooms" in _only(check_guide_names(root)).message


def test_a_name_may_stand_in_a_list_with_marks_and_a_note(tmp_path: Path) -> None:
    pattern = name_pattern("Diagnosis")
    assert pattern.search("Diagnosis")
    assert pattern.search("Diagnosis *hidden*")
    assert pattern.search("Signals, Diagnosis *hidden*")
    assert pattern.search("Diagnosis (24 h), Signals")
    assert not pattern.search("Boiler Diagnosis")
    assert not pattern.search("Diagnosis and more")
    assert not pattern.search("diagnosis")
    assert name_pattern("Zone {zone} is cold").search("Zone … is cold")
    assert not name_pattern("Zone {zone} is cold").search("Zone is cold")


def test_only_the_marks_and_notes_the_guides_use_may_follow_a_name() -> None:
    en = name_pattern("Diagnosis")
    for tail in ("*hidden*", "*disabled*", "(24 h)", "(24 h) *hidden*", "*hidden* (3 variants)"):
        assert en.search(f"Diagnosis {tail}"), tail
    for tail in (
        "*something else*",
        "*Hidden*",
        "*ukryta*",
        "**hidden**",
        "(a (nested) note)",
        "(unclosed",
        "[a note]",
        "- a note",
        "*hidden* and more",
    ):
        assert not en.search(f"Diagnosis {tail}"), tail
    pl = name_pattern("Diagnoza", lang="pl")
    for tail in ("*ukryta*", "*ukryty*", "*ukryte*", "*wyłączona*", "(24 h) *ukryta*"):
        assert pl.search(f"Diagnoza {tail}"), tail
    for tail in ("*hidden*", "*disabled*", "*inna*", "*ukryta"):
        assert not pl.search(f"Diagnoza {tail}"), tail


def test_a_name_followed_by_italics_the_guide_does_not_use_is_not_named(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Diagnosis *loud* | a verdict |")
    assert "'Diagnosis'" in _only(check_guide_names(root)).message
    edit(root, GUIDE_EN, "| Diagnosis *loud* |", "| Diagnosis *hidden* |")
    assert check_guide_names(root) == []
    edit(root, GUIDE_PL, "| Diagnoza | werdykt |", "| Diagnoza *hidden* | werdykt |")
    assert "'Diagnoza'" in _only(check_guide_names(root)).message
    edit(root, GUIDE_PL, "| Diagnoza *hidden* |", "| Diagnoza *ukryta* |")
    assert check_guide_names(root) == []


def test_a_repair_title_with_variants_may_stand_as_its_base_with_a_note_that_says_so() -> None:
    title = "The relay failed: the house is cold"
    assert name_pattern(title, title=True).search("The relay failed (2 variants)")
    assert name_pattern(title, title=True).search("The relay failed (dwa warianty)")
    assert not name_pattern(title, title=True).search("The relay failed")
    assert not name_pattern(title, title=True).search("The relay failed (hot water)")
    assert not name_pattern(title).search("The relay failed (2 variants)")


def test_typographic_quotes_equal_plain_ones(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, EN_JSON, "Water pressure low", "Water “pressure” low")
    assert "pressure" in _only(check_guide_names(root)).message
    edit(root, GUIDE_EN, "| Water pressure low |", '| Water "pressure" low |')
    assert check_guide_names(root) == []


def test_polish_names_are_searched_only_in_the_tables_of_the_alarms_and_the_entities(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    # In bold in running text, and as a first cell of a table in another section: neither counts.
    edit(root, GUIDE_PL, "| Diagnoza | werdykt |", "| Inna | werdykt |")
    edit(
        root,
        GUIDE_PL,
        "## 1. Start",
        "## 1. Start\n\nTo jest **Diagnoza** w tekście.\n\n"
        "| Nazwa | Opis |\n|---|---|\n| Diagnoza | x |",
    )
    finding = _only(check_guide_names(root))
    assert (finding.file, finding.line) == (
        PL_JSON,
        _json_line(root, PL_JSON, '"name": "Diagnoza"'),
    )
    edit(root, GUIDE_PL, "| Inna | werdykt |", "| Diagnoza | werdykt |")
    assert check_guide_names(root) == []


def test_english_first_cells_count_in_every_section(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Other | a verdict |")
    edit(
        root,
        GUIDE_EN,
        "## 1. Start",
        "## 1. Start\n\n| Name | What |\n|---|---|\n| Diagnosis | in another section |",
    )
    assert check_guide_names(root) == []


def test_a_name_on_the_left_out_list_is_not_asked_for_and_the_list_names_a_reason(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Other | a verdict |")
    assert _only(check_guide_names(root)).key == "entity.sensor.diagnosis"
    assert check_guide_names(root, {"entity.sensor.diagnosis": "left out"}) == []
    assert GUIDE_LEFT_OUT
    assert all(reason.strip() for reason in GUIDE_LEFT_OUT.values())
    assert all(reason.strip() for reason in KNOWN_GAPS.values())


def _add_issues(root: Path, rel: str, titles: dict[str, str]) -> None:
    """Add repair issues (key: title) to a translation file of the made-up tree."""
    data = json.loads((root / rel).read_text(encoding="utf-8"))
    data["issues"].update({key: {"title": title} for key, title in titles.items()})
    (root / rel).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _variants_tree(tmp_path: Path, en_note: str, pl_note: str) -> Path:
    """The good tree with two repair issues of one base in each language, the guides naming the
    base with the given notes (the text between the brackets)."""
    root = build(tmp_path)
    _add_issues(
        root,
        EN_JSON,
        {
            "relay_cold": "The relay failed: the house is cold",
            "relay_heat": "The relay failed: the boiler may keep heating",
        },
    )
    _add_issues(
        root,
        PL_JSON,
        {
            "relay_cold": "Przekaźnik zawiódł: dom jest zimny",
            "relay_heat": "Przekaźnik zawiódł: kocioł może grzać",
        },
    )
    edit(
        root,
        GUIDE_EN,
        "| Circuit … has no rooms | no room is on it |",
        "| Circuit … has no rooms | no room is on it |\n"
        f"| The relay failed ({en_note}) | see below |",
    )
    edit(
        root,
        GUIDE_PL,
        "| Obwód … nie ma pokoi | żaden pokój nie jest na nim |",
        "| Obwód … nie ma pokoi | żaden pokój nie jest na nim |\n"
        f"| Przekaźnik zawiódł ({pl_note}) | zobacz niżej |",
    )
    return root


def test_a_variants_note_that_gives_the_number_of_repair_issues_passes(tmp_path: Path) -> None:
    root = _variants_tree(tmp_path, "2 variants", "2 warianty")
    assert check_guide_variants(root) == []
    assert check_guide_names(root) == []
    for en_note, pl_note in (
        ("two variants", "dwa warianty"),
        ("2 variants: the house is cold, or the boiler may keep heating", "dwa warianty: a, b"),
        ("a repair issue, 2 variants", "zgłoszenie, 2 warianty"),
    ):
        root = _variants_tree(tmp_path / en_note[:8], en_note, pl_note)
        assert check_guide_variants(root) == [], (en_note, pl_note)


def test_a_variants_note_with_a_wrong_number_fails_at_the_guides_line(tmp_path: Path) -> None:
    root = _variants_tree(tmp_path, "3 variants", "2 warianty")
    finding = _only(check_guide_variants(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "The relay failed"))
    assert "'The relay failed'" in finding.message
    assert "says 3" in finding.message
    assert "2 repair issue" in finding.message
    root2 = _variants_tree(tmp_path / "second", "two variants", "trzy warianty")
    finding = _only(check_guide_variants(root2))
    assert (finding.file, finding.line) == (
        GUIDE_PL,
        line_of(root2, GUIDE_PL, "Przekaźnik zawiódł"),
    )
    assert "says 3" in finding.message
    assert PL_JSON in finding.message


@pytest.mark.parametrize(
    ("en_note", "pl_note"),
    [
        ("variants", "warianty"),
        ("some variants", "kilka wariantów"),
        ("a few variants: x", "parę wariantów: x"),
        ("variants: 2", "warianty: 2"),
    ],
)
def test_a_variants_note_with_no_number_fails(tmp_path: Path, en_note: str, pl_note: str) -> None:
    root = _variants_tree(tmp_path, en_note, pl_note)
    findings = check_guide_variants(root)
    assert _where(findings) == [
        (GUIDE_EN, line_of(root, GUIDE_EN, "The relay failed")),
        (GUIDE_PL, line_of(root, GUIDE_PL, "Przekaźnik zawiódł")),
    ]
    assert all("gives no number" in f.message for f in findings)


def test_each_language_is_counted_against_its_own_translations(tmp_path: Path) -> None:
    root = _variants_tree(tmp_path, "2 variants", "2 warianty")
    _add_issues(root, PL_JSON, {"relay_third": "Przekaźnik zawiódł: trzeci wariant"})
    finding = _only(check_guide_variants(root))
    assert (finding.file, finding.line) == (GUIDE_PL, line_of(root, GUIDE_PL, "Przekaźnik zawiódł"))
    assert "says 2" in finding.message
    assert "3 repair issue" in finding.message


def test_a_title_with_no_colon_and_two_keys_with_one_title_are_each_counted(
    tmp_path: Path,
) -> None:
    root = _variants_tree(tmp_path, "2 variants", "2 warianty")
    _add_issues(root, EN_JSON, {"relay_plain": "The relay failed"})
    assert "says 2" in _only(check_guide_variants(root)).message  # three now
    edit(root, GUIDE_EN, "The relay failed (2 variants)", "The relay failed (3 variants)")
    assert check_guide_variants(root) == []
    _add_issues(root, EN_JSON, {"relay_plain_again": "The relay failed"})  # the same title twice
    assert "says 3" in _only(check_guide_variants(root)).message
    edit(root, GUIDE_EN, "The relay failed (3 variants)", "The relay failed (4 variants)")
    assert check_guide_variants(root) == []


def test_a_variants_note_on_a_repair_issue_that_has_one_title_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Circuit … has no rooms |", "| Circuit … has no rooms (2 variants) |")
    finding = _only(check_guide_variants(root))
    assert "says 2" in finding.message
    assert "1 repair issue" in finding.message


def test_a_note_that_is_no_variants_note_or_names_no_repair_issue_is_not_read(
    tmp_path: Path,
) -> None:
    root = _variants_tree(tmp_path, "hot water", "ciepła woda")
    assert check_guide_variants(root) == []
    edit(root, GUIDE_EN, "| Diagnosis |", "| Diagnosis (7 variants) |")
    assert check_guide_variants(root) == []  # an entity is no repair issue
    edit(root, GUIDE_EN, "| Circuit … has no rooms |", "| Another (7 variants) |")
    assert check_guide_variants(root) == []


def test_a_variants_note_of_a_base_with_a_placeholder_is_counted_too(tmp_path: Path) -> None:
    root = build(tmp_path)
    _add_issues(root, EN_JSON, {"c2": "Circuit {circuit} has no rooms: it is idle"})
    edit(root, GUIDE_EN, "| Circuit … has no rooms |", "| Circuit … has no rooms (2 variants) |")
    assert check_guide_variants(root) == []
    edit(root, GUIDE_EN, "(2 variants)", "(5 variants)")
    assert "says 5" in _only(check_guide_variants(root)).message


def test_a_missing_guide_or_translation_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / GUIDE_PL).unlink()
    assert _where(check_guide_names(root)) == [(GUIDE_PL, 1)]
    root2 = build(tmp_path / "second")
    (root2 / EN_JSON).unlink()
    assert _where(check_guide_names(root2)) == [(GUIDE_EN, 1)]


def test_a_translation_file_that_is_not_json_raises_instead_of_passing(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, EN_JSON, "{ not json")
    with pytest.raises(json.JSONDecodeError):
        check_guide_names(root)


def test_a_section_put_in_before_the_alarms_does_not_move_the_polish_names(tmp_path: Path) -> None:
    root = build(tmp_path)
    # The Polish sections are found by their ids, not by their numbers 7 and 9.
    edit(
        root,
        GUIDE_PL,
        '<a id="alarms-and-repair-issues"></a>\n\n## 7. Alarmy',
        "## 2. Nowa\n\n| Nazwa | Opis |\n|---|---|\n"
        "| Niskie ciśnienie wody | tu nie liczy się |\n\n"
        '<a id="alarms-and-repair-issues"></a>\n\n## 8. Alarmy',
    )
    edit(root, GUIDE_PL, "## 9. Encje", "## 10. Encje")
    assert check_guide_names(root) == []
    # a name that stands only in the new section's table is not named in the alarms' tables
    edit(root, GUIDE_PL, "| Niskie ciśnienie wody | za niskie |", "| Inny alarm | za niskie |")
    finding = _only(check_guide_names(root))
    assert finding.file == PL_JSON
    assert "'Niskie ciśnienie wody'" in finding.message


def test_the_section_of_an_id_ends_at_the_next_level_two_heading(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_PL,
        '<a id="entities"></a>',
        "## 8. Dodatek\n\n| Nazwa | Opis |\n|---|---|\n| Diagnoza | w dodatku |\n\n"
        '<a id="entities"></a>',
    )
    edit(root, GUIDE_PL, "| Diagnoza | werdykt |", "| Inna | werdykt |")
    assert "'Diagnoza'" in _only(check_guide_names(root)).message
    # subsections of the section (level 3) belong to it
    edit(
        root,
        GUIDE_PL,
        "| Inna | werdykt |",
        "### 9.1 Pod\n\n| Encja | Co |\n|---|---|\n| Diagnoza | x |",
    )
    assert check_guide_names(root) == []


@pytest.mark.parametrize("anchor_id", list(GUIDE_SECTION_IDS))
def test_a_polish_guide_without_a_sections_id_fails_at_the_guide(
    tmp_path: Path, anchor_id: str
) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_PL, f'<a id="{anchor_id}"></a>\n\n', "")
    finding = _only(check_guide_names(root))
    assert (finding.file, finding.line) == (GUIDE_PL, 1)
    assert anchor_id in finding.message
    assert check_guide_variants(root) == []  # not read where the sections cannot be found


def test_an_id_in_a_code_fence_or_with_no_heading_after_it_does_not_count(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_PL,
        '<a id="entities"></a>\n\n',
        '```\n<a id="entities"></a>\n```\n\n',
    )
    assert "entities" in _only(check_guide_names(root)).message
    root2 = build(tmp_path / "second")
    edit(root2, GUIDE_PL, "## 9. Encje", "### 9. Encje")
    assert "entities" in _only(check_guide_names(root2)).message


def test_the_english_guide_needs_no_ids_to_have_its_names_found(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, '<a id="entities"></a>\n\n', "")
    edit(root, GUIDE_EN, '<a id="alarms-and-repair-issues"></a>\n\n', "")
    assert check_guide_names(root) == []


def test_a_name_on_the_left_out_list_that_the_translations_dropped_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Other | a verdict |")
    edit(root, GUIDE_PL, "| Diagnoza | werdykt |", "| Inna | werdykt |")
    assert check_left_out(root, {"entity.sensor.diagnosis": "left out"}) == []
    findings = check_left_out(root, {"entity.sensor.gone": "left out", "issues.gone": "x"})
    assert _where(findings) == [(EN_JSON, 1), (PL_JSON, 1), (EN_JSON, 1), (PL_JSON, 1)]
    assert "entity.sensor.gone" in findings[0].message
    assert "drop it" in findings[0].message


def test_a_left_out_key_missing_from_one_translation_fails_at_that_file(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Other | a verdict |")
    edit(root, PL_JSON, '"diagnosis": {', '"diagnosis_pl": {')
    findings = check_left_out(root, {"entity.sensor.diagnosis": "left out"})
    assert _where(findings) == [(PL_JSON, 1)]


def test_a_left_out_key_the_guide_has_since_described_fails_at_its_name(tmp_path: Path) -> None:
    root = build(tmp_path)
    left_out = {"entity.sensor.diagnosis": "left out"}
    # the guides name it in both languages, so the entry has gone stale in both
    findings = check_left_out(root, left_out)
    assert _where(findings) == [
        (EN_JSON, _json_line(root, EN_JSON, '"name": "Diagnosis"')),
        (PL_JSON, _json_line(root, PL_JSON, '"name": "Diagnoza"')),
    ]
    assert "drop it from the list" in findings[0].message
    # described in one language only: stale there only
    edit(root, GUIDE_PL, "| Diagnoza | werdykt |", "| Inna | werdykt |")
    assert _where(check_left_out(root, left_out)) == [
        (EN_JSON, _json_line(root, EN_JSON, '"name": "Diagnosis"'))
    ]


def test_the_left_out_check_does_not_blame_a_guide_that_cannot_be_read(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_PL, '<a id="entities"></a>\n\n', "")
    edit(root, GUIDE_EN, "| Diagnosis | a verdict |", "| Other | a verdict |")
    assert check_left_out(root, {"entity.sensor.diagnosis": "left out"}) == []


# --- check 5: what a current document must not say --------------------------------------------


def test_a_current_english_document_saying_before_the_first_release_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "Values may change before the\nfirst release of it.\n\n## 7. Alarms",
    )
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, "before the"))
    assert "before the first release" in finding.message


def test_a_current_english_document_saying_not_released_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", "# Plugin\n\nThe plugin is not released yet.\n")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == ("README.md", 3)
    assert "not released" in finding.message


TYPOGRAPHIC_APOSTROPHE = chr(0x2019)


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("The plugin is not yet released.", "not yet released"),
        ("This version has not been released.", "not been released"),
        ("This version has not yet been released.", "not yet been released"),
        ("These versions have not been released.", "not been released"),
        ("The version was not released.", "not released"),
        ("Both were not yet released.", "not yet released"),
        ("The plugin is NOT YET RELEASED.", "NOT YET RELEASED"),
        ("The plugin isn't released.", "n't released"),
        ("The plugin hasn" + TYPOGRAPHIC_APOSTROPHE + "t been released.", "t been released"),
        ("It is not\nyet released.", "not yet released"),
        ("It is not yet\nbeen released.", "not yet been released"),
    ],
)
def test_the_forms_of_not_yet_released_in_english_fail_at_their_line(
    tmp_path: Path, text: str, said: str
) -> None:
    root = build(tmp_path)
    first = _readme(root, "Intro.", text)
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == ("README.md", first + 1)
    assert " ".join(said.split()).lower() in finding.message.lower()


@pytest.mark.parametrize(
    "text",
    [
        "Versions up to 0.2.3 were released. Not every release is a beta.",
        "A tag is not a release; do not release it without the owner.",
        "Not a released version: it is a draft.",
        "The unreleased notes are not unreleased text.",
        "It is not releasing, nor released-to-all.",
        "The plugin has been released, not hidden.",
        "Do not yet release it: wait.",
        "The notes were released not yet.",
        "A cannot-be-released plan, the knot released it.",
    ],
)
def test_english_words_that_only_look_like_not_released_pass(tmp_path: Path, text: str) -> None:
    root = build(tmp_path)
    _readme(root, text)
    assert check_forbidden_phrases(root) == []


@pytest.mark.parametrize(
    "text",
    [
        "Wersja jeszcze nie wyszła.",
        "Wersja nie wyszła jeszcze.",
        "Wtyczka nie wyszła.",
        "Nic jeszcze nie wyszło.",
        "Ta wersja nie wyszedł.",
        "Ta wersja NIE WYSZŁA.",
        "Wersja nie\njeszcze wyszła.",
    ],
)
def test_the_polish_forms_of_not_yet_out_fail_at_their_line(tmp_path: Path, text: str) -> None:
    root = build(tmp_path)
    put(root, GUIDE_PL, _FILES[GUIDE_PL] + f"\n{text}\n")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (
        GUIDE_PL,
        line_of(root, GUIDE_PL, text.split("\n", maxsplit=1)[0]),
    )


@pytest.mark.parametrize(
    "text",
    [
        "Wersja wyszła w grudniu, a poprzednia we wrześniu.",
        "0.1 i 0.2 nie wyszły osobno: wyszły razem.",
        "Użytkownik wyszedł z domu i jeszcze nie wrócił.",
        "Wyszła nowa wersja; jeszcze nie ma opisu.",
        "To nie wydanie, lecz plan; wydane są wersje do 0.2.3 włącznie.",
        "Nie wyjdzie bez zgody właściciela; wyszło dobrze.",
        "Zanim nie wyjdzie wersja, nic się nie zmienia.",
    ],
)
def test_polish_words_about_coming_out_that_are_no_such_statement_pass(
    tmp_path: Path, text: str
) -> None:
    root = build(tmp_path)
    put(root, GUIDE_PL, _FILES[GUIDE_PL] + f"\n{text}\n")
    assert check_forbidden_phrases(root) == []


def test_a_current_polish_document_saying_it_is_not_released_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    for text in (
        "Wtyczka nie została jeszcze wydana.",
        "Wtyczka jest niewydana.",
        "Wersja nie jest wydana.",
        "Nic jeszcze nie wydano.",
        "To zmieni się przed pierwszym\nwydaniem wtyczki.",
    ):
        put(root, GUIDE_PL, _FILES[GUIDE_PL] + f"\n{text}\n")
        finding = _only(check_forbidden_phrases(root))
        assert finding.file == GUIDE_PL
        assert finding.line == line_of(root, GUIDE_PL, text.split("\n", maxsplit=1)[0])


def test_polish_words_that_only_look_like_it_pass(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(
        root,
        GUIDE_PL,
        _FILES[GUIDE_PL]
        + "\nWersje do 0.2.3 włącznie zostały wydane. To nie wydanie, lecz plan.\n",
    )
    assert check_forbidden_phrases(root) == []


def test_history_and_rule_documents_are_not_searched(tmp_path: Path) -> None:
    root = build(tmp_path)
    text = (
        "The plugin is not released; before the first release; "
        "nie wydano; przed pierwszym wydaniem.\n"
    )
    put(root, "CLAUDE.md", text)
    put(root, "CHANGELOG.md", text)
    put(root, f"{PLANS_DIR}/plan-b.md", text)
    put(root, "docs/en/history.md", text)
    edit(
        root, EN_MAP, "| [Release plans]", "| [Old](history.md) | history | no |\n| [Release plans]"
    )
    assert check_forbidden_phrases(root) == []


def test_a_label_cell_is_not_a_sentence_but_a_longer_cell_is(tmp_path: Path) -> None:
    root = build(tmp_path)
    board = "docs/en/development/plan.md"
    edit(root, board, "| A | the first |", "| Not released | the first |")
    assert check_forbidden_phrases(root) == []
    edit(root, board, "| Not released | the first |", "| Is not released | the first |")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (board, line_of(root, board, "Is not released"))


def test_the_label_is_the_first_cell_of_a_body_row_of_either_board(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, BOARD, "| A | the first |", "| Not released | the first |")
    edit(root, BOARD_PL, "| A | pierwszy |", "| Niewydane | pierwszy |")
    edit(root, BOARD, "| B | the second |", "|   NOT   released  | the second |")
    assert check_forbidden_phrases(root) == []


def test_a_label_in_another_cell_of_a_board_row_is_a_sentence(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, BOARD, "| A | the first |", "| A | Not released |")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (BOARD, line_of(root, BOARD, "| A | Not released |"))
    edit(root, BOARD_PL, "| A | pierwszy |", "| A | Niewydane |")
    assert _where(check_forbidden_phrases(root)) == [
        (BOARD, line_of(root, BOARD, "| A | Not released |")),
        (BOARD_PL, line_of(root, BOARD_PL, "| A | Niewydane |")),
    ]


def test_the_label_cell_does_not_cover_a_sentence_in_the_same_row(tmp_path: Path) -> None:
    root = build(tmp_path)
    # Each match is judged by the cell that holds it, not by the line: the second cell is a
    # sentence, whatever the first cell is.
    edit(root, BOARD, "| A | the first |", "| Not released | this is not released yet |")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (BOARD, line_of(root, BOARD, "this is not released"))
    assert "not released" in finding.message
    edit(root, BOARD, "| Not released |", "| Not released | Not released |")
    assert _where(check_forbidden_phrases(root)) == [
        (BOARD, line_of(root, BOARD, "| Not released |")),
        (BOARD, line_of(root, BOARD, "| Not released |")),
    ]


def test_a_cell_that_is_more_than_the_label_is_not_the_label(tmp_path: Path) -> None:
    root = build(tmp_path)
    for first in ("Not yet released", "**Not released**", "Not released.", "Not released (1)"):
        edit(root, BOARD, "| A | the first |", f"| {first} | the first |")
        finding = _only(check_forbidden_phrases(root))
        assert (finding.file, finding.line) == (BOARD, line_of(root, BOARD, first)), first
        edit(root, BOARD, f"| {first} | the first |", "| A | the first |")


def test_a_label_cell_with_a_pipe_in_code_or_escaped_is_cut_like_a_table_cell(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    edit(root, BOARD, "| A | the first |", "| `a|b` | the first, not released |")
    finding = _only(check_forbidden_phrases(root))
    assert finding.line == line_of(root, BOARD, "`a|b`")
    edit(
        root,
        BOARD,
        "| `a|b` | the first, not released |",
        "| Not released | `a|b` is Not released \\| here |",
    )
    finding = _only(check_forbidden_phrases(root))  # the first cell is still the label
    assert finding.line == line_of(root, BOARD, "`a|b` is Not released")


def test_a_label_outside_a_body_row_of_a_board_is_a_sentence(tmp_path: Path) -> None:
    root = build(tmp_path)
    # in the header row of a board's table
    edit(root, BOARD, "| Code | What | Plan |", "| Not released | What | Plan |")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (BOARD, line_of(root, BOARD, "| Not released | What"))
    edit(root, BOARD, "| Not released | What | Plan |", "| Code | What | Plan |")
    # a line of prose that starts with the label, and a row of a line that is no table
    edit(root, BOARD, "## In work", "Not released | the first\n\n## In work")
    finding = _only(check_forbidden_phrases(root))
    assert finding.line == line_of(root, BOARD, "Not released | the first")


@pytest.mark.parametrize("label", ["Not released", "Niewydane"])
def test_a_label_cell_in_any_other_document_is_a_sentence(tmp_path: Path, label: str) -> None:
    root = build(tmp_path)
    put(root, "README.md", f"# Plugin\n\n| Version | State |\n|---|---|\n| {label} | x |\n")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == ("README.md", 5)
    put(root, "README.md", "# Plugin\n")
    put(root, GUIDE_EN, _FILES[GUIDE_EN] + f"\n| Version | State |\n|---|---|\n| {label} | x |\n")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (GUIDE_EN, line_of(root, GUIDE_EN, f"| {label} |"))


def test_the_cell_at_a_column_follows_the_cells_of_the_table() -> None:
    row = "  | one | `a|b` | c \\| d | last |"
    assert cell_at(row, row.index("one")) == (0, "one")
    assert cell_at(row, row.index("a|b")) == (1, "`a|b`")
    assert cell_at(row, row.index("b`")) == (1, "`a|b`")
    assert cell_at(row, row.index("d |")) == (2, "c \\| d")
    assert cell_at(row, row.index("last")) == (3, "last")
    assert cell_at("no table here", 3) is None
    assert cell_at("| only |", 3) == (0, "only")


def test_the_maps_are_current_documents_and_are_searched(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, PL_MAP, "# Dokumentacja", "# Dokumentacja\n\nNiewydane jeszcze.")
    finding = _only(check_forbidden_phrases(root))
    assert (finding.file, finding.line) == (PL_MAP, 3)


def test_a_finding_prints_its_file_and_line() -> None:
    assert str(Finding("a/b.md", 12, "something")) == "a/b.md:12: something"


# --- check 6: the guides in plain words (DR.16) ------------------------------------------------


def test_the_real_guides_keep_to_the_plain_limits_and_ceilings() -> None:
    _assert_none(check_guide_plain(REPO))


def test_the_plain_check_reads_the_real_guides_and_does_not_pass_for_want_of_input() -> None:
    tree = Tree(REPO)
    for lang in LANGUAGES:
        text = tree.text(f"docs/{lang}/user-guide/user-guide.md")
        blocks = plain_blocks(text)
        assert len(blocks) > 500
        ranges, missing = _section_ranges(text, PLAIN_SECTION_IDS)
        assert not missing
        assert len(ranges) == len(PLAIN_SECTION_IDS)
        for first, last in ranges:
            assert len([b for b in blocks if first <= b.line <= last]) > 10
        assert sum(plain_words(b.text) for b in blocks) > 20000


_PLAIN_WORDS = {"en": ("Word", "word"), "pl": ("Zażółć", "gęślą")}
_GUIDES = {"en": GUIDE_EN, "pl": GUIDE_PL}
_NO_ROOM = {"en": (0, 0), "pl": (0, 0)}


def _sentence(words: int, lang: str = "en") -> str:
    first, rest = _PLAIN_WORDS[lang]
    return " ".join([first] + [rest] * (words - 1)) + "."


def _paragraph(words: int, lang: str = "en") -> str:
    """``words`` words in sentences of at most 30, none over the limit."""
    parts: list[str] = []
    while words:
        parts.append(_sentence(min(30, words), lang))
        words -= min(30, words)
    return " ".join(parts)


# The made-up guide holds every passed section of the real list, so a later pass that adds an id
# breaks no test here: the tests work in the first one ("how-it-works"), the others are short.
_PLAIN_OTHER_SECTIONS = "".join(
    f'\n<a id="{anchor_id}"></a>\n\n## {number}. Passed too\n\nShort text.\n'
    for number, anchor_id in enumerate(PLAIN_SECTION_IDS[1:], 6)
)


def _plain_guide(section: str, rest: str = "Short text.") -> str:
    return (
        "# Guide\n\n## 1. Start\n\nShort text.\n\n"
        '<a id="how-it-works"></a>\n\n## 4. How it works\n\n'
        f"{section}\n\n## 5. Next\n\n{rest}\n{_PLAIN_OTHER_SECTIONS}"
    )


def _plain_root(
    root: Path, lang: str = "en", section: str = "Short text.", rest: str = "Short text."
) -> Path:
    """Both guides made up; the section and the rest go into the guide of ``lang``."""
    for other, guide in _GUIDES.items():
        put(root, guide, _plain_guide(section, rest) if other == lang else _plain_guide("Short."))
    return root


def _first_word(lang: str) -> str:
    return _PLAIN_WORDS[lang][0]


# The same words as a paragraph, a list item (with its continuation lines) or a table cell.
def _as_form(form: str, text: str) -> str:
    wrapped = textwrap.wrap(text, 50)
    if form == "paragraph":
        return "\n".join(wrapped)
    if form in ("bullet", "star", "numbered"):
        marker = {"bullet": "- ", "star": "* ", "numbered": "1. "}[form]
        return marker + "\n   ".join(wrapped)
    if form == "nested":
        return "- Short parent.\n  - " + "\n    ".join(wrapped)
    return f"| Name | Meaning |\n|---|---|\n| item | {text} |"


_FORMS = ["paragraph", "bullet", "star", "numbered", "nested", "cell"]


@pytest.mark.parametrize("form", _FORMS)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_sentence_of_40_words_in_a_passed_section_passes_and_41_fails(
    tmp_path: Path, lang: str, form: str
) -> None:
    good = _plain_root(tmp_path / "good", lang, _as_form(form, _sentence(40, lang)))
    assert check_guide_plain(good) == []
    bad = _plain_root(tmp_path / "bad", lang, _as_form(form, _sentence(41, lang)))
    finding = _only(check_guide_plain(bad))
    where = line_of(bad, _GUIDES[lang], _first_word(lang))
    assert (finding.file, finding.line) == (_GUIDES[lang], where)
    assert "41 words" in finding.message
    assert _first_word(lang) in finding.message


@pytest.mark.parametrize("form", _FORMS)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_block_of_150_words_in_a_passed_section_passes_and_151_fails(
    tmp_path: Path, lang: str, form: str
) -> None:
    good = _plain_root(tmp_path / "good", lang, _as_form(form, _paragraph(150, lang)))
    assert check_guide_plain(good) == []
    bad = _plain_root(tmp_path / "bad", lang, _as_form(form, _paragraph(151, lang)))
    finding = _only(check_guide_plain(bad))
    assert (finding.file, finding.line) == (
        _GUIDES[lang],
        line_of(bad, _GUIDES[lang], _first_word(lang)),
    )
    assert "block of 151 words" in finding.message


def test_a_nested_item_is_a_block_of_its_own_not_part_of_its_parent(tmp_path: Path) -> None:
    both = f"- {_paragraph(100)}\n  - {_paragraph(100)}\n- {_paragraph(100)}"
    assert check_guide_plain(_plain_root(tmp_path / "a", section=both)) == []
    # the parent's own words and its continuation lines are counted, the child's are not
    parent = f"- {_paragraph(151)}\n  - Short child."
    finding = _only(check_guide_plain(_plain_root(tmp_path / "b", section=parent)))
    assert "block of 151 words" in finding.message
    # a table's cells are blocks of their own, not one block of the row
    row = f"| a | {_paragraph(100)} | {_paragraph(100)} |"
    table = f"| H | I | J |\n|---|---|---|\n{row}"
    assert check_guide_plain(_plain_root(tmp_path / "c", section=table)) == []


@pytest.mark.parametrize(
    ("between", "joined"),
    [
        ("", True),
        ("\n", False),
        ("### 4.1 A heading of a subsection\n", False),
        ('<a id="somewhere"></a>\n', False),
        ("![a picture](picture.png)\n", False),
    ],
    ids=["follow-one-another", "blank-line", "heading", "anchor-line", "picture-line"],
)
def test_lines_that_follow_one_another_are_one_paragraph_and_the_left_out_lines_end_it(
    tmp_path: Path, between: str, joined: bool
) -> None:
    section = f"{_paragraph(100)}\n{between}{_paragraph(100)}"
    findings = check_guide_plain(_plain_root(tmp_path, section=section))
    if joined:
        assert "block of 200 words" in _only(findings).message
    else:
        assert findings == []


def test_what_is_left_out_of_a_block_is_not_counted(tmp_path: Path) -> None:
    long_text = _paragraph(200)
    section = "\n".join(
        [
            f"### {long_text}",
            "",
            "```text",
            long_text,
            "",
            f"- {long_text}",
            "```",
            f'<a id="x" title="{long_text}"></a>',
            f"![{long_text}](picture.png)",
            "| A | B |",
            "|:---|---:|",
        ]
    )
    assert check_guide_plain(_plain_root(tmp_path / "a", section=section)) == []
    # the same text outside the fence and the heading is counted
    assert (
        "block of 200 words"
        in _only(check_guide_plain(_plain_root(tmp_path / "b", section=long_text))).message
    )


def test_the_blocks_of_a_text_are_the_paragraphs_items_and_cells_with_their_first_lines() -> None:
    text = "\n".join(
        [
            "# Title",
            "",
            "First line of a paragraph",
            "and its second line.",
            "",
            "```text",
            "code in a fence",
            "- not an item",
            "```",
            "- first item",
            "  continued here",
            "  - nested item",
            "* star item",
            "1. numbered item",
            '<a id="x"></a>',
            "![alt text](x.png)",
            "| A | B |",
            "|---|:---:|",
            "| one | two `a|b` |",
            "Last words.",
        ]
    )
    assert plain_blocks(text) == [
        PlainBlock(3, "First line of a paragraph and its second line."),
        PlainBlock(10, "first item continued here"),
        PlainBlock(12, "nested item"),
        PlainBlock(13, "star item"),
        PlainBlock(14, "numbered item"),
        PlainBlock(17, "A"),
        PlainBlock(17, "B"),
        PlainBlock(19, "one"),
        PlainBlock(19, "two `a|b`"),
        PlainBlock(20, "Last words."),
    ]


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("one two three", 3),
        ("a well-known don't room's", 4),
        ("it is 3.5 or 1,5 or 10", 7),
        ("the room\N{RIGHT SINGLE QUOTATION MARK}s heat", 3),
        ("zażółć gęślą jaźń", 3),
        ("a `many words in code. Even a stop.` b", 3),
        ("see [the guide](docs/en/user-guide/user-guide.md#how-it-works) now", 4),
        ("an ![alt text](pictures/some-long-name.png) here", 4),
        ("", 0),
        ("... --- !!!", 0),
    ],
)
def test_words_are_runs_of_letters_and_numbers_with_code_as_one_and_addresses_as_none(
    text: str, words: int
) -> None:
    assert plain_words(text) == words


def test_inline_code_is_one_word_and_a_links_address_is_none_in_a_sentence(
    tmp_path: Path,
) -> None:
    code = "`" + " ".join(["inside"] * 50) + "`"
    link = "[some link text](https://example.org/a/long/address/with/many-words.html)"
    for name, fill in (("code", code), ("link", link)):
        counted = 1 if name == "code" else 3
        good = _plain_root(
            tmp_path / f"{name}-good", section=f"{_sentence(40 - counted)[:-1]} {fill}."
        )
        assert check_guide_plain(good) == []
        bad = _plain_root(
            tmp_path / f"{name}-bad", section=f"{_sentence(41 - counted)[:-1]} {fill}."
        )
        assert "41 words" in _only(check_guide_plain(bad)).message


_SPLITS = [
    "Łódź is far.",
    "Ślub is soon.",
    "Żaba sits.",
    "Źle done.",
    "Ćma flies.",
    "Ósmy room.",
    '"Quoted" words.',
    "„Cytat” here.",
    "*Bold* words.",
    "`code` words.",
    "[Link](x.md) words.",
    "(Aside) words.",
    "Next words.",
]


@pytest.mark.parametrize("terminator", [".", "!", "?"])
@pytest.mark.parametrize("second", _SPLITS)
def test_a_sentence_ends_before_a_capital_a_quote_or_an_opening_mark(
    terminator: str, second: str
) -> None:
    sentences = plain_sentences(f"It is cold{terminator} {second}")
    assert len(sentences) == 2, sentences
    assert sentences[0] == f"It is cold{terminator}"


@pytest.mark.parametrize(
    "text",
    [
        "It is cold. next words.",
        "It is cold. 5 more words.",
        "It is cold - Next words.",
        "It is cold: Next words.",
        "It is cold; Next words.",
        "It is cold – Next words.",
        "It is cold.Next words.",
        "Version 3.5 Next words.",
        "It is `cold. Next` words.",
        "It is cold, Next words.",
    ],
)
def test_a_sentence_does_not_end_at_a_dash_a_colon_a_lower_case_word_or_code(text: str) -> None:
    assert len(plain_sentences(text)) == 1


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize(
    "abbr", sorted(set(_PLAIN_ABBREVIATIONS["en"] + _PLAIN_ABBREVIATIONS["pl"]))
)
def test_an_abbreviation_of_the_language_does_not_end_a_sentence(lang: str, abbr: str) -> None:
    text = f"It is cold, {abbr}. Next words."
    known = abbr in _PLAIN_ABBREVIATIONS[lang]
    assert len(plain_sentences(text, lang)) == (1 if known else 2)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_abbreviations_hold_in_a_passed_section_where_a_stop_would_make_two_sentences(
    tmp_path: Path, lang: str
) -> None:
    for abbr in _PLAIN_ABBREVIATIONS[lang]:
        one = f"{_sentence(25, lang)[:-1]} {abbr}. Next {' '.join(['word'] * 24)}."
        root = _plain_root(tmp_path / abbr.replace(".", "-") / "one", lang, one)
        finding = _only(check_guide_plain(root))
        assert f"sentence of {plain_words(one)} words" in finding.message
        two = f"{_sentence(25, lang)} Next {' '.join(['word'] * 24)}."
        stop = _plain_root(tmp_path / abbr.replace(".", "-") / "two", lang, two)
        assert check_guide_plain(stop) == []


def test_a_word_that_only_ends_like_an_abbreviation_ends_a_sentence() -> None:
    assert len(plain_sentences("It is the admin. Next words.")) == 2
    assert len(plain_sentences("It is the unitp. Next words.", "pl")) == 2


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_sentence_ends_before_a_polish_capital_in_a_polish_section(
    tmp_path: Path, lang: str
) -> None:
    section = f"{_sentence(30, lang)} Łódź {' '.join(['gęślą'] * 29)}."
    assert check_guide_plain(_plain_root(tmp_path, lang, section)) == []


def test_a_long_sentence_of_the_rest_passes_up_to_the_ceiling_and_fails_above_it(
    tmp_path: Path,
) -> None:
    rest = f"{_sentence(41)}\n\nShort text.\n\n- {_sentence(60)}"
    root = _plain_root(tmp_path, rest=rest)
    at = check_guide_plain(root, ceilings={"en": (2, 0), "pl": (0, 0)})
    assert at == []
    over = check_guide_plain(root, ceilings={"en": (1, 0), "pl": (0, 0)})
    finding = _only(over)
    assert (finding.file, finding.line) == (GUIDE_EN, 1)
    assert "2 sentences over 40 words" in finding.message
    assert "ceiling is 1" in finding.message
    # every offender of the rest, with its line and its words
    assert f"line {line_of(root, GUIDE_EN, 'Word word')}: sentence of 41 words" in finding.message
    assert f"line {line_of(root, GUIDE_EN, '- Word')}: sentence of 60 words" in finding.message
    # a count below its ceiling passes
    assert check_guide_plain(root, ceilings={"en": (9, 9), "pl": (0, 0)}) == []


def test_a_long_block_of_the_rest_passes_up_to_the_ceiling_and_fails_above_it(
    tmp_path: Path,
) -> None:
    root = _plain_root(tmp_path, rest=_paragraph(151))
    assert check_guide_plain(root, ceilings={"en": (0, 1), "pl": (0, 0)}) == []
    finding = _only(check_guide_plain(root, ceilings=_NO_ROOM))
    assert "1 blocks over 150 words" in finding.message
    assert "ceiling is 0" in finding.message
    assert "block of 151 words" in finding.message


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_language_is_held_to_its_own_ceiling(tmp_path: Path, lang: str) -> None:
    root = _plain_root(tmp_path, lang, rest=_sentence(41, lang))
    other = "pl" if lang == "en" else "en"
    ceilings = {lang: (0, 0), other: (5, 5)}
    assert _where(check_guide_plain(root, ceilings=ceilings)) == [(_GUIDES[lang], 1)]
    assert check_guide_plain(root, ceilings={lang: (1, 0), other: (0, 0)}) == []


def test_the_rest_of_the_guide_is_before_the_passed_section_and_after_it(tmp_path: Path) -> None:
    root = _plain_root(tmp_path, rest=_sentence(41))
    edit(root, GUIDE_EN, "## 1. Start\n\nShort text.", f"## 1. Start\n\n{_sentence(42)}")
    finding = _only(check_guide_plain(root, ceilings={"en": (1, 0), "pl": (0, 0)}))
    assert "2 sentences over 40 words" in finding.message
    assert "sentence of 42 words" in finding.message
    assert "sentence of 41 words" in finding.message


def test_the_offenders_of_a_passed_section_are_not_counted_against_the_ceiling(
    tmp_path: Path,
) -> None:
    root = _plain_root(tmp_path, section=_sentence(41))
    finding = _only(check_guide_plain(root, ceilings=_NO_ROOM))
    assert "sentence of 41 words" in finding.message
    assert "ceiling" not in finding.message


def test_a_passed_section_ends_at_the_next_level_two_heading_and_holds_its_subsections(
    tmp_path: Path,
) -> None:
    root = _plain_root(tmp_path, section=f"### 4.1 Part\n\n{_sentence(41)}", rest=_sentence(41))
    room = {"en": (1, 0), "pl": (1, 0)}
    finding = _only(check_guide_plain(root, ceilings=room))
    assert finding.line == line_of(root, GUIDE_EN, "### 4.1 Part") + 2
    # the same sentence under "## 5. Next" is the rest's, and passes below the ceiling
    alone = _plain_root(tmp_path / "b", rest=_sentence(41))
    assert check_guide_plain(alone, ceilings=room) == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_passed_id_the_guide_lacks_fails_at_the_guide(tmp_path: Path, lang: str) -> None:
    root = _plain_root(tmp_path)
    edit(root, _GUIDES[lang], '<a id="how-it-works"></a>\n\n', "")
    finding = _only(check_guide_plain(root))
    assert (finding.file, finding.line) == (_GUIDES[lang], 1)
    assert "how-it-works" in finding.message


def test_an_id_in_the_list_that_neither_guide_has_fails_in_both(tmp_path: Path) -> None:
    root = _plain_root(tmp_path)
    findings = check_guide_plain(root, passed=("how-it-works", "no-such-section"))
    assert _where(findings) == [(GUIDE_EN, 1), (GUIDE_PL, 1)]
    assert all("no-such-section" in f.message for f in findings)


def test_an_id_in_a_code_fence_or_with_no_heading_after_it_is_not_a_passed_section(
    tmp_path: Path,
) -> None:
    root = _plain_root(tmp_path, section=_sentence(41))
    edit(root, GUIDE_EN, '<a id="how-it-works"></a>\n', '```\n<a id="how-it-works"></a>\n```')
    assert "how-it-works" in _only(check_guide_plain(root)).message
    root2 = _plain_root(tmp_path / "second")
    edit(root2, GUIDE_PL, "## 4. How it works", "### 4. How it works")
    edit(root2, GUIDE_PL, "## 5. Next", "### 5. Next")
    edit(root2, GUIDE_PL, _PLAIN_OTHER_SECTIONS, "")  # no level-2 heading is left after the id
    finding = _only(check_guide_plain(root2, passed=("how-it-works",)))
    assert (finding.file, finding.line) == (GUIDE_PL, 1)
    assert "how-it-works" in finding.message


def test_a_missing_guide_fails_and_the_other_language_is_still_read(tmp_path: Path) -> None:
    root = _plain_root(tmp_path, section=_sentence(41))
    (root / GUIDE_PL).unlink()
    findings = check_guide_plain(root)
    assert _where(findings) == [(GUIDE_EN, line_of(root, GUIDE_EN, "Word word")), (GUIDE_PL, 1)]
    (root / GUIDE_EN).unlink()
    assert _where(check_guide_plain(root)) == [(GUIDE_EN, 1), (GUIDE_PL, 1)]
