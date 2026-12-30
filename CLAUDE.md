# Zone Boiler Demand for Versatile Thermostat

Working rules, code conventions and verified facts for Claude. **Where to continue:** the board,
[`docs/en/development/plan.md`](docs/en/development/plan.md), "In work" first; then the first step
without ✅ in [`plan-0.1.md`][plan-0.1]; phases run in order and stop at every 🔒.

[plan-0.1]: docs/en/development/plans/plan-0.1.md

- **Documentation map** (every document, current or history): [`docs/en/README.md`](docs/en/README.md)
- **Plans** (history once done, English only, frozen): [`docs/en/development/plans/`](docs/en/development/plans/)
- **Research** (network reads, notes and raw results of every analysis, dated; git-ignored):
  `research/`. The draft of the decision logic and its parameters lives there until it is built
  (`research/2026-12-17-behaviour/definition.md`, which replaces `research/logic-draft.md`; the
  step plans in `research/plans/`): nothing of the plugin's logic is described publicly before it
  is defined or built.
- **Where it came from:** the owner's reference of 2026-12-14 (kept outside this repository;
  read-only, with the owner's consent).

Each topic lives only in its file; do not copy it here.

## Working rules

- **The rules in force are the newest `qas`'s**, whatever the folder a session stands in holds (its
  commit may be old). At its start a session runs `git fetch origin qas` and
  `git diff HEAD origin/qas -- CLAUDE.md`, and works by `qas`'s rules where they differ; a
  sub-agent's task names them too.
- **One board**, `docs/en/development/plan.md` with its Polish twin: done, in work, to do. The pull
  request that opens or finishes an item changes its row; the plans keep only their ✅ marks.
- **The documentation's standard** (the owner, 2026-12-26): the README pair and the user guide keep
  their sections, order and level of detail; short sentences and common words. They describe the
  target version 0.1 (the plugin decides; there is no observing mode); the state of the work stands
  only on the board. 

### Language and replies

- The owner converses in Polish; everything in the repository is in English, except translation
  files (`translations/pl.json`) and the Polish documentation (`README.pl.md`, `docs/pl/`). Every
  current document has a Polish twin with the same headings, changed in the same pull request;
  history (plans, reviews, dated test reports) stays in English, frozen.
- Replies to the owner in plain, less technical Polish: what was done, what it means for the house
  and the boiler, what needs an answer, with a clear recommendation. Documentation in plain words.

- **A status after every finished stage** (the owner, 2026-12-26): once a stage is done (runs, code,
  tests, criticism, documentation, a pull request, a merge into `qas`), the thread tells the project's
  coordinator, who at once writes a short status in the project's chat: what is done, what is
  running, what is needed from the owner. Also while the owner is away, and without being asked. Small
  steps are not reported; stages finished at the same time go into one status.

### The name

- The plugin is **Zone Boiler Demand for Versatile Thermostat**, "Zone Boiler Demand" in running text,
  ZBD for short (the owner, 2026-12-27): domain `vtherm_zone_boiler_demand`, repository
  `vtherm-zone-boiler-demand`. Until the first beta it had another name; that one stays only in the
  history (the frozen plans, the published first beta) and where a user of that beta needs it
  (`tests/test_docs.py` checks it).

### What we build

- A universal plugin: never installation-specific data (entity ids, device names, the owner's
  values) in code, defaults, tests or docs. Every input from a config-flow field where the user
  picks the entity.
- It decides real homes' heating: when in doubt, the more cautious option.
- **Through VT, not around it:** VT's central boiler stays the base and keeps working without the
  plugin; the plugin decides through VT's extension point, VT still sends the commands. The plugin
  never writes to the boiler or VT's helper.
- Verify facts in VT's, `vtherm_api`'s and SmartPI's code or docs before relying on them; mark what
  is assumed. **Released versions only** (VT, `vtherm_api`, SmartPI): no reliance on a pre-release.
  One exception: VT 13.1.0, which 0.1 requires; the plugin's betas (the owner, 2026-12-26) and
  release candidates (the owner, 2026-12-30) go out while it is still a pre-release. The full release
  waits for a regular VT 13.1.
- Heating circuits are not this plugin's work.
- **The plugin's data are simply available** (the owner, 2026-12-26): texts and documents say which
  data there are, not who may read them. No other plugin of the owner's is named, detected or
  relied on in the code, texts, tests, documents or pull requests; VT, `vtherm_api`, SmartPI and
  VTherm Dashboard are named where the plugin works with them.

