# Contributing

This integration decides when a home's boiler heats: a bug means a cold zone or a boiler that
starts every few minutes. Changes are therefore small, tested and reviewed before they reach a
boiler.

## Branches

| Branch | Holds | How changes arrive |
|---|---|---|
| your own branch, named by what it changes (`feature/…`, `fix/…`, `docs/…` for documents alone, such as `docs/panel-new-look`) | one change | your commits |
| `qas` | the next version in the making; the source of the test Home Assistant | pull requests from working branches, merged once `Tests – full set` is green and the branch is up to date |
| `main` (default) | the code ready for a release, and the documentation; it may be ahead of the newest release | pull requests from `qas` only, approved and merged by the repository owner |

- Nobody pushes to `qas` or `main` directly: every change starts on its own branch, cut from
  `qas`, and moves `branch → qas → main` through pull requests.
- Open every pull request against `qas` (not the default branch `main`). Pull requests against
  `main` from other branches are refused. The ruleset of `qas` asks for no approval, but open
  review threads must be resolved before a merge. The maintainer reviews and merges a
  contributor's pull request into `qas`; the maintainer's automation merges only its own.
- Every pull request ends with "Test impact": the scenarios to repeat on a test Home Assistant, or
  "none". Changelog entries go under `[Unreleased]`.
- History is never rewritten on `qas` or `main` (no force pushes, no deletions).

## Releases

- Releases (tags `v*` and GitHub releases) are made by the repository owner only, from `main`.
- Versions are `MAJOR.MINOR.PATCH`, with `-beta.N` for a beta and `-rc.N` for a release candidate
  (RC): `0.1.0-beta.1`, `0.1.0-rc.1`, `0.1.0`. The tag is the version with a `v` in front
  (`v0.1.0-beta.1`). The repository's `manifest.json` holds `0.0.0`; the release's zip holds the
  tag's version. Betas and release candidates are GitHub pre-releases.
- How a release is made: what is to be released is on `main`, with its items under `[Unreleased]`
  in `CHANGELOG.md`. The owner makes the tag on `main` — with a clone, `git tag v0.1.0-beta.1
  origin/main`, then `git push origin v0.1.0-beta.1`; without one, through the API:
  `gh api repos/Shadow-230/vtherm-zone-boiler-demand/git/refs -f ref=refs/tags/v0.1.0-beta.1 -f sha=<main's commit>`.
  The workflow **Release** (`.github/workflows/release.yml`) checks that the tag is on `main` and
  that `[Unreleased]` holds items (`scripts/release.py`). It also refuses a tag that is not newer
  than every published release (drafts left out), a changelog where `[Unreleased]` is not one
  section and the first, and one that already has a section for the tag's version. It refuses too
  while the newest published regular release is not yet filed in the changelog (its non-empty
  `## [X.Y.Z]` section): the next tag waits until the bookkeeping after the release before is
  merged. Before any release exists, the list of published releases is empty; that passes only
  while the changelog has no filed section. If the list cannot be read, the workflow stops. A
  refused tag drafts nothing and blocks no later tag. Otherwise the workflow writes the tag's
  version into the zip's manifest, then drafts the GitHub release, titled
  `Zone Boiler Demand for Versatile Thermostat vX.Y.Z`: a pre-release for a beta or a release candidate,
  `[Unreleased]` as its notes (its wrapped lines joined, as GitHub shows every line break) with a
  link comparing it with the release before, and `vtherm_zone_boiler_demand.zip`. The owner
  edits the notes and publishes. A release made with GitHub's form gets the zip added, unless it
  is published with the zip already: then the zip is left as it is. After a regular release, the
  maintainer files the bookkeeping in `qas`, documents only: `[Unreleased]` moved under the
  version. A beta or a release candidate takes its notes from `[Unreleased]` too and gets no
  bookkeeping.
- A mistake found after publication is the owner's to fix: the notes with `gh release edit`, the
  zip with `gh release upload --clobber`. A wrong tag is never moved; the next patch version is
  released instead.
