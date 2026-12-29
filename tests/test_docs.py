"""The documents' guards (``CONTRIBUTING.md``, Checks).

Plain file reads, no Home Assistant, a few seconds long. Every check is a function that takes a
root folder and returns findings (file, line, message), so the same check runs on the real
repository and on made-up document trees that hold the fault it looks for.

The checks (numbered; 3, 4 and 6 are not used here):

1. every internal link and anchor of every tracked Markdown file resolves: Markdown links and
   pictures, the ``src`` and ``href`` of ``<img>`` and ``<a>``, and the full GitHub addresses of
   the repository's own files (``blob``, ``tree``, raw);
2. every current document has its Polish twin, with the same headings by count, level and number,
   and every Polish one its English twin: the files of ``docs/<language>/`` outside
   ``development/`` pair by their path, and ``README.md`` with ``README.pl.md``;
5. no current document says "before the first release" or "not released", nor the Polish for
   each;
7. the plugin's old name (before its rename) does not come back in any tracked file, not a
   document only, nor in a file's name: here, so that a change of documents alone is checked too;
8. no document a user reads (the README pair, the user guide) measures the call in per cent ("from
   100 %") or in points, or speaks of votes: the boiler starts from watts or from a shortfall.
"""

from __future__ import annotations

import posixpath
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO = Path(__file__).resolve().parents[1]

LANGUAGES = ("en", "pl")

# Links that leave a tracked file pointing at what the repository does not hold, each with its
# reason: (the file that links, the path it links, resolved from the repository's root). None
# here: every link of every document leads somewhere in the repository.
LINK_ALLOW_LIST: Mapping[tuple[str, str], str] = {}

# Documents outside docs/ that are current too. CLAUDE.md and the changelog are not among them.
# CONTRIBUTING.md is English only.
TOP_LEVEL_CURRENT = ("README.md", "README.pl.md", "CONTRIBUTING.md")

# The folder of a language where history lives (the plans): not current, with no twin.
HISTORY_FOLDER = "development"

