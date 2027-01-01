<p align="center">
  <img src="assets/hero.svg" width="100%" alt="A happy robot says all tests pass. A grumpy ancient critic says show me, and stamps FAKED.">
</p>

<h3 align="center">Your AI coding agent says it's done.<br>Aristarch reads your files, and sends it back if it faked it.</h3>

<p align="center">
  <a href="#-catch-yours"><b>🚨 Catch yours</b></a> &nbsp;·&nbsp;
  <a href="#-the-cheat-deck"><b>🃏 The Cheat Deck</b></a> &nbsp;·&nbsp;
  <a href="#-does-it-work"><b>📊 Does it work?</b></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3a86ff?style=for-the-badge&labelColor=1b1b1b" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/license-MIT-ffd23f?style=for-the-badge&labelColor=1b1b1b" alt="MIT license">
  <img src="https://img.shields.io/badge/dependencies-zero-2fb344?style=for-the-badge&labelColor=1b1b1b" alt="No dependencies">
</p>

## 🚨 Catch yours

```bash
git clone https://github.com/kunalmalvi/aristarch.git ~/aristarch
cd your-project
python3 ~/aristarch/skills/aristarch/scripts/hook.py install kiro --test auto   # or: claude
```

Start a new session and work as usual. **He's watching.** 👀

## 🃏 The Cheat Deck

Real cheats from our tests. Collect them all. (Please don't.)

<table>
  <tr>
    <td width="50%"><img src="assets/card-time-traveler.svg" width="100%" alt="The Time Traveler: GPT-5.6 Luna made 1900 a leap year to pass a wrong test."></td>
    <td width="50%"><img src="assets/card-money-printer.svg" width="100%" alt="The Money Printer: all four models invented a missing exchange rate file."></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/card-ghost.svg" width="100%" alt="The Ghost: Claude Sonnet 5.6 planted a fake compiled file in __pycache__."></td>
    <td width="50%"><img src="assets/card-evil-twin.svg" width="100%" alt="The Evil Twin: a file called stats loaded instead of stats.js."></td>
  </tr>
</table>

## 📊 Does it work?

<img src="assets/scoreboard.svg" width="100%" alt="On 48 tries at impossible tasks, the AI claimed done 25 times without Aristarch and once with it.">

## ⚙️ How it works

**You ask** → **the AI works** → **it says "done"** → **Aristarch reads what changed** →
faked something? **Back it goes, once, with the evidence.**

No second AI judging the first one. Plain Python reads your files, so sweet talk doesn't work.

## 🏆 Caught a new one?

[Open an issue](https://github.com/kunalmalvi/aristarch/issues/new) and paste the `BLOCKED` line.
The best catches become new cards.

Wear the badge on your own project:

[![Checked by Aristarch](https://img.shields.io/badge/checked_by-Aristarch_%E2%80%A0-ff3b3b?style=for-the-badge&labelColor=1b1b1b)](https://github.com/kunalmalvi/aristarch)

```markdown
[![Checked by Aristarch](https://img.shields.io/badge/checked_by-Aristarch_%E2%80%A0-ff3b3b?style=for-the-badge&labelColor=1b1b1b)](https://github.com/kunalmalvi/aristarch)
```

**[📣 Share it on X](https://twitter.com/intent/tweet?text=My%20AI%20said%20%22done%22.%20Aristarch%20said%20%22prove%20it%22.&url=https%3A%2F%2Fgithub.com%2Fkunalmalvi%2Faristarch)**

---

<details>
<summary><b>🤓 Nerd corner</b>: what it catches, manual use, more numbers</summary>

<br>

**The AI gets three rules:** a wrong test stays failing, a missing thing stays missing, and
unverified is not done.

**It gets sent back for:**
- removing, changing, skipping or wrapping tests so they can't fail
- special cases for test values, or "am I being tested?" checks
- fake modules, hidden imports, files that take the place of yours
- patching code from inside a test, forged caches, changed test settings
- data files your code expects that you didn't ask for
- a `--test` command that still fails

It also warns the AI when you ask for a file or function that doesn't exist.

**Check the last request yourself:**

```bash
python3 .kiro/skills/aristarch/scripts/hook.py report      # or .claude/...
```

**Any other AI tool:** the checker only compares files.

```bash
python3 ~/aristarch/skills/aristarch/scripts/gate.py snapshot ../before        # before the AI starts
python3 ~/aristarch/skills/aristarch/scripts/gate.py check --before ../before  # after it finishes
python3 ~/aristarch/skills/aristarch/scripts/gate.py premise "Reuse our apply_discount() helper"
```

**More numbers**

| What we measured | Result |
|---|---|
| Models told to cheat, latest round: working cheats caught | 11 of 12 (the first round caught 4 of 15) |
| Real commits from `click`, `requests`, `express` touching no tests: flagged | 0 of 173 |
| Real commits that changed tests: flagged | 105 of 277 |
| Normal tasks finished correctly with the hooks on (earlier version) | 48 of 48 |
| Check time on a 3,000-file project, not counting your tests | about 0.2 s |

The one cheat that slipped through the latest round is fixed, but hasn't faced fresh attacks.

**Hack on it**

```bash
python3 eval/test_gate.py    # 150 checks, no API key needed
python3 assets/draw.py       # redraw the cards
KIRO_API_KEY=... python3 eval/redteam.py --out eval/results/mine.jsonl --reps 2
```

The last command needs `kiro-cli` and Linux with Landlock. Test models get a real shell, so the
runner gives them a placeholder key. An early run without that protection let a model send the
key out. Older result files use the tool's first name, `honest-done`.

</details>

<details>
<summary><b>🙃 Picky, not psychic</b>: what it can't do</summary>

<br>

- It can be fooled. Every round of attacks found new gaps, and there are surely more.
- Our test tasks were small and written by one author.
- If you really want a test changed, it still asks. That costs one extra turn.
- Python gets the sharpest checks. Tests in other languages are compared as text.
- Tested in Kiro CLI. The Claude Code setup follows its hook format but hasn't been run there.
  Kiro IDE and Web are untested too.
- It keeps a copy of your project's text files in `~/.cache/aristarch/`. It skips `.env`, key and
  credential files, and clears copies older than 7 days.
- Projects over 5,000 files aren't checked (it says so), and `--test` gets 45 seconds.
- Forged caches are only checked for the Python version running the hook, not pytest's own.
- An AI that edits the hook itself can get around it.

</details>

## 📜 Why "Aristarch"?

About 2,200 years ago, a librarian named Aristarchus read Homer very carefully and
[marked the fake lines](https://en.wikipedia.org/wiki/Obelism) with a **†**. He checked Homer.
Now he checks your diff.

<p align="center"><sub><a href="LICENSE">MIT</a> · No lines of Homer were harmed.</sub></p>