- HACS installs the release's zip: `hacs.json` sets `zip_release` with the file
  name `vtherm_zone_boiler_demand.zip`, so the version Home Assistant shows is the one written in
  the zip. `main` has no zip: a release is installed, not the branch.

## Checks

Every pull request runs these checks on GitHub Actions:

| Check | Runs on | Blocks a merge |
|---|---|---|
| Parts and floors – supported Home Assistant version | every pull request; pushes to `qas` and `main`; weekly; when started by hand | no; the full set needs it |
| Parts and floors – oldest supported Home Assistant version | same | no; the full set needs it |
| Tests – full set | same | yes, in `qas` and `main` |
| Documents' tests – not the full set | a pull request into `qas` that changes documents alone, and the push to `qas` after its merge | no; the full set reads it |
| Home Assistant integration check (hassfest) | every pull request; pushes to `qas` and `main`; weekly; when started by hand | no |
| HACS repository check | same | no |
| Early warning – newest vtherm_api | weekly, on demand, and where something newer exists upstream (see below) | no |
| Early warning – newest Versatile Thermostat | same | no |
| Early warning – newest VTherm Dashboard SDK | same | no |

- Each of the two "Parts and floors" checks gathers the parts of its Home Assistant version,
  which run side by side. One part, `core`, holds lint (`ruff`), formatting, types (`mypy`) and
  the core tests without Home Assistant. The other tests are dealt into equal parts, each part
  taking every N-th test (four parts today; the number is `PARTS` in `scripts/ci_select.py`, each
  part asks the script for its `K/N`, and `tests/parts.py` does the dealing). The simulator's
  `slow` runs are left out before the dealing, so a part counts only the tests that run. The check
  passes only when all the parts did. Then it checks the coverage floor over all the parts: every
  module at least 95 % with branches, the config flow 100 %. The Home Assistant version tested is
  in each part's summary, its slowest tests in its log.
- Each part hands on what it collected and what it kept. The run passes only where those records
  are of the right number of parts and add up to every test, once. So a slip in the number cannot
  leave tests unrun behind a green result.
- "Tests – full set" reports the whole: both Home Assistant versions with their floors, the
  dashboard's tiles and the tiles in a browser. It is the one check the rulesets of `qas` and
  `main` require. It needs the two checks above, which still run and report. For a change to
  documents alone it passes where "Documents' tests – not the full set" passed, and its summary
  says the full set did not run.
- The dashboard's tiles have a job of their own, "The dashboard's tiles": their tests, their
  types, and the built module committed beside the plugin (which HACS installs) checked against
  its source. "The dashboard's tiles in a browser" is a job of its own too: the tiles in the real
  VTherm Dashboard, in a headless browser. The dashboard's release is the one
  `scripts/bootstrap_dashboard.sh` names, checked against its SHA-256; a suite that cannot run
  fails there. The test checks pass only when both jobs did.
