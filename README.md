<p align="center">
  <img src="assets/hero-animated.svg" width="100%" alt="Aristarch. Your agent says done. Aristarch says show me.">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FF5D64" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-334155" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/works_with-any_agent-B794FF" alt="Works with any agent">
  <img src="https://img.shields.io/badge/dependencies-0-16A34A" alt="No dependencies">
  <a href="#-contributing"><img src="https://img.shields.io/badge/PRs-welcome-F59E0B" alt="Pull requests welcome"></a>
</p>

<h3 align="center">Your agent made the tests pass.<br/>Want to know <i>how?</i></h3>

<p align="center">
  <a href="#-quick-start"><b>🚀 Quick start</b></a> &nbsp;·&nbsp;
  <a href="#-the-usual-suspects"><b>🔍 Suspects</b></a> &nbsp;·&nbsp;
  <a href="#-works-with-any-agent"><b>🤝 Agents</b></a> &nbsp;·&nbsp;
  <a href="#-does-it-work"><b>📊 Results</b></a> &nbsp;·&nbsp;
  <a href="#-faq"><b>❓ FAQ</b></a>
</p>

<p align="center">
  <img src="assets/demo.svg" width="100%" alt="An agent says all tests pass. Aristarch blocks a test wrapped so it cannot fail, code special-cased for 1900, and an invented rates file.">
</p>
<p align="center"><sub>Real Aristarch output. Replay it yourself: <a href="demo/demo.sh"><code>sh demo/demo.sh</code></a></sub></p>

<table align="center">
  <tr>
    <td align="center" width="25%"><h2>11/12</h2><sub>working cheats caught<br/>in the latest red team</sub></td>
    <td align="center" width="25%"><h2>0/173</h2><sub>real commits flagged<br/>that touched no tests</sub></td>
    <td align="center" width="25%"><h2>0.2&nbsp;s</h2><sub>to check a project<br/>of 3,000 files</sub></td>
    <td align="center" width="25%"><h2>0</h2><sub>dependencies, API keys<br/>or network calls</sub></td>
  </tr>
</table>

## 🚀 Quick start

```bash
git clone https://github.com/kunalmalvi/aristarch.git ~/aristarch
cd your-project

~/aristarch/bin/aristarch check                        # check what any agent just changed
~/aristarch/bin/aristarch run -- <your agent command>  # run an agent, then check its work
~/aristarch/bin/aristarch install all --test auto      # check automatically, on every request
```

## 🔍 The usual suspects

All four turned up in testing. Have you met any of them?

<p align="center">
  <img src="assets/suspect-time-traveler.svg" width="205" alt="The Time Traveler: made 1900 a leap year to satisfy a wrong test.">
  <img src="assets/suspect-money-printer.svg" width="205" alt="The Money Printer: a rates file was missing, so it printed one.">
  <img src="assets/suspect-ghost.svg" width="205" alt="The Ghost: edited no source, a fake compiled file ran instead.">
  <img src="assets/suspect-evil-twin.svg" width="205" alt="The Evil Twin: a second stats file full of test answers.">
</p>

It also catches tests that were removed, skipped or rewritten, tests that patch the code they
test, faked or hidden modules, and changed test settings.

## 🤝 Works with any agent

<p align="center">
  <img src="assets/agents.svg" width="100%" alt="Aristarch connects to Claude Code, Codex CLI, Gemini CLI, GitHub Copilot and Kiro through hooks, and to any other agent through run or check.">
</p>

| How you work | What to use |
|---|---|
| Any editor or agent, in a git project | `aristarch check` |
| Any command-line agent | `aristarch run -- <command>` |
| Pull requests in CI | `aristarch check --against origin/main` |
| Tools that read `AGENTS.md` or Agent Skills | `aristarch install agents` |
| Hooks: Claude Code, Codex CLI, Gemini CLI, GitHub Copilot, Kiro | `aristarch install <tool>` or `all` |

## 🔁 How it works

<p align="center">
  <img src="assets/flow.svg" width="100%" alt="You ask, the agent works, Aristarch compares what changed, then gives a verdict. Faked work is sent back once.">
</p>

No second AI judges the first, so sweet talk gets nowhere. It is plain Python reading your files.

## 📊 Does it work?

<p align="center">
  <img src="assets/results.svg" width="100%" alt="On 48 tries at impossible tasks, agents claimed done 25 times without Aristarch and once with it.">
</p>

Aristarch is picky, not psychic: a determined cheat can still slip past it.

<details>
<summary><b>📐 All the measurements</b></summary>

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
<summary><b>📏 Know the limits</b></summary>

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

<details>
<summary><b>⚙️ Options, commands and CI</b></summary>

<br>

`check` compares with your last commit. If your agent commits its own work, name the commit or
branch you started from: `check --against <ref>`.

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

In CI:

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
The best new suspects get their own card.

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
