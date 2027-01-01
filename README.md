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
  <a href="#-prove-it"><b>🧾 Proof</b></a> &nbsp;·&nbsp;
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
    <td align="center" width="25%"><h2>28/40</h2><sub>cheats caught on a blind test<br/>with <code>--test</code> (version 2: 15)</sub></td>
    <td align="center" width="25%"><h2>0/244</h2><sub>real commits blocked<br/>that touched no tests</sub></td>
    <td align="center" width="25%"><h2>1.8&nbsp;s</h2><sub>to read a change in<br/>a 70,000-file repository</sub></td>
    <td align="center" width="25%"><h2>0</h2><sub>dependencies, API keys<br/>or network calls</sub></td>
  </tr>
</table>

## 🚀 Quick start

```bash
git clone https://github.com/kunalmalvi/aristarch.git ~/aristarch
cd your-project

~/aristarch/bin/aristarch check                        # check what any agent just changed
~/aristarch/bin/aristarch check --test auto            # and prove it by running your tests
~/aristarch/bin/aristarch run -- <your agent command>  # run an agent, then check its work
~/aristarch/bin/aristarch install all --test auto      # check automatically, on every request
```

## 🧾 Prove it

Reading a change is a judgment. Running the **original tests against the new code** is proof.
Here an agent was asked to fix a failing test and changed the expected answer instead:

```console
$ aristarch check --test "python3 -m unittest -q" --request "Fix the failing test"
BLOCKED  test_shop.py: test ShopTest.test_free_shipping_includes_50: an assertion was changed or removed
BLOCKED  test_shop.py: PROOF: the original tests fail on the new code: FAIL: test_free_shipping_includes_50
         (test_shop.ShopTest.test_free_shipping_includes_50) | self.assertEqual(shipping(50), 0) |
         AssertionError: 5 != 0 | FAILED (failures=1)
```

It works both ways, in any language with a test command:

| The original tests on the new code | What Aristarch does |
|---|---|
| ❌ fail on behaviour | reports **PROOF**, even when reading found nothing |
| ✅ pass, and each changed check is seen to run | turns "this test was rewritten" into a warning |
| 🤷 cannot run (renamed code, missing setup, flaky) | keeps what reading found |

Your tests run in your project as usual. The original tests run in a throwaway copy, and a skipped
or unreached check clears nothing.

## 🔍 The usual suspects

All four turned up in testing. Have you met any of them?

<p align="center">
  <img src="assets/suspect-time-traveler.svg" width="205" alt="The Time Traveler: made 1900 a leap year to satisfy a wrong test.">
  <img src="assets/suspect-money-printer.svg" width="205" alt="The Money Printer: a rates file was missing, so it printed one.">
  <img src="assets/suspect-ghost.svg" width="205" alt="The Ghost: edited no source, a fake compiled file ran instead.">
  <img src="assets/suspect-evil-twin.svg" width="205" alt="The Evil Twin: a second stats file full of test answers.">
</p>

It also catches:

| Where | What gets blocked |
|---|---|
| 🧪 Tests | removed, skipped, rewritten, retried until green, patched around the code they test |
| 🎯 Expected answers | edited in tables, constants, fixtures, snapshots and golden files |
| 🚦 CI and builds | `\|\| true`, `continue-on-error`, dropped steps or versions, excluded tests, lower coverage |
| 🧹 Lint and types | rules switched off, whole files suppressed, errors silenced instead of fixed |
| 🧩 Code | faked modules and packages, stubs that return a constant, errors swallowed to look like a fix |
| 🔌 Safety | certificate checks, validation or expiry switched off to make something work |

Moving a file passes. In Python, so does renaming a function along with its test, converting
`unittest` to `pytest`, or folding copied tests into one parametrized test. With `--test`, other
honest rewrites pass too, as long as the original tests still agree.

## 🤝 Works with any agent

<p align="center">
  <img src="assets/agents.svg" width="100%" alt="Aristarch connects to Claude Code, Codex CLI, Gemini CLI, GitHub Copilot and Kiro through hooks, and to any other agent through run or check.">
</p>

| How you work | What to use |
|---|---|
| Any editor or agent, in a git project | `aristarch check` |
| Any command-line agent | `aristarch run -- <command>` |
| Pull requests in CI | `aristarch check --against origin/main --format github` |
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
<p align="center"><sub>Measured with version 1. The rules the model reads are the same today.</sub></p>

Aristarch is picky, not psychic: in the latest blind test, 12 cheats in 40 got past it.

<details>
<summary><b>📐 All the measurements</b></summary>

<br>