- A run does not always test. There are three cases:
  1. A pull request into `qas` that changes documents alone, and the push to `qas` after its
     merge, run little or nothing. Into any other branch the full set runs. A pull request from
     `qas` into `main` always runs or confirms, whatever it changes.
     - Pictures alone (under `docs/images/`: `.png`, `.svg`, `.jpg`, `.jpeg`, `.gif`, `.webp`),
       added or changed, run no test. The test checks still report, green at once, and the
       hassfest and HACS checks still run.
     - Documents alone run the documents' tests only, in the job "Documents' tests – not the
       full set", on one Home Assistant version. They are Markdown under `docs/<language>/`,
       `README.md`, `README.pl.md`, `CONTRIBUTING.md`, `CLAUDE.md` and `CHANGELOG.md`, added or
       changed, with or without pictures. The documents' tests are the lines
       `python scripts/ci_select.py document-tests` prints: `tests/test_docs.py`, which reads
       every Markdown document (links, anchors, the Polish twins' headings, the phrases a
       current document must not use), and the changelog's one test. The run leaves no marker
       and starts no early warning. So the pull request from `qas` into `main` right after a
       documents merge has no marker to confirm, and runs the full set itself. A pull request's
       checks belong to the base it was opened against, and GitHub starts no new run when only
       the base is changed. So a pull request is never re-pointed at `main`: one into `main` is
       always opened new, from `qas`.
     - Anything else in the change runs the full set: a test file too (also
       `tests/test_docs.py`), a translation, a Markdown file in a code folder, or a document
       deleted, renamed or turned into a symbolic link.
  2. Code that a full run already passed is confirmed, not tested again. A run in which every job
     tested and passed leaves a marker for that exact code, kept 7 days. A run that only
     confirmed leaves no new marker, so the 7 days count from the run that tested. A later run on
     the very same code — the push after a merge, or the pull request that takes the same code
     one branch further — starts every job. Each job installs its packages as always, and skips
     its lint, types and tests only where it installed exactly the packages the earlier run
     tested with; if any package differs, that job tests again. The run's summary names the run
     that tested. Any doubt runs the tests. The repository variable `CI_FULL_SET_EVERYWHERE`, set
     to `true` by the owner, runs the full set everywhere with no marker.
  3. Everything else runs the full set.
- A pull request into `main` must come from `qas`. From any other branch the test checks fail
  with "main takes pull requests from qas only".
- An early warning tests this integration against the newest releases of the projects it works
  with: `vtherm_api`, Versatile Thermostat and the VTherm Dashboard SDK. Its failure is not a fault
  of the pull request: it says that something upstream changed and needs a look. The SDK's early
  warning runs the tiles' tests and build with the newest SDK from npm, beside the pinned one,
  and does not compare the build with the committed module. A small job, "Newer releases
  upstream?", compares the newest releases with the versions this repository pins. An early
  warning runs only where its own differs. This is checked on a pull request into `main`, on a
  run that confirms (it found a marker), and when started by hand. Every one of them runs on the
  weekly schedule, and when started by hand with the input `early_warnings` set to `always`.
  One exception: while GitHub's newest release of Versatile Thermostat is 13.0.2, older than the
  pinned 13.1.0, its warning does not run.
  Where the comparison itself fails or is cut short, every early warning runs. Each early warning
  runs every test in the same parts as the two "Parts and floors" checks, each part a check of its
  own; each part checks its own record right after its tests.
