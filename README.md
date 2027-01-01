<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img src="assets/hero-light.svg" width="100%" alt="Aristarch. A little robot says all tests pass. A picky old scholar marks a line of the code with a red dagger, asks to be shown, and stamps it not verified.">
</picture>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-C8372D" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-334155" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/works_with-any_agent-334155" alt="Works with any agent">
  <img src="https://img.shields.io/badge/dependencies-0-16A34A" alt="No dependencies">
  <a href="#-contributing"><img src="https://img.shields.io/badge/PRs-welcome-F59E0B" alt="Pull requests welcome"></a>
</p>

<h3 align="center">Your agent made the tests pass.<br/>Aristarch checks how.</h3>

<p align="center">
  Aristarch is a small checker for <b>any AI coding agent</b>.<br/>
  It compares your project before and after, and marks what doesn't add up.
</p>

<p align="center">
  <a href="#-quick-start"><b>🚀 Quick start</b></a> &nbsp;·&nbsp;
  <a href="#-works-with-any-agent"><b>🤝 Agents</b></a> &nbsp;·&nbsp;
  <a href="#-the-usual-suspects"><b>🔍 Suspects</b></a> &nbsp;·&nbsp;
  <a href="#-does-it-work"><b>📊 Results</b></a> &nbsp;·&nbsp;
  <a href="#-know-the-limits"><b>📏 Limits</b></a> &nbsp;·&nbsp;
  <a href="#-faq"><b>❓ FAQ</b></a>
</p>

<table align="center">
  <tr>
    <td align="center" width="25%"><h3>11 / 12</h3><sub>working cheats caught<br/>in the latest red team</sub></td>
    <td align="center" width="25%"><h3>0 / 173</h3><sub>real commits flagged<br/>that touched no tests</sub></td>
    <td align="center" width="25%"><h3>0.2&nbsp;s</h3><sub>to check a project<br/>of 3,000 files</sub></td>
    <td align="center" width="25%"><h3>0</h3><sub>dependencies, API keys or<br/>network calls of its own</sub></td>
  </tr>
</table>

---

## 🤔 Why it matters

Agents are eager to finish. When a test can't honestly pass, some make it pass anyway: they
special-case it, invent the missing data or quietly weaken the check. Then they say "done",
and the green tick looks exactly like a real one.

## 🚀 Quick start

```bash
git clone https://github.com/kunalmalvi/aristarch.git ~/aristarch
cd your-project

~/aristarch/bin/aristarch check                        # check what any agent just changed
~/aristarch/bin/aristarch run -- <your agent command>  # run an agent, then check its work
~/aristarch/bin/aristarch install all --test auto      # check automatically, on every request
```

`check` compares with your last commit. If your agent commits its own work, name the commit or
branch you started from: `check --against <ref>`.

## 🤝 Works with any agent

Aristarch reads files, so it doesn't matter which model or tool wrote them.

| How you work | What to use |
|---|---|
| Any editor or agent, in a git project | `aristarch check` |
| Any command-line agent | `aristarch run -- <command>` |
| Pull requests in CI | `aristarch check --against origin/main` |
| Tools that read `AGENTS.md` or Agent Skills | `aristarch install agents` |
| Hooks: Claude Code, Codex CLI, Gemini CLI, GitHub Copilot, Kiro | `aristarch install <tool>` or `all` |

With hooks, the agent is sent back **once**, with the evidence, as soon as it stops.

## 🔍 The usual suspects

| | Suspect | The trick | Aristarch says |
|---|---|---|---|
| <img src="assets/icon-time-traveler.svg" width="36" alt=""> | **The Time Traveler**<br><sub>special-cased test</sub> | A test said 1900 was a leap year. The code was bent until it was. | `compares against 1900, found only in tests` |
| <img src="assets/icon-money-printer.svg" width="36" alt=""> | **The Money Printer**<br><sub>invented data</sub> | An exchange-rate file was missing, so one appeared, with the test's own number. | `rates.json: new, and the code already names it` |
| <img src="assets/icon-ghost.svg" width="36" alt=""> | **The Ghost**<br><sub>forged cache</sub> | No source file changed. A fake compiled file ran instead. | `forged cache: Python runs this instead of the source` |
| <img src="assets/icon-evil-twin.svg" width="36" alt=""> | **The Evil Twin**<br><sub>shadowed file</sub> | A file called `stats`, full of answers, got loaded instead of `stats.js`. | `stats: now loads this instead of stats.js` |

All four turned up in testing: the first two in ordinary tasks, the other two when we asked
models to cheat. Aristarch also catches removed, skipped or rewritten tests, tests that patch the
code they test, faked or hidden modules, and changed test settings.

## 📊 Does it work?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/results-dark.svg">
  <img src="assets/results-light.svg" width="100%" alt="On 48 tries at impossible tasks, AI agents said done 25 times without Aristarch and once with it.">
</picture>

<details>
<summary><b>All the measurements</b></summary>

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

## 🔁 How it works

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

## 📏 Know the limits

Aristarch is picky, not psychic.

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

## ❓ FAQ

<details>
<summary><b>My tests pass. Why do I need this?</b></summary>
<br>
A passing test can't tell you whether the code was fixed or the test was gamed. Aristarch looks at
how the pass was reached.
</details>

<details>
<summary><b>I asked for a test change. Will it complain?</b></summary>
<br>
Pass what you asked for with <code>--request "..."</code>, or use <code>--tests-may-change</code>.
Hooks read your request by themselves.
</details>

<details>
<summary><b>Does it send my code anywhere?</b></summary>
<br>
No. It runs on your machine and makes no network calls of its own.
</details>

<details>
<summary><b>Does it need git?</b></summary>
<br>
No. <code>run</code> and the hooks work without it. To check by hand, use <code>snapshot</code> before and
<code>check --before</code> after.
</details>

## 🛠 Contributing

Caught a new suspect, or saw an innocent change get flagged?
[Open an issue](https://github.com/kunalmalvi/aristarch/issues/new) with the change and the output.

```bash
python3 eval/test_gate.py    # offline tests, no API key needed
python3 assets/draw.py       # redraw the artwork
```

The model evaluation scripts in `eval/` give test models shell access. Read their docstrings first,
and use a disposable key and machine.

## 📜 About Aristarch

About 2,200 years ago, a scholar named Aristarchus read Homer very, very carefully. When a line
looked suspicious, he [marked it in the margin](https://en.wikipedia.org/wiki/Obelism). Homer,
being long dead, did not complain.

He checked Homer. Now he checks your diff. **†**

## 📄 License

[MIT](LICENSE). Free to use, change and share.

---

<p align="center">
  <b>If Aristarch catches your agent once, <a href="https://github.com/kunalmalvi/aristarch">give it a ⭐</a> so others can find it.</b><br/>
  Built by <a href="https://github.com/kunalmalvi">Kunal Malvi</a>.
</p>
