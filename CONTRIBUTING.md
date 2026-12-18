# Contributing

This integration decides when a home's boiler heats: a bug means a cold zone or a boiler that
starts every few minutes. Changes are therefore small, tested and reviewed before they reach a
boiler.

## Branches

| Branch | Holds | How changes arrive |
|---|---|---|
| your own branch (`feature/…`, `fix/…`; the maintainer's automation uses `claude/…`) | one change | your commits |
| `dev` | integrated work | pull requests from working branches, merged once the checks pass |
| `qas` | the state under test on a test Home Assistant | pull requests from `dev` only, approved and merged by the repository owner |
| `main` (default) | the documentation; from the first release on, the releases | pull requests from `qas` only, approved and merged by the repository owner |

- Nobody pushes to `dev`, `qas` or `main` directly: every change starts on its own branch and
  moves `branch → dev → qas → main` through pull requests.
- Open every pull request against `dev` (not the default branch `main`). Pull requests against
  `qas` or `main` from other branches are closed. A contributor's pull request into `dev` is
  reviewed and merged by the repository owner; the maintainer's automation merges only its own.
- Every pull request ends with "Test impact": the scenarios to repeat on a test Home Assistant, or
  "none". Changelog entries go under `[Unreleased]`.
- History is never rewritten on `dev`, `qas` or `main` (no force pushes, no deletions).

## Releases

- Releases (tags `v*` and GitHub releases) are made by the repository owner only, from `main`.
- Versions are `MAJOR.MINOR.PATCH`, with `-beta.N` for a beta and `-rc.N` for a release candidate:
  `0.1.0-beta.1`, `0.1.0-rc.1`, `0.1.0`. The tag is the version with a `v` in front
  (`v0.1.0-beta.1`) and matches `version` in `manifest.json`. Betas and release candidates are
  GitHub pre-releases.
- How a release is made: the version and its `CHANGELOG.md` section reach `main`; the owner makes
  the tag on `main` — with a clone, `git tag v0.1.0-beta.1 origin/main`, then
  `git push origin v0.1.0-beta.1`; without one, through the API:
  `gh api repos/Shadow-230/vtherm-fine-grained-demand/git/refs -f ref=refs/tags/v0.1.0-beta.1 -f sha=<main's commit>`.
  The workflow **Release** (`.github/workflows/release.yml`) checks that the tag is on `main`,
  that it is the manifest's version and that the changelog has its section
  (`scripts/release.py`), then drafts the GitHub release titled "VTherm Fine-Grained Demand
  v<version>": a pre-release for a beta or a release candidate, the changelog's section as its
  notes, and `vtherm_fine_grained_demand.zip`, the integration's folder for a manual installation.
  The owner edits the notes and publishes. A release made with GitHub's form instead only gets the
  zip added.
- HACS installs the tag's own files, not the zip: `hacs.json` has no `zip_release`. While only
  pre-releases exist, a first install takes `main`, which has no zip.

## Checks

| Check | Runs on | Blocks a merge |
|---|---|---|
| Tests – supported Home Assistant version | every pull request; pushes to `qas` and `main`; weekly | yes |
| Tests – oldest supported Home Assistant version | same | yes |
| Home Assistant integration check (hassfest) | same | no |
| HACS repository check | same | no |
| Early warning – newest vtherm_api | weekly, on demand, pull requests into `qas` and `main` | no |
| Early warning – newest Versatile Thermostat | same | no |

- Each test check runs lint (`ruff`), formatting, types (`mypy`), the core tests without Home
  Assistant and the other tests with the newest released Versatile Thermostat, then checks the
  coverage floor: every module at least 95 % with branches, the config flow 100 %.
- A pull request that changes documentation only (Markdown files, `docs/`, `LICENSE`; not
  `CLAUDE.md`, nothing under `.github/`) passes the two test checks without running the tests.
- An early warning tests this integration against the newest releases of the projects it works
  with. Its failure is not a fault of the pull request: something upstream changed and needs a
  look.
- Merging into `dev` needs both test checks green and the branch up to date with `dev`; merging
  into `qas` or `main` needs both test checks green and the repository owner's approval, and only
  the owner merges.

## Before a pull request

- Set up the environment once, everything inside the project (`.tools/`, `.venv/`, `.tmp/`,
  `vendor/`), every command through `scripts/env.sh`:
  - uv into `.tools/bootstrap/bin/` (from PyPI, its SHA-256 checked), then
    `scripts/env.sh uv python install 3.14 --no-bin` and `scripts/env.sh uv venv --python 3.14 .venv`;
  - `scripts/env.sh uv pip install --group ha`, then
    `scripts/env.sh uv pip install --group test --group ha -c <homeassistant>/package_constraints.txt`;
  - the newest released Versatile Thermostat into `vendor/` by its release commit, as
    `.github/actions/test-env/action.yml` names it: `scripts/env.sh scripts/vendor.sh …`.
- Python 3.14; `core/` holds pure logic with no Home Assistant imports.
- Start a change with a test that shows the problem; every new input also gets negative tests
  (wrong, missing, unavailable, stale, contradictory).
- Run, as CI does: `ruff check .`, `ruff format --check .`, `mypy`, the core tests
  (`python -m pytest -q -p no:homeassistant --disable-socket --allow-unix-socket tests/core`) and
  the others (`python -m pytest -q --ignore=tests/core`); add `-n auto` to run them on every CPU.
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