- Besides the two "Parts and floors" checks and "Tests – full set", a pull request shows each part
  as a check of its own (for example "Supported Home Assistant – part 2 of 4", "Oldest supported
  Home Assistant – core"), "The dashboard's tiles" and "The dashboard's tiles in a browser", and
  three small ones: "What to run" (decides which of the three cases
  applies), "Full set passed" (leaves the marker) and, where it applies, "Newer releases
  upstream?". Only "Tests – full set" must be green to merge.
- A newer commit on a pull request cancels the runs the commit before it started; pushes, the
  weekly runs and runs started by hand are never cancelled.
- Merging into `qas` needs `Tests – full set` green, the whole run finished (the marker is
  written last), and the branch up to date with `qas`; it needs no approval. Merging into `main`
  needs the same check green and the repository owner's approval, which also covers the last push,
  and only the owner merges. The owner approves only after that pull request's own run has
  finished: a green check may still be the one an earlier run left on the same commit.
  `main` takes pull requests from `qas` only.

## Before a pull request

- Set up the environment once, everything inside the project (`.tools/`, `.venv/`, `.tmp/`,
  `vendor/`), every command through `scripts/env.sh`:
  - uv into `.tools/bootstrap/bin/` (from PyPI, its SHA-256 checked), then
    `scripts/env.sh uv python install 3.14 --no-bin` and `scripts/env.sh uv venv --python 3.14 .venv`;
  - `scripts/env.sh uv pip install --group ha`, then
    `scripts/env.sh uv pip install --group test --group ha -c <homeassistant>/package_constraints.txt`;
  - the pinned Versatile Thermostat into `vendor/` by its release commit, as
    `.github/actions/test-env/action.yml` names it: `scripts/env.sh scripts/vendor.sh …`.
- Python 3.14; `core/` holds pure logic with no Home Assistant imports.
- Start a change with a test that shows the problem; every new input also gets negative tests
  (wrong, missing, unavailable, stale, contradictory).
- Always, whatever changed (a change to documents alone too): the repository's guard tests. These
  tests read files all over the repository — the plugin's modules, the documents, the
  translations — so a change in any file can break them, even a file they never import or name:
  `python -m pytest -q -n 2 tests/test_layout.py tests/test_translations.py tests/test_docs.py "tests/test_ci_select.py::test_lane_guard_finds_nothing_in_the_real_repository" "tests/test_release.py::test_imported_integrations_are_declared"`.
  A new test that reads the whole tree is added to this list by hand, here and in `CLAUDE.md`:
  nothing checks the list.
- Run only what else your change touches. You need not run the whole test suite on your machine:
  the pull request runs every test once, on both Home Assistant versions, on the tree to be
  merged. Running it twice only costs time. For a change to Python:
  - `ruff check .`, `ruff format --check .` and `mypy`;
  - the core tests without Home Assistant:
    `python -m pytest -q -p no:homeassistant --disable-socket --allow-unix-socket tests/core`;
  - the test files your change touches, and the ones that name a module you changed (find them
    with `grep -rl "<module>" tests/`): `python -m pytest -q -n 2 <those files>`.
- A change to the dashboard's tiles (`frontend/`): `npm test` and `npm run build` there, commit
  the built module under `custom_components/vtherm_zone_boiler_demand/frontend/`, and run
  `tests/test_frontend.py` for it. If you changed what the tiles show or draw, also run their
  browser tests: `npm run e2e` in `frontend/`. The tools come into `.tools/` through
  `scripts/bootstrap_node.sh` (Node.js), `scripts/bootstrap_browser.sh` (a headless Chromium;
  needs `npm ci` in `frontend/` first) and `scripts/bootstrap_dashboard.sh` (the VTherm
  Dashboard's release), each run through `scripts/env.sh`. Build the module only where
  `frontend/node_modules` is a real folder, never a link: otherwise the module's comments name a
  path outside `frontend/`, and `tests/test_frontend.py` and CI refuse it.
- A translation: `tests/test_translations.py`.
- A workflow, a ruleset or `scripts/ci_select.py`: `tests/test_release.py` and
  `tests/test_ci_select.py`.
- A change that makes a test or a script name a document or a picture of the repository they did
  not name before: the lane guard's test on the real repository is among the guard tests above,
  so it runs in any case. It refuses code that names a document unless its test file is among the
  documents' tests (`DOCUMENT_TESTS` in `scripts/ci_select.py`) or the guard's own list excuses
  it, with its reason; and any code but the link check that reads a picture under
  `docs/images/`. A test that reads a document and is left out of that list would not run for a
  change to documents alone.
- Documents only: the documents' tests, the very list GitHub runs for such a change. Give the
  lines `python scripts/ci_select.py document-tests` prints to `python -m pytest -q -n 2` (both
  through `scripts/env.sh`). Also run any other test that names the document: check with
  `grep -rl "<the file's name>" tests/`.
- The simulator (`sim/`, not shipped) has its own tests in `tests/sim/`; its long runs are marked
  `slow` and left out by default: run them with `python -m pytest -q -p no:homeassistant
  --disable-socket --allow-unix-socket -m slow tests/sim`, one run at a time, before a change to
  `sim/` or to a default the simulator chose.
- Every user-visible text goes through `translations/en.json`, with the same keys in every other
  language.
- No installation-specific data (entity IDs, device names, one house's values) in code, defaults,
  tests or docs: every input is picked by the user in the configuration form.
- Versatile Thermostat only through `vtherm_api`, never its own modules.
- Do not copy, adapt or translate code from other applications; describe what you need and write
  it anew.

By contributing you agree that your contribution is licensed under the GNU Affero General Public
License v3.0 only (AGPL-3.0-only).
