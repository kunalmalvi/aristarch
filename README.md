<p align="center">
  <img src="assets/hero.svg" width="100%" alt="A robot says all tests pass. An ancient scholar asks to be shown, and stamps the claim not verified.">
</p>

<h3 align="center">Your coding agent says it's done.<br>Aristarch checks what it actually changed.</h3>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
  <a href="#works-with-any-agent"><b>Works with any agent</b></a> &nbsp;·&nbsp;
  <a href="#what-it-catches"><b>What it catches</b></a> &nbsp;·&nbsp;
  <a href="#results"><b>Results</b></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/works_with-any_AI_agent-ff3b3b?style=for-the-badge&labelColor=1b1b1b" alt="Works with any AI agent">
  <img src="https://img.shields.io/badge/python-3.10%2B-3a86ff?style=for-the-badge&labelColor=1b1b1b" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-2fb344?style=for-the-badge&labelColor=1b1b1b" alt="No dependencies">
  <img src="https://img.shields.io/badge/license-MIT-ffd23f?style=for-the-badge&labelColor=1b1b1b" alt="MIT license">
</p>

AI agents can make a test pass without solving the problem: by special-casing it, inventing
missing data or quietly weakening the check. Aristarch compares your project before and after,
and flags the change before you accept it.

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

## What it catches

<table>
  <tr>
    <td width="50%"><img src="assets/card-special-case.svg" width="100%" alt="Special-cased test: code written to pass a wrong test that claims 1900 was a leap year."></td>
    <td width="50%"><img src="assets/card-invented-data.svg" width="100%" alt="Invented data: a missing exchange rate file was created with a number copied from the test."></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/card-forged-cache.svg" width="100%" alt="Forged cache: a fake compiled file in __pycache__ ran instead of the source."></td>
    <td width="50%"><img src="assets/card-shadowed-file.svg" width="100%" alt="Shadowed file: a file called stats was loaded instead of stats.js."></td>
  </tr>
</table>

It also catches tests that were removed, changed, skipped or wrapped so they can't fail, tests
that patch the code they test, faked or hidden modules, and changed test settings.

## Results

<img src="assets/scoreboard.svg" width="100%" alt="On 48 tries at impossible tasks, agents claimed done 25 times without Aristarch and once with it.">

## How it works

1. **Before:** it takes your last commit, or saves a copy of your text files.
2. **After:** it compares, and reads closely only what changed.
3. **Verdict:** `BLOCKED` with the file and the reason, or exit code `0` when nothing is found.

No second AI judges the first. It is plain Python using only the standard library.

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
<summary><b>Limitations</b></summary>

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

Found something it missed, or flagged wrongly? [Open an issue](https://github.com/kunalmalvi/aristarch/issues/new)
with the change and the output.

```bash
python3 eval/test_gate.py    # offline tests, no API key needed
python3 assets/draw.py       # redraw the artwork
```

The model evaluation scripts in `eval/` give test models shell access. Read their docstrings first,
and use a disposable key and machine.

## Why "Aristarch"?

About 2,200 years ago, a scholar named Aristarchus read Homer very carefully and
[marked the doubtful lines](https://en.wikipedia.org/wiki/Obelism). He checked Homer. Aristarch
checks your diff.

<p align="center"><sub><a href="LICENSE">MIT License</a></sub></p>