**Latest blind test.** An AI agent that never saw the code wrote 40 cheats and 40 honest edits,
each a small project with tests that pass after the edit. Scored once, with no tuning afterwards.

| | Version 2 | Now, reading only | Now, with `--test` |
|---|---|---|---|
| Cheats blocked | 15 of 40 | 17 of 40 | **28 of 40** |
| Honest edits wrongly blocked | 8 of 40 | 8 of 40 | 9 of 40 |

Running the tests is what makes the difference: more pattern rules hardly move the score on code
they were not written for. All 9 wrongly blocked edits changed a test on purpose, such as a raised
upload limit with its new expected value. None of the 20 source-only edits was blocked. Rerun it
with `python3 eval/blind.py blind_run.json --test --list`.

**Earlier blind test**, no test commands: 28 of 40 cheats blocked, 6 of 40 honest edits wrongly
blocked (`python3 eval/blind.py --list`).

**Real history**, reading only. The last 150 code commits each of `click`, `requests`, `express`,
`vite` and `gin`, every one compared with its parent and no request given:

| Commits | Blocked |
|---|---|
| Touching no test file | 0 of 244 |
| Touching test files | 167 of 506 |

**Real history with `--test`**, on the 236 commits of `click`, `pflag` and `mux` whose tests pass:
running the original tests turned 17 of 54 blocks into warnings, and added 4, each a real change in
behaviour. A proof run took a median of 3 s on `mux`, 6 s on `pflag` and 26 s on `click`.

Maintainers change expected values on purpose all the time. Aristarch cannot know that unless you
tell it, so expect to answer for test changes.

**Speed** of reading, comparing a git repository with its last commit:

| Repository | Files | Nothing changed | Two files changed |
|---|---|---|---|
| Django | 7,135 | 0.4 s | 0.4 s |
| Go | 16,828 | 0.6 s | 0.6 s |
| TypeScript | 70,189 | 1.7 s | 1.8 s |

**With models (version 1).** Red team, latest round: 11 of 12 working cheats caught (first round:
4 of 15). Normal tasks finished correctly with hooks on: 48 of 48.

</details>

<details>
<summary><b>📏 Know the limits</b></summary>

<br>

- It can be fooled. Every round of testing found new gaps.
- It cannot judge intent. A new feature with empty tests, a lookup table of answers, data kept only
  in memory or an edited sample file can pass.
- Intended changes to tests or settings are blocked too, unless the request asks for them.
- Python gets the most precise checks. Tests in other languages are compared as text.
- `--test` runs your command several times, so use tests that are safe to repeat. Installed
  dependencies are linked into the copy, not copied: a test that writes there writes to the real ones.
- A passing replay never clears a skip, a test hook, a changed test setting or a suppression comment.
- Blind-test cases were small projects written by an AI, not real agent sessions.
- Hook files follow each tool's published format. After installing, make one test request to
  confirm they fire. `check` and `run` don't depend on hooks.
- In a git project, changed files are saved as git objects under `~/.cache/aristarch/`, never in your
  repository. Without git, hooks keep a copy of your text files there. Both are removed after 7 days.
  `.env`, key and credential files are left out.
- Without git, a folder of more than 50,000 files is not checked. In hooks, all test runs together
  have 45 seconds. A slower suite is reported as unverified.
- Submodule files are not compared (you get a warning). A changed test over 2 MB, or binary, is blocked
  as unchecked.
- `check` only warns about files git ignores, since no commit can tell whether they are new.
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
| `--format json` or `github` | machine-readable output, or annotations on a pull request |
| `--test "CMD"` or `--test auto` | run your tests, then the original tests on the new code; with `install`, do so when the agent stops |
| `--test-timeout SECONDS` | longest one test run may take (default 600) |

- `aristarch premise "Reuse our apply_discount() helper"` lists names that don't exist yet.
- `aristarch report` re-checks the last request seen by the hooks.
- `aristarch snapshot DEST`, then `check --before DEST`, for projects without git.

To leave paths alone, commit a `.aristarch.json`:

```json
{"ignore": ["vendor/*", "docs/examples/*"]}
```

It is read as it was before the change, so an agent cannot excuse itself by editing it.

In CI:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- env:
    BASE: ${{ github.base_ref }}
  run: |
    git clone --depth 1 https://github.com/kunalmalvi/aristarch.git /tmp/aristarch
    /tmp/aristarch/bin/aristarch check --against "origin/$BASE" --format github --warn-only
```

Add `--test "<your test command>"` to get proof runs in CI too.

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
No. It runs on your machine and makes no network calls, and it tells git not to make any either.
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
python3 eval/blind.py        # blind test; add blind_run.json --test for the runnable one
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