### Where Claude may work

- Stay inside the working directory; reading or writing outside needs the owner's consent for that
  access.
- External sources read over the network only — no clones or copies — except what the owner
  consented to: tools into `.tools/`, Python into `.tools/python/`, packages into `.venv/`, VT's
  release sources into `vendor/` by their release commit (`scripts/vendor.sh`); literature only
  into the git-ignored `research/literature/` with its `INDEX.md`. Never WebFetch a PDF (it leaves
  a copy outside).
- Nothing created without the owner's consent (files, folders, repositories, installs, issues,
  pull requests), except files in the agreed layout and findings in `research/` (git-ignored).
- Tools, Python, caches and temporary files inside the project (`.tools/`, `.venv/`, `.tmp/`);
  every command as `scripts/env.sh <command>`. No `sudo`, no changes to the home directory, shell
  profile or global git config.
- Always the newest released VT, SmartPI and `vtherm_api` in tests and CI, but **never taken on
  Claude's own**: where a new one is out, or an early warning fails on it, Claude checks what it
  changes for the plugin, reports it and asks. Only on the owner's yes a pull request moves the pins.

### Home Assistant instances

- Never touch the production Home Assistant.
- **No Home Assistant instance at all is touched from this project**, a test one included (the owner,
  2026-12-26): no connection, no installation, no change, by any means, neither by Claude nor by
  sub-agents. Test instances belong to the owner's project "testbed" alone; here only the version and
  the scenarios to repeat are prepared.
- A test instance gets the plugin's code from GitHub only: the newest `qas`, or a branch the owner
  names for it; never from a local copy.

### Git and GitHub

- **A branch's name says what it changes** (the owner, 2026-12-26): `feature/<topic>`, `fix/<topic>`,
  or `docs/<topic>` for documents alone, such as `docs/panel-new-look`; never `claude/…`, a thread's
  or a session's id. It holds against any other default name a session is given.
- Commit after every completed step. Flow: the working branch (from
  `qas`) → `qas` → `main`; there is no `dev`. Claude pushes only to its own working branches, opens
  a pull request to `qas` and merges it once "Tests – full set" is green **and the whole run has
  finished** (the marker of a passed full run is written last), deleting the branch
  (`gh pr merge --delete-branch`). One pull request open at a time; work put off waits on its
  branch. Never push to `qas` or `main`, never force-push or delete them, never tag or release,
  never merge another's pull request. `qas → main` only on the owner's word: the owner approves it
  after that pull request's own run has finished, merges and releases. Nothing reaches `main` but
  from `qas`, not even a picture; a pull request is never re-pointed at `main`, a new one is opened.
- A pull request into `qas` that changes documents alone runs the documents' tests only
  (`scripts/ci_select.py document-tests` lists them) and leaves no marker.
- Nobody asks the owner for a review on GitHub or assigns them to a pull request (the owner,
  2026-12-26); `.github/CODEOWNERS` names nobody for that reason. What needs the owner is said in the
  conversation.
- A pull request has no "Requested by" line and no link to the conversation or the project it came
  from (the owner, 2026-12-26), whatever a session is told by default.
- Every pull request ends with "Test impact": the scenarios to repeat on the test HA, or "none". Only
  scenarios that can bring the changed situation about are named; where none can, it says what covers
  the change instead. A pull request is about a function or a change, never a version: no
  version number of the plugin in its title or description (the owner, 2026-12-26);
  changelog entries under `[Unreleased]`.