# What a current document must not say, per language.
_FORBIDDEN: tuple[tuple[str, str], ...] = (
    ("en", r"before\s+the\s+first\s+release"),
    # "not released", "not yet released", "has not been released", "was not yet been released",
    # "isn't released": `not` (or `n't`), then `yet` and `been` in any order, then `released`.
    ("en", r"(?:\bnot|n['’]t)\s+(?:(?:yet|been)\s+){0,2}released\b"),  # noqa: RUF001
    # "there is no release yet", "no releases so far".
    ("en", r"\bno\s+releases?\s+(?:yet|so\s+far)\b"),
    ("pl", r"przed\s+pierwszym\s+wydaniem"),
    # "wydania jeszcze nie ma", "nie ma jeszcze wydania", "jeszcze nie ma wydań".
    ("pl", r"\bwyda(?:nia|ń)\s+(?:jeszcze\s+nie\s+ma|nie\s+ma\s+jeszcze)\b"),
    ("pl", r"\b(?:nie\s+ma\s+jeszcze|jeszcze\s+nie\s+ma)(?:\s+\w+)?\s+wyda(?:nia|ń)\b"),
    # "nie wyszła", "jeszcze nie wyszło", "nie wyszedł" (the version): not "nie wyszły osobno"
    # (the plural, "did not come out apart").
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

REPO_SLUG = "Shadow-230/vtherm-zone-boiler-demand"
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


def twin_pairs(tree: Tree) -> list[tuple[str, str]]:
    """The (English, Polish) paths of every pair that has at least one side: the README pair, and
    each current document of ``docs/<language>/`` with the same path under the other language."""
    pairs: list[tuple[str, str]] = []
    if "README.md" in tree.file_set or "README.pl.md" in tree.file_set:
        pairs.append(("README.md", "README.pl.md"))
    for doc in current_documents(tree):
        if doc.startswith("docs/en/"):
            pairs.append((doc, "docs/pl/" + doc[len("docs/en/") :]))
        elif doc.startswith("docs/pl/"):
            pairs.append(("docs/en/" + doc[len("docs/pl/") :], doc))
    return sorted(set(pairs), key=lambda pair: (pair != ("README.md", "README.pl.md"), pair))


def check_twins(root: Path) -> list[Finding]:
    tree = Tree(root)
    findings: list[Finding] = []
    for en_path, pl_path in twin_pairs(tree):
        if not tree.exists(en_path):
            findings.append(
                Finding(
                    pl_path,
                    1,
                    f"the current document {pl_path} has no English twin at {en_path}",
                )
            )
            continue
        if not tree.exists(pl_path):
            findings.append(
                Finding(
                    en_path,
                    1,
                    f"the current document {en_path} has no Polish twin at {pl_path}",
                )
            )
            continue
        findings.extend(_compare_headings(en_path, tree.text(en_path), pl_path, tree.text(pl_path)))
    return findings


# ---------------------------------------------------------------------------------------------
# Check 5: what a current document must not say
# ---------------------------------------------------------------------------------------------

_CURRENT_UNDER_DOCS = re.compile(
    rf"docs/(?:{'|'.join(LANGUAGES)})/(?!{HISTORY_FOLDER}/)(?:[^/]+/)*[^/]+\.md"
)


def current_documents(tree: Tree) -> list[str]:
    """Every Markdown file of ``docs/<language>/`` (any depth) outside ``development/``, and the
    top-level documents of ``TOP_LEVEL_CURRENT``; only files the tree holds. This repository has
    no map that says which documents are current: where a file lies says it."""
    docs = {f for f in tree.files if _CURRENT_UNDER_DOCS.fullmatch(f)}
    docs.update(f for f in TOP_LEVEL_CURRENT if f in tree.file_set)
    return sorted(docs)


def check_forbidden_phrases(root: Path) -> list[Finding]:
    """No current document says "before the first release" or "not (yet) released", nor the
    Polish."""
    tree = Tree(root)
    findings: list[Finding] = []
    for doc in current_documents(tree):
        text = tree.text(doc)
        for _lang, phrase in _FORBIDDEN:
            for m in re.finditer(phrase, text, re.IGNORECASE):
                number = _line_of(text, m.start())
                said = " ".join(m.group(0).split())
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
# Check 8: the call is not measured in per cent, points or votes
# ---------------------------------------------------------------------------------------------

# A request may be 100 %, and a setting may go "to 100 %"; the boiler starts from neither.
_NOT_THE_MEASURE: tuple[tuple[str, str], ...] = (
    ("en", r"\bfrom\s+100\s*%"),
    ("en", r"\bvotes?\b"),
    ("en", r"\b\d+\s+points?\b"),
    ("en", r"\bin\s+points\b"),
    ("pl", r"\bod\s+100\s*%"),
    ("pl", r"\bgłos(?:y|ów|u|em|ami|ach)?\b"),
    ("pl", r"\b\d+\s+punkt(?:y|ów|u)?\b"),
    ("pl", r"\bw\s+punktach\b"),
)
# The technical documents tell what earlier builds stored and how the old rule was tried.
_FOR_USERS = re.compile(
    rf"README(?:\.pl)?\.md|docs/(?:{'|'.join(LANGUAGES)})/user-guide(?:/.+)?\.md"
)


def check_measure_words(root: Path) -> list[Finding]:
    """No document a user reads says that the call starts "from 100 %", or counts points or votes,
    in either language; code is not read."""
    tree = Tree(root)
    findings: list[Finding] = []
    for doc in filter(_FOR_USERS.fullmatch, current_documents(tree)):
        text = mask_code(tree.text(doc))
        for _lang, phrase in _NOT_THE_MEASURE:
            for m in re.finditer(phrase, text, re.IGNORECASE):
                said = " ".join(m.group(0).split())
                findings.append(
                    Finding(
                        doc,
                        _line_of(text, m.start()),
                        f"a document for users says '{said}': the call is in watts or a shortfall",
                        said.lower(),
                    )
                )
    return findings


# ---------------------------------------------------------------------------------------------
# The checks on the real repository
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


def test_no_current_document_says_it_is_not_released() -> None:
    findings = check_forbidden_phrases(REPO)
    _assert_none(findings)
    tree = Tree(REPO)
    _assert_known_gaps_are_real(findings, set(current_documents(tree)))


def test_no_document_for_users_measures_the_call_in_per_cent_points_or_votes() -> None:
    _assert_none(check_measure_words(REPO))
    read = [doc for doc in current_documents(Tree(REPO)) if _FOR_USERS.fullmatch(doc)]
    assert set(read) >= {"README.md", "README.pl.md", *GUIDES}


def test_the_checks_read_the_real_repository_and_do_not_pass_for_want_of_input() -> None:
    tree = Tree(REPO)
    markdown = tree.markdown()
    assert len(markdown) >= 6
    assert sum(len(link_targets(tree.text(f))) for f in markdown) >= 10
    current = current_documents(tree)
    for expected in (
        "README.md",
        "README.pl.md",
        "CONTRIBUTING.md",
        "docs/en/user-guide/user-guide.md",
        "docs/pl/user-guide/user-guide.md",
    ):
        assert expected in current, expected
    # history, the rules and the changelog are not current documents
    assert not [
        f for f in current if f.startswith(("docs/en/development/", "docs/pl/development/"))
    ]
    assert "CLAUDE.md" not in current
    assert "CHANGELOG.md" not in current
    # the pairs the twins check compares are really there, on both sides
    pairs = twin_pairs(tree)
    assert ("README.md", "README.pl.md") in pairs
    assert ("docs/en/user-guide/user-guide.md", "docs/pl/user-guide/user-guide.md") in pairs
    for en_path, pl_path in pairs:
        assert en_path in tree.file_set, en_path
        assert pl_path in tree.file_set, pl_path
        assert headings(tree.text(en_path)), en_path


def test_the_allow_list_is_empty() -> None:
    assert not LINK_ALLOW_LIST


# ---------------------------------------------------------------------------------------------
# Each check on a made-up tree that holds the fault it looks for
# ---------------------------------------------------------------------------------------------

GUIDE_EN = "docs/en/user-guide.md"
GUIDE_PL = "docs/pl/user-guide.md"
SETUP_EN = "docs/en/topics/setup.md"
SETUP_PL = "docs/pl/topics/setup.md"
PLANS = "docs/en/development/plans"
PLAN_A = f"{PLANS}/plan-a.md"

_FILES: dict[str, str] = {
    GUIDE_EN: """# User guide

## 1. Start

See [the alarms](#7-alarms) and [the plan](development/plans/plan-a.md).

## 4. How it works

Each room asks for heat. The boiler answers.

<a id="alarms-and-repair-issues"></a>

## 7. Alarms

| Alarm | Meaning |
|---|---|
| Water pressure low | too low |

## 9. Entities

| Entity | What it shows |
|---|---|
| Diagnosis | a verdict |
""",
    GUIDE_PL: """# Przewodnik

## 1. Start

Zobacz [alarmy](#7-alarmy) i [plan](../en/development/plans/plan-a.md).

## 4. Jak to działa

Każdy pokój prosi o ciepło. Kocioł odpowiada.

<a id="alarms-and-repair-issues"></a>

## 7. Alarmy

| Alarm | Znaczenie |
|---|---|
| Niskie ciśnienie wody | za niskie |

## 9. Encje

| Encja | Co pokazuje |
|---|---|
| Diagnoza | werdykt |
""",
    SETUP_EN: "# Setup\n\n## Steps\n\nText.\n",
    SETUP_PL: "# Instalacja\n\n## Kroki\n\nTekst.\n",
    # History: only English, never paired, never searched for the forbidden phrases.
    PLAN_A: "# Plan A\n\n## In work\n\nText.\n",
    f"{PLANS}/plan-b.md": "# Plan B\n",
}

_ALL_CHECKS = [
    check_links,
    check_twins,
    check_forbidden_phrases,
    check_measure_words,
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
        "[plans](development/plans/) [no](nothing/)\n\n## 7. Alarms",
    )
    finding = _only(check_links(root))
    assert "nothing/" in finding.message


def test_an_anchor_to_no_heading_fails_in_the_same_file_and_in_another(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(
        root,
        GUIDE_EN,
        "## 7. Alarms",
        "[a](#no-such) [b](development/plans/plan-a.md#no-such-either) "
        "[c](development/plans/plan-a.md#in-work)\n\n## 7. Alarms",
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
        '[good]: development/plans/plan-a.md\n[ref]: gone.md "Title"\n\n## 7. Alarms',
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


def test_no_link_is_excused_by_an_allow_list(tmp_path: Path) -> None:
    """The allow list is empty: a link to a file the repository does not hold fails wherever it
    stands, CLAUDE.md included, in a relative form and as a full GitHub address."""
    assert not LINK_ALLOW_LIST
    root = build(tmp_path)
    put(root, "CLAUDE.md", "# Rules\n\n[private](private-notes.md)\n")
    finding = _only(check_links(root))
    assert (finding.file, finding.line) == ("CLAUDE.md", 3)
    assert "private-notes.md" in finding.message
    put(root, "CLAUDE.md", f"# Rules\n\n[private]({_HOME}/blob/main/private-notes.md)\n")
    assert _where(check_links(root)) == [("CLAUDE.md", 3)]


def test_a_link_out_of_the_repository_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 7. Alarms", "[up](../../../outside.md)\n\n## 7. Alarms")
    assert "leaves the repository" in _only(check_links(root)).message


def test_a_link_to_a_file_only_this_machine_holds_fails_in_a_git_tree(tmp_path: Path) -> None:
    root = build(tmp_path)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    put(root, "untracked.md", "# Only here\n")
    edit(root, GUIDE_EN, "## 7. Alarms", "[u](../../untracked.md)\n\n## 7. Alarms")
    subprocess.run(["git", "-C", str(root), "add", GUIDE_EN], check=True)
    assert "untracked.md" in _only(check_links(root)).message


def _readme(root: Path, *lines: str) -> int:
    """Write README.md with the lines one per line after a title; the line of the first one."""
    put(root, "README.md", "# Plugin\n\n" + "\n".join(lines) + "\n")
    return 3


_HOME = "https://github.com/Shadow-230/vtherm-zone-boiler-demand"
_RAW = "https://raw.githubusercontent.com/Shadow-230/vtherm-zone-boiler-demand"


def test_full_github_addresses_of_the_repositorys_own_files_that_exist_pass(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, "assets/logo.png", "not a picture")
    _readme(
        root,
        f"[a]({_HOME}/blob/main/docs/en/user-guide.md)",
        f"[b]({_HOME}/blob/qas/docs/en/user-guide.md#7-alarms)",
        f"[c]({_HOME}/blob/main/docs/en/user-guide.md#alarms-and-repair-issues)",
        f"[d]({_HOME}/tree/main/docs/en/development) [e]({_HOME}/tree/main/docs/en/)",
        f"[f]({_HOME}/tree/main/docs/en/user-guide.md)",
        f'<img src="{_RAW}/main/assets/logo.png" width="40">',
        f"[g]({_HOME}/blob/main/docs/en/user-guide.md?plain=1#7-alarms)",
        f"[h]({_HOME}/blob/main/docs/pl/user-guide.md#7-alarmy)",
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
        "[ok](docs/en/user-guide.md)",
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
        f"[ok]({_HOME}/blob/main/docs/en/user-guide.md#7-alarms)",
        f"[bad]({_HOME}/blob/main/docs/en/user-guide.md#no-such-heading)",
        f"[bad2]({_HOME}/blob/main/docs/pl/user-guide.md#7-alarms)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + 1), ("README.md", first + 2)]
    assert "#no-such-heading" in findings[0].message
    assert "#7-alarms" in findings[1].message
    assert "docs/pl/user-guide.md" in findings[1].message


def test_a_blob_address_of_a_folder_or_with_no_path_fails(tmp_path: Path) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        f"[folder]({_HOME}/blob/main/docs/en/development)",
        f"[nothing]({_HOME}/blob/main)",
        f"[nothing2]({_HOME}/blob/main/)",
        f"[rawfolder]({_RAW}/main/docs/en/development)",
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


def test_a_github_address_of_another_repository_with_the_same_owner_is_not_followed(
    tmp_path: Path,
) -> None:
    """Mixed-up: the address of another repository's file is that repository's business, not a
    file here; and a look-alike host is no GitHub."""
    root = build(tmp_path)
    _readme(
        root,
        "[a](https://github.com/Shadow-230/another-repository/blob/main/docs/gone.md)",
        "[b](https://github.com.example.invalid/Shadow-230/vtherm-zone-boiler-demand/blob/main/x.md)",
    )
    assert check_links(root) == []


def test_a_colon_after_a_file_name_is_not_a_scheme(tmp_path: Path) -> None:
    root = build(tmp_path)
    first = _readme(
        root,
        "[ok](docs/en/user-guide.md)",
        "[a](docs/en/user-guide.md:12)",
        "[b](technical.md:12)",
        "[c](tel:0123)",
        "[d](HTTPS://example.invalid/x) [e](MAILTO:someone@example.invalid)",
    )
    findings = check_links(root)
    assert _where(findings) == [("README.md", first + n) for n in (1, 2, 3)]
    assert "user-guide.md:12" in findings[0].message
    assert "technical.md:12" in findings[1].message


def test_a_picture_inside_a_link_is_checked_as_well_as_the_link(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "assets/logo.png", "not a picture")
    first = _readme(
        root,
        "[![ok](assets/logo.png)](docs/en/user-guide.md)",
        "[![bad picture](assets/gone.png)](docs/en/user-guide.md)",
        "[![ok picture](assets/logo.png)](docs/en/gone.md)",
        "[![both bad](assets/gone.png)](docs/en/gone.md) [![ok](assets/logo.png)](README.md)",
        "[<img src='assets/gone.png'>](docs/en/user-guide.md)",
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
        '<img src="assets/logo.png" width="10"> <a href="docs/en/user-guide.md">ok</a>',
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


def test_a_current_document_with_no_twin_fails_at_that_document(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/extra.md", "# Extra\n")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == ("docs/en/extra.md", 1)
    assert "docs/pl/extra.md" in finding.message
    assert "Polish" in finding.message


def test_a_polish_document_with_no_english_twin_fails_at_that_document(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/pl/dodatek.md", "# Dodatek\n")
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == ("docs/pl/dodatek.md", 1)
    assert "docs/en/dodatek.md" in finding.message
    assert "English" in finding.message


def test_a_twin_is_paired_at_any_depth_by_its_whole_path(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / SETUP_PL).unlink()
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == (SETUP_EN, 1)
    assert SETUP_PL in finding.message
    # the same file name in another folder of the other language is not its twin
    put(root, "docs/pl/setup.md", "# Instalacja\n\n## Kroki\n\nTekst.\n")
    findings = check_twins(root)
    assert set(_where(findings)) == {("docs/pl/setup.md", 1), (SETUP_EN, 1)}
    assert len(findings) == 2
    assert "docs/en/setup.md" in next(f for f in findings if f.file == "docs/pl/setup.md").message


def test_a_twin_whose_name_differs_only_in_case_is_no_twin(tmp_path: Path) -> None:
    root = build(tmp_path)
    (root / GUIDE_PL).unlink()
    put(root, "docs/pl/User-Guide.md", _FILES[GUIDE_PL])
    # a case-insensitive disk still lists two names, so the pair is told apart by its name
    findings = check_twins(root)
    assert findings
    assert {f.file for f in findings} <= {GUIDE_EN, "docs/pl/User-Guide.md"}
    assert any("no Polish twin" in f.message for f in findings)


def test_the_development_folders_need_no_twin_either_way(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/development/notes/deep.md", "# Deep\n")
    put(root, "docs/pl/development/tylko-po-polsku.md", "# Tylko\n")
    put(root, "docs/pl/development/plans/plan-a.md", "# Plan A po polsku\n\n## Inny\n")
    assert check_twins(root) == []


def test_only_markdown_files_are_documents_to_pair(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/diagram.svg", "<svg></svg>")
    put(root, "docs/en/notes.txt", "notes")
    put(root, "docs/images/banner.md", "# Not a document of a language\n")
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


def test_two_headings_swapped_in_the_twin_fail(tmp_path: Path) -> None:
    """Out of order: the same headings in another order are not the same document."""
    root = build(tmp_path)
    text = _FILES[GUIDE_PL]
    swapped = text.replace("## 4. Jak to działa", "## @@").replace(
        "## 1. Start", "## 4. Jak to działa"
    )
    swapped = swapped.replace("## @@", "## 1. Start")
    put(root, GUIDE_PL, swapped)
    findings = check_twins(root)
    assert findings
    assert {f.file for f in findings} == {GUIDE_EN, GUIDE_PL}


def test_a_twin_that_holds_another_documents_headings_fails(tmp_path: Path) -> None:
    """Mixed-up: the Polish guide replaced by the Polish setup page."""
    root = build(tmp_path)
    put(root, GUIDE_PL, _FILES[SETUP_PL])
    findings = check_twins(root)
    assert findings
    assert GUIDE_EN in {f.file for f in findings}


def test_an_empty_twin_fails_at_every_english_heading(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, GUIDE_PL, "")
    findings = check_twins(root)
    assert [f.file for f in findings] == [GUIDE_EN] * 5
    assert [f.line for f in findings] == sorted(f.line for f in findings)


def test_a_heading_inside_a_code_fence_is_not_counted(tmp_path: Path) -> None:
    root = build(tmp_path)
    edit(root, GUIDE_EN, "## 9. Entities", "```\n# a comment\n```\n\n## 9. Entities")
    assert check_twins(root) == []


def test_no_documents_at_all_pass_nothing_to_compare(tmp_path: Path) -> None:
    """An empty root has no pair to compare: no finding, and no crash (the real repository's
    own test asserts that its pairs exist, so a check never passes for want of input there)."""
    assert check_twins(tmp_path) == []
    assert check_links(tmp_path) == []
    assert check_forbidden_phrases(tmp_path) == []
    assert current_documents(Tree(tmp_path)) == []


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


def test_a_polish_readme_with_no_english_one_fails_at_its_first_line(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.pl.md", _README_PL)
    finding = _only(check_twins(root))
    assert (finding.file, finding.line) == ("README.pl.md", 1)
    assert "README.md" in finding.message


def test_contributing_has_no_polish_twin_and_needs_none(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "CONTRIBUTING.md", "# Contributing\n\n## Branches\n")
    assert check_twins(root) == []


def test_a_heading_inside_a_readmes_code_fence_is_not_counted(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN + "\n```\n# a comment\n```\n")
    put(root, "README.pl.md", _README_PL)
    assert check_twins(root) == []


def test_the_pairs_are_listed_the_readmes_first_then_by_path(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "README.md", _README_EN)
    put(root, "README.pl.md", _README_PL)
    put(root, "docs/pl/dodatek.md", "# Dodatek\n")
    assert twin_pairs(Tree(root)) == [
        ("README.md", "README.pl.md"),
        ("docs/en/dodatek.md", "docs/pl/dodatek.md"),
        (SETUP_EN, SETUP_PL),
        (GUIDE_EN, GUIDE_PL),
    ]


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
        ("There is no release yet.", "no release yet"),
        ("There are no releases\nso far.", "no releases so far"),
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
        "While the page lists no release, there is nothing to install.",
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
        "Wydania jeszcze nie ma.",
        "Wydania nie ma jeszcze.",
        "Nie ma jeszcze żadnego wydania.",
        "Jeszcze nie ma\nwydania.",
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
        "Dopóki na stronie nie ma wydania, nie ma czego instalować.",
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
    put(root, f"{PLANS}/plan-b.md", text)
    put(root, "docs/en/development/notes/deep.md", text)
    put(root, "docs/pl/development/plan.md", text)
    put(root, "docs/images/notes.md", text)
    assert check_forbidden_phrases(root) == []


def test_every_other_document_is_searched_wherever_it_lies(tmp_path: Path) -> None:
    """The files of ``docs/<language>/`` at any depth, the READMEs and CONTRIBUTING.md are
    current; the other language folder too."""
    said = "The plugin is not released yet.\n"
    for doc in (
        SETUP_EN,
        "docs/en/a/b/c/deep.md",
        "docs/pl/a/b/c/glebokie.md",
        "README.pl.md",
        "CONTRIBUTING.md",
    ):
        root = build(tmp_path / doc.replace("/", "_"))
        put(root, doc, "# Title\n\n" + said)
        finding = _only(check_forbidden_phrases(root))
        assert (finding.file, finding.line) == (doc, 3)


def test_the_current_documents_are_the_docs_of_each_language_outside_development(
    tmp_path: Path,
) -> None:
    root = build(tmp_path)
    put(root, "README.md", "# Plugin\n")
    put(root, "README.pl.md", "# Wtyczka\n")
    put(root, "CONTRIBUTING.md", "# Contributing\n")
    put(root, "CLAUDE.md", "# Rules\n")
    put(root, "CHANGELOG.md", "# Changelog\n")
    put(root, "docs/en/diagram.svg", "<svg></svg>")
    put(root, "docs/de/anleitung.md", "# Anleitung\n")
    put(root, "docs/enough/x.md", "# Not a language folder\n")
    put(root, "docs/pl/development/plan.md", "# Plan\n")
    put(root, "scripts/readme.md", "# Elsewhere\n")
    assert current_documents(Tree(root)) == [
        "CONTRIBUTING.md",
        "README.md",
        "README.pl.md",
        SETUP_EN,
        GUIDE_EN,
        SETUP_PL,
        GUIDE_PL,
    ]


# --- check 8: per cent, points and votes --------------------------------------------------------


@pytest.mark.parametrize(
    ("doc", "said"),
    [
        (GUIDE_EN, "The boiler starts from 100 %."),
        (GUIDE_EN, "It starts from\n100% on."),
        (GUIDE_EN, "Each zone has one vote."),
        (GUIDE_PL, "Kocioł rusza od 100 %."),
        (GUIDE_PL, "Od 100% wołania."),
        (GUIDE_PL, "Liczy się suma głosów."),
        (GUIDE_EN, "The boiler starts from 100 points."),
        (GUIDE_EN, "The measure is in points."),
        (GUIDE_PL, "Kocioł rusza od 100 punktów."),
        (GUIDE_PL, "Miara jest w punktach."),
    ],
)
def test_the_measure_in_per_cent_points_or_votes_fails_at_its_line(
    tmp_path: Path, doc: str, said: str
) -> None:
    root = build(tmp_path)
    put(root, doc, f"# Title\n\n{said}\n")
    finding = _only(check_measure_words(root))
    assert (finding.file, finding.line) == (doc, 3)
    assert "watts" in finding.message


@pytest.mark.parametrize(
    ("doc", "said"),
    [
        (GUIDE_EN, "The boiler starts from 1500 W; the description points to the guide."),
        (GUIDE_EN, "The bathroom asks for 100 %; choose from 1 to 100 %."),
        (GUIDE_EN, "`votes` keeps its name in the answer; a pivot is no such word."),
        (GUIDE_PL, "Kocioł rusza od 1500 W; to dobry punkt wyjścia."),
        (GUIDE_PL, "Od 1 do 100 %, na przykład od 30 %."),
        (GUIDE_PL, "Zgłoś to asystentowi głosowemu; ma dwie głowice."),
    ],
)
def test_a_request_in_per_cent_and_words_that_only_look_like_the_measure_pass(
    tmp_path: Path, doc: str, said: str
) -> None:
    root = build(tmp_path)
    put(root, doc, f"# Title\n\n{said}\n")
    assert check_measure_words(root) == []


def test_history_may_keep_the_words_of_its_time(tmp_path: Path) -> None:
    root = build(tmp_path)
    put(root, "docs/en/technical/results.md", "# Results\n\nOf the votes' rule.\n")
    put(root, PLAN_A, "# Plan A\n\nTwo votes, or from 100 %.\n")
    put(root, "CHANGELOG.md", "# Changelog\n\nVotes, from 100 %.\n")
    assert check_measure_words(root) == []


def test_a_finding_prints_its_file_and_line() -> None:
    assert str(Finding("a/b.md", 12, "something")) == "a/b.md:12: something"


# --- the old name does not come back ----------------------------------------------------------
#
# The plugin was renamed (2026-12-27). Its old name lives on only where history or the way from
# the first beta needs it. The patterns are built from pieces, so that this file does not match
# itself and needs no exception of its own.

_OLD = "fi" + "ne"
_ABBREVIATION = "f" + "gd"
OLD_IDENTIFIER = re.compile(
    "|".join([_OLD + "_grained", _OLD + "grained", _OLD + "-grained-demand", "vtherm[_-]" + _OLD]),
    re.IGNORECASE,
)
"""The old name in its identifier forms: ``<old>_grained``, ``<old>grained`` (also CamelCase),
the address ``<old>-grained-demand``, and the domain cut short, ``vtherm_<old>``."""
OLD_ABBREVIATION = re.compile(_ABBREVIATION, re.IGNORECASE)
"""The old abbreviation, in any case, as a part of any word."""
OLD_DISPLAY_NAME = re.compile(
    f"(?i:{_OLD}[- ]grained demand)|{_OLD.capitalize()}[- ]Grained",
)
"""The old display name, as the first beta showed it: whole in any case, or its title-case first
half, which is what is left where a line, a picture's text or a list breaks the name in two."""

PLANS_FOLDER = PLANS + "/"
GUIDES = frozenset({"docs/en/user-guide/user-guide.md", "docs/pl/user-guide/user-guide.md"})
BOARDS = frozenset({"docs/en/development/plan.md", "docs/pl/development/plan.md"})
LOCK = "frontend/package-lock.json"
CHANGELOG = "CHANGELOG.md"


def _history_or_guide(relative: str) -> bool:
    return relative.startswith(PLANS_FOLDER) or relative in GUIDES


def _history_guide_or_lock(relative: str) -> bool:
    return _history_or_guide(relative) or relative == LOCK


def _history_guide_board_or_changelog(relative: str) -> bool:
    return _history_or_guide(relative) or relative in BOARDS or relative == CHANGELOG


OLD_NAME_RULES: tuple[tuple[str, re.Pattern[str], Callable[[str], bool]], ...] = (
    ("the old abbreviation", OLD_ABBREVIATION, _history_guide_or_lock),
    ("the old identifier", OLD_IDENTIFIER, _history_or_guide),
    ("the old display name", OLD_DISPLAY_NAME, _history_guide_board_or_changelog),
)
"""Each rule: what it names, its pattern, and where the old name may stay (the plans are frozen
history; the guide's part for those who have the first beta; the board's and the changelog's
rows on it; the lock file's hashes may hold the abbreviation by chance)."""


def tracked_files(root: Path) -> list[str]:
    """The files git tracks under ``root``, as ``/``-separated paths from it."""
    done = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True, timeout=60
    )
    return [name for name in done.stdout.decode("utf-8").split("\0") if name]


def old_name_in_text(relative: str, text: str) -> list[str]:
    """Where ``text`` of the file ``relative`` names the old plugin, as ``file:line: …``."""
    found: list[str] = []
    for label, pattern, allowed in OLD_NAME_RULES:
        if allowed(relative):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            found.extend(
                f"{relative}:{number}: {label}: {hit.group(0)}" for hit in pattern.finditer(line)
            )
    return found


def old_name_in_path(relative: str) -> list[str]:
    """Where the path itself (a file or a folder name) names the old plugin."""
    return [
        f"{relative}: {label} in the path: {hit.group(0)}"
        for label, pattern, allowed in OLD_NAME_RULES
        if not allowed(relative)
        for hit in pattern.finditer(relative)
    ]


def old_name_in_files(root: Path) -> list[str]:
    """Every place in the tracked files of ``root``: names and text, binary files skipped."""
    found: list[str] = []
    for relative in tracked_files(root):
        found.extend(old_name_in_path(relative))
        path = root / relative
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        found.extend(old_name_in_text(relative, data.decode("utf-8", errors="replace")))
    return found


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


@needs_git
def test_the_old_name_does_not_come_back() -> None:
    """The tracked files, and their names, carry the plugin's new name; the old one stays only in
    the frozen plans, the changelog, the guide's part for the first beta and the board's row."""
    assert old_name_in_files(REPO) == []


OLD_FORMS = [
    "custom_components.vtherm_" + _OLD,
    _OLD + "_grained_demand",
    "vtherm_" + _OLD + "_grained_demand",
    "vtherm-" + _OLD + "-grained-demand",
    "Vtherm" + _OLD.capitalize() + "Grained",
    _OLD.capitalize() + "GrainedDemandConfigFlow",
    _ABBREVIATION.capitalize() + "Runtime",
    "needless_" + _ABBREVIATION + "_s",
    _ABBREVIATION.upper(),
]


@pytest.mark.parametrize("form", OLD_FORMS)
def test_an_old_identifier_is_found_with_its_line(form: str) -> None:
    """Negative: each form of the old name is found, in any case, on its own line."""
    [hit] = old_name_in_text("custom_components/x.py", f"ok\nok\nx = {form}\n")
    assert hit.startswith("custom_components/x.py:3: ")


def test_the_old_display_name_is_found_in_the_readme() -> None:
    name = _OLD.capitalize() + "-Grained Demand"
    assert old_name_in_text("README.md", f"# VTherm {name}\n") == [
        f"README.md:1: the old display name: {name}"
    ]


def test_the_old_display_name_broken_over_two_lines_is_found() -> None:
    """Negative: a name wrapped (or split in a picture's text) leaves its title-case half."""
    text = "A plugin called VTherm " + _OLD.capitalize() + "-Grained\nDemand, once.\n"
    assert old_name_in_text("docs/en/index.md", text) == [
        f"docs/en/index.md:1: the old display name: {_OLD.capitalize()}-Grained"
    ]
    assert old_name_in_text("docs/en/index.md", "fine-grained control of the heat\n") == []


@pytest.mark.parametrize("name", [_OLD.capitalize() + " Grained Demand", _OLD + "-grained demand"])
def test_the_display_name_with_a_space_or_in_lower_case_is_found(name: str) -> None:
    assert len(old_name_in_text("docs/en/index.md", f"see {name}.\n")) == 1


@pytest.mark.parametrize(
    "relative",
    [
        PLANS_FOLDER + "plan-0.1.md",
        PLANS_FOLDER + "sub/plan-0.2.md",
        "docs/en/user-guide/user-guide.md",
        "docs/pl/user-guide/user-guide.md",
    ],
)
def test_history_and_the_guide_may_keep_every_old_form(relative: str) -> None:
    """The exceptions let through: the frozen plans and the guide's part for the first beta."""
    text = "\n".join([*OLD_FORMS, "VTherm " + _OLD.capitalize() + "-Grained Demand"])
    assert old_name_in_text(relative, text) == []


@pytest.mark.parametrize("relative", [CHANGELOG, *sorted(BOARDS)])
def test_the_changelog_and_the_board_may_keep_the_display_name_only(relative: str) -> None:
    """The display name passes there; the identifiers and the abbreviation do not."""
    assert old_name_in_text(relative, _OLD.capitalize() + "-Grained Demand\n") == []
    assert len(old_name_in_text(relative, _ABBREVIATION + "\n")) == 1
    assert len(old_name_in_text(relative, _OLD + "_grained\n")) == 1


def test_the_lock_file_may_keep_the_abbreviation_only() -> None:
    """Hashes hold three letters by chance; an identifier there is still the old name."""
    assert old_name_in_text(LOCK, "sha512-a" + _ABBREVIATION.upper() + "z\n") == []
    assert len(old_name_in_text(LOCK, _OLD + "-grained-demand\n")) == 1
    assert len(old_name_in_text("frontend/package.json", _ABBREVIATION + "\n")) == 1


@pytest.mark.parametrize(
    "relative",
    [
        "custom_components/vtherm_" + _OLD + "_grained_demand/const.py",
        "frontend/src/vtherm-" + _OLD + "-grained-demand-cards.ts",
        "docs/images/" + _ABBREVIATION + "-overview.svg",
        "scripts/" + _OLD.capitalize() + "Grained.py",
    ],
)
def test_an_old_name_in_a_file_or_folder_name_is_found(relative: str) -> None:
    """Negative: the check reads the names of files and folders too."""
    [hit] = old_name_in_path(relative)
    assert hit.startswith(f"{relative}: ")
    assert "in the path" in hit


def test_the_exceptions_hold_for_names_too() -> None:
    assert old_name_in_path(PLANS_FOLDER + "plan-" + _ABBREVIATION + "-x.md") == []
    assert old_name_in_path(PLANS_FOLDER + "vtherm-" + _OLD + "-grained-demand/notes.md") == []
    assert old_name_in_path("docs/en/user-guide/user-guide.md") == []
    assert old_name_in_path("custom_components/vtherm_zone_boiler_demand/const.py") == []


def test_the_new_name_is_not_taken_for_the_old_one() -> None:
    text = "Zone Boiler Demand for Versatile Thermostat\nvtherm_zone_boiler_demand\nZbdRuntime\n"
    assert old_name_in_text("README.md", text) == []
    assert old_name_in_text("custom_components/vtherm_zone_boiler_demand/x.py", text) == []


@needs_git
def test_the_check_reads_tracked_text_and_skips_binary_and_untracked_files(tmp_path: Path) -> None:
    """Negative, end to end on a repository of its own: a planted old name is found in text and in
    a path; a binary file, an untracked file and the exceptions are let through."""

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, check=True, timeout=60)

    git("init", "-q")
    files = {
        "a.py": f"x = 1\n# the {_ABBREVIATION} way\n",
        "docs/note.md": "clean\n",
        f"docs/{_ABBREVIATION}-notes.md": "clean\n",
        PLANS_FOLDER + "plan.md": f"{_ABBREVIATION}\n",
        CHANGELOG: _OLD.capitalize() + "-Grained Demand\n",
    }
    for relative, text in files.items():
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (tmp_path / "picture.png").write_bytes(b"\0" + _ABBREVIATION.encode())
    (tmp_path / "untracked.txt").write_text(_ABBREVIATION, encoding="utf-8")
    git("add", *files, "picture.png")
    assert sorted(tracked_files(tmp_path)) == sorted([*files, "picture.png"])
    assert sorted(old_name_in_files(tmp_path)) == sorted(
        [
            f"a.py:2: the old abbreviation: {_ABBREVIATION}",
            f"docs/{_ABBREVIATION}-notes.md: the old abbreviation in the path: {_ABBREVIATION}",
        ]
    )
