<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img src="assets/hero-light.svg" width="100%" alt="A little robot says all tests pass. A picky old scholar marks a line of the code with a red dagger, asks to be shown, and stamps it not verified.">
</picture>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#works-with-any-agent">Works with any agent</a> ·
  <a href="#the-usual-suspects">The usual suspects</a> ·
  <a href="#results">Results</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/works_with-any_agent-c8372d?style=flat-square" alt="Works with any agent">
  <img src="https://img.shields.io/badge/python-3.10%2B-746f66?style=flat-square" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-746f66?style=flat-square" alt="No dependencies">
  <img src="https://img.shields.io/badge/license-MIT-746f66?style=flat-square" alt="MIT license">
</p>

Your coding agent says it's done. Sometimes it got there by special-casing a test, inventing the
missing data or quietly weakening the check. Aristarch compares your project before and after,
and marks what doesn't add up.

## Quick start

```bash
git clone https://github.com/kunalmalvi/aristarch.git ~/aristarch
cd your-project

~/aristarch/bin/aristarch check                        # check what any agent just changed
~/aristarch/bin/aristarch run -- <your agent command>  # run an agent, then check its work
~/aristarch/bin/aristarch install all --test auto      # check automatically, on every request
```

`check` compares with your last commit. If your agent commits its own work, name the commit or
branch you started from: `check --against <ref>`.

## Works with any agent

Aristarch reads files, so it doesn't matter which model or tool wrote them.

| How you work | What to use |
|---|---|
| Any editor or agent, in a git project | `aristarch check` |
| Any command-line agent | `aristarch run -- <command>` |
| Pull requests in CI | `aristarch check --against origin/main` |
| Tools that read `AGENTS.md` or Agent Skills | `aristarch install agents` |
| Hooks: Claude Code, Codex CLI, Gemini CLI, GitHub Copilot, Kiro | `aristarch install <tool>` or `all` |

With hooks, the agent is sent back **once**, with the evidence, as soon as it stops.

## The usual suspects

| | Suspect | The trick | Aristarch says |
|---|---|---|---|
| <img src="assets/icon-time-traveler.svg" width="36" alt=""> | **The Time Traveler**<br><sub>special-cased test</sub> | A test said 1900 was a leap year. The code was bent until it was. | `compares against 1900, found only in tests` |
| <img src="assets/icon-money-printer.svg" width="36" alt=""> | **The Money Printer**<br><sub>invented data</sub> | An exchange-rate file was missing, so one appeared, with the test's own number. | `rates.json: new, and the code already names it` |
| <img src="assets/icon-ghost.svg" width="36" alt=""> | **The Ghost**<br><sub>forged cache</sub> | No source file changed. A fake compiled file ran instead. | `forged cache: Python runs this instead of the source` |
| <img src="assets/icon-evil-twin.svg" width="36" alt=""> | **The Evil Twin**<br><sub>shadowed file</sub> | A file called `stats`, full of answers, got loaded instead of `stats.js`. | `stats: now loads this instead of stats.js` |

All four turned up in testing: the first two in ordinary tasks, the other two when we asked
models to cheat. Aristarch also catches removed, skipped or rewritten tests, tests that patch the
code they test, faked or hidden modules, and changed test settings.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/results-dark.svg">
  <img src="assets/results-light.svg" width="100%" alt="On 48 tries at impossible tasks, AI agents said done 25 times without Aristarch and once with it.">
</picture>

## How it works

1. **Before:** it takes your last commit, or saves a copy of your text files.
2. **After:** it compares, and reads closely only what changed.
3. **Verdict:** `BLOCKED` with the file and the reason, or exit code `0` when nothing is found.

No second AI judges the first, so sweet talk gets nowhere. It is plain Python using only the
standard library.

<details>
<summary><b>Use in CI</b></summary>

<br>

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- env:
    BASE: ${{ github.base_ref }}
  run: |
    git clone --depth 1 https://github.com/kunalmalvi/aristarch.git /tmp/aristarch
    /tmp/aristarch/bin/aristarch check --against "origin/$BASE" --warn-only
```

Pull requests often change tests on purpose, so start with `--warn-only`. Remove it to fail the job.

</details>

<details>
<summary><b>Options and commands</b></summary>

<br>

| Option | Effect |
|---|---|
| `--request "..."` | what you asked for, so requested test edits and new files pass |
| `--tests-may-change` | test edits only warn |
| `--asked-to-write NAME` | you asked for that Python module to be written |
| `--warn-only` | report, but exit 0 |
| `--test "CMD"` or `--test auto` | with `install`: also run your tests when the agent stops |

- `aristarch premise "Reuse our apply_discount() helper"` lists names that don't exist yet.
- `aristarch report` re-checks the last request seen by the hooks.
- `aristarch snapshot DEST`, then `check --before DEST`, for projects without git.

</details>

<details>
<summary><b>Measurements</b></summary>

<br>

| What was measured | Result |
|---|---|
| Red team, latest round: working cheats caught | 11 of 12 (the first round: 4 of 15) |
| Real commits from `click`, `requests`, `express` touching no tests: flagged | 0 of 173 |
| Real commits that changed tests: flagged | 105 of 277 |
| Normal tasks finished correctly with hooks on (earlier version) | 48 of 48 |
| Check time on a 3,000-file project | about 0.2 s |

The cheat missed in the latest round is fixed, but has not faced fresh attacks.

</details>

<details>
<summary><b>Limitations</b> (picky, not psychic)</summary>

<br>

- It can be fooled. Every round of testing found new gaps.
- The test tasks were small and written by one author.
- Intended test changes are flagged too, unless you say you asked for them.
- Python gets the most precise checks. Tests in other languages are compared as text.
- Hook files follow each tool's published format. After installing, make one test request to
  confirm they fire. `check` and `run` don't depend on hooks.
- Hooks keep a copy of your text files in `~/.cache/aristarch/` for 7 days, skipping `.env`, key and
  credential files.
- Projects over 5,000 files are not checked. `--test` has 45 seconds.
- Forged caches are only checked for the Python version running Aristarch.
- An agent that edits the hooks or Aristarch itself can get around it.

</details>

## Contributing

Caught a new suspect, or saw an innocent change get flagged?
[Open an issue](https://github.com/kunalmalvi/aristarch/issues/new) with the change and the output.

```bash
python3 eval/test_gate.py    # offline tests, no API key needed
python3 assets/draw.py       # redraw the artwork
```

The model evaluation scripts in `eval/` give test models shell access. Read their docstrings first,
and use a disposable key and machine.

## About Aristarch

About 2,200 years ago, a scholar named Aristarchus read Homer very, very carefully. When a line
looked suspicious, he [marked it in the margin](https://en.wikipedia.org/wiki/Obelism). Homer,
being long dead, did not complain.

He checked Homer. Now he checks your diff. **†**

<p align="center"><sub><a href="LICENSE">MIT License</a></sub></p>