- A push that changes `.github/workflows/` waits for the owner's word on that push and for the
  token's `workflow` scope, which only the owner grants (`gh auth refresh -h github.com -s
  workflow`) and only the owner takes away (2026-12-26); after the push, say that it is still on.
- Early warnings (the newest VT and `vtherm_api`) started by hand on `qas` when the last run is
  over 7 days old.
- An issue or comment on GitHub (VT's included) only with the owner's consent.

### Consent

- A message that asks or reports is not consent. Before acting, say what will change; act only on
  the owner's explicit go-ahead.

### Autonomous work and agents

- Phases in order; stop at every 🔒; each finished step marked ✅ in its plan and committed.
- GitHub's settings and workflows (branches, rulesets, tests, release) are taken from Smart
  Boiler, not made anew (the owner, 2026-12-25); its files on `qas` are the source, read-only. The
  rules on sub-agents and local tests below follow its current ones too.
- **Larger work is shared among several agents working in parallel** (the owner, 2026-12-26):
  literature, runs of the simulator, code, tests, criticism, documentation. Small matters are done
  without them. Up to ten at once (the owner, 2026-12-27; five before), at most
  two of them on heavy work; more only for a piece of work the owner names.
- **Agents never change the same files at the same time. A critic is always another agent than the
  author** (the owner, 2026-12-26).
- Sub-agents bound by these rules, given in full; a multi-agent workflow (a script that starts
  agents) only when the owner asks; small pieces, short reports, large files read in parts; every finding checked by the main
  session before it reaches the owner.
  Use the Explore sub-agent for repository searches.
- **Building a step with sub-agents** (the owner, 2026-12-17). A work item is
  built by seven sub-agents, each with its own role, model and guard (defined on this machine;
  `CLAUDE.local.md` lists them): `zbd-planner` writes the step plan (private in `research/plans/`
  until the step is built), with a contract the coder and the test writer share;
  `zbd-plan-critic` challenges it; the owner approves the plan (🔒); `zbd-coder` writes the code
  (Opus for `core/` and `vt_boundary.py`) and `zbd-test-writer` the tests — positive, and negative
  at every input boundary — side by side from the same plan, each in its own worktree;
  `zbd-code-critic` challenges the code and the tests; `zbd-docs-writer` brings the docs in line
  (English and Polish); `zbd-docs-critic` challenges them. A critic gets the work, the rules and the
  sources, never its author's reasoning; the test writer works from the plan, not from the new
  code. A finding's fix goes to a new sub-agent of the role that owns the files (a small one to the
  same). The main session checks every finding, merges the branches, runs the local checks and
  opens one pull request; it alone writes `CLAUDE.md`, `.github/`, `pyproject.toml` and the public
  plans. One exception: a small fix of tests alone, while the code they test does not change, is
  the main session's. Up to ten sub-agents at once, at most two of them on heavy work.
- **A change is tested and sent when it is potentially finished, never piece by piece:** its
  pieces are committed on the working branch with no test run. The coder runs no tests, the test
  writer only its own files; the main session runs the local checks once, when everything the
  change needs is done, and only when they pass opens the pull request. Small fixes that belong
  together go into one pull request.
- Parallel agents split by files: one per area of files, its own and the
  others' files named in its task, each in its own worktree under `.claude/worktrees/` on its own
  branch; within the limit of ten. Work is not queued on one agent: a new finding goes to a new
  one, and to the files' owner only when small.
- Memory: the machine has 8 GB shared with other sessions — no heavy commands in parallel.
- Sessions started here get their own worktree under `.claude/worktrees/` (the bridge does it);
  `.claude/` is git-ignored.

## Code conventions

- Never use code from another application (VT and SAT in particular): nothing copied, adapted or
  translated; another project's code read only for interface facts; SAT's code not read at all.
  Nothing from the `vtherm/` workspace (VT's code) or `vendor/` is copied here. Files of
  the owner's own other projects may be copied and adapted (the owner holds their copyright and
  consented on 2026-12-14).
- Python 3.14, `from __future__ import annotations`, types everywhere.
- `core/` pure logic, no Home Assistant imports (`tests/core/test_core_isolation.py`); decision
  laws are pure functions with unit tests; changes in `core/` start with a test. The package's
  `__init__.py` imports Home Assistant for type checking or inside functions only.
- Zone data (one VT thermostat is one zone) only through one module (`zones.py`); VT's central
  boiler only through one module (`vt_boundary.py`); VT only through `vtherm_api` (never VT's
  private modules) — both enforced by `tests/test_layout.py`. What a VT can do is detected (`hasattr`,
  the typed errors), never read from its version; an older VT keeps working by its thresholds.
  `vtherm_api` is imported plainly: the manifest's requirement brings a new enough one.
- `translations/en.json` the source; every visible string through translation keys;
  `tests/test_translations.py` checks key parity; the language is Home Assistant's.
- Every option: a cautious default and a translated description of what it does and what it risks.
- Negative tests at every input boundary (wrong type, range, unit, NaN; missing, unavailable,
  stale; swapped, duplicated, contradictory), asserting the outcome at control's level: nothing
  wrong decided, a clear message, no crash.
- **Local tests: only what the change touches; the whole suite runs on GitHub only**, never on this
  machine. Once, when the change is potentially finished, before its pull request, through
  `scripts/env.sh`:
  - always the guard tests, which read the whole repository
    (`python -m pytest -q -n 2 tests/test_layout.py tests/test_translations.py tests/test_docs.py
    "tests/test_ci_select.py::test_lane_guard_finds_nothing_in_the_real_repository"
    "tests/test_release.py::test_imported_integrations_are_declared"`);
  - where Python changed: `ruff check .`, `ruff format --check .`, `mypy`, the core tests without Home
    Assistant (`python -m pytest -q -p no:homeassistant --disable-socket --allow-unix-socket
    tests/core`), the test files the change touches and those that name a changed module;
  - each changed module against its floor, measured by those same runs (`--cov --cov-append`, then
    `python -m coverage report --include=…`): 95 % with branches, `config_flow.py` 100 %.

## Releases

The preparation in a pull request to `qas`; `qas → main` on the owner's word; the owner
makes the tag on `main` through `gh api …/git/refs` (never by GitHub's "Draft a new release" with a
new tag); the workflow **Release** checks the tag (`scripts/release.py`) and drafts the release
with the changelog's section and the zip; the owner publishes. Versions `X.Y.Z`, `-beta.N`,
`-rc.N`; title "Zone Boiler Demand for Versatile Thermostat v<version>". Details:
`CONTRIBUTING.md`.

- **The notes** are the changelog's `[Unreleased]`, in the order **Changed**, **Fixed**,
  **Diagnostics** (only those that apply). Each item: what it does now, with its numbers and
  conditions; before, how it was; what the user must do after the update. No pull request numbers or
  step codes.
- **Before the tag** Claude shows the owner the notes the workflow will draft from `main`'s commit
  (`scripts/release.py`, with no pull request). **After publication** Claude checks the tag, the run, the
  release and its zip, and files the `[Unreleased]` items under the version in the next pull request.
- A wrong tag is never moved: the next version is released instead. A mistake in a published release is
  the owner's to correct.

## Verified facts

Checked 2026-12-14 unless dated otherwise; the reference's §14 holds the rest, each to be checked
again in the released sources before code relies on it.

- VT **13.1.0** (2026-12-26, a pre-release, commit `c017446397c4dd75dd892281072574ad2343a363`; its
  manifest needs `vtherm_api>=0.15.0`, its `hacs.json` Home Assistant 2026.11.0) is what 0.1 requires
  and the tests run against (the owner, 2026-12-26). GitHub's "latest" is still **13.0.2**
  (2026-12-25, commit `ccf4fb451f369e11a81bcbd41c572a293e041bff`). VT 13.1.1 (2026-12-29, a pre-release
  too, commit `b753270f985f23072f9450f0e1b58f0994fbd2d4`) leaves the central boiler and the plugins' side
  as they were; `tests/test_with_vt.py` passed with it once, on this machine (2026-12-30). VT 14.0.0-beta1
  (2026-12-30, commit `36e2b196b9136fb8159f0d78c00a6190f621c43c`) keeps the decider; there
  `is_device_active` of a thermostat over heads whose valves VT drives is the valves' reported opening
  alone, so `zones.py` takes a zone with no head on for closed (off) or unknown (unavailable). The one
  test in `tests/test_with_vt.py` that fails with it states how 13.1.0 answers. `vtherm_api` **0.15.0** (2026-12-23). SmartPI 1.1.3 was
  the newest on 2026-12-14.
- The central boiler's extension point: `vtherm_api` 0.15.0 has the plugin's side (the decider,
  `vtherm_api/central_boiler.py`); VT's side (pull request #2358, commit `88cda8f`) is in VT from
  13.1.0. An older VT decides by its own thresholds, and a repair says so (plan-0.1, D-6, D-8);
  there is no observing mode.
- Home Assistant 2026.12's config flow types `data_schema` as `probatio.schema.Schema`; a form
  without fields passes no schema, which both 2026.11 and 2026.12 accept.
- Licences: this plugin AGPL-3.0-only; VT and `vtherm_api` MIT; SmartPI
  Apache-2.0; SAT GPL-3.0 (code never read).
