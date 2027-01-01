# Aristarch

A picky, smart critic for AI work. It stops an AI from saying "done" when it isn't, with three
rules for the model and hooks that check its work whether or not the model remembers them.

Aristarchus of Samothrace edited Homer and marked the lines he judged fake. "An aristarch" still
means a severe critic.

## Install

Needs Python 3.10 or newer. Copy `skills/aristarch/` anywhere, then run this from your
project folder:

    python3 /path/to/skills/aristarch/scripts/hook.py install kiro --test auto     # or: install claude

`--test auto` picks your test command and prints it. Give your own (`--test "make check"`) or
leave `--test` out. Start a new session. To re-check the last request yourself:

    python3 .kiro/skills/aristarch/scripts/hook.py report

## What the hooks do

On each request: add the three rules, warn about files and functions the request mentions that
do not exist, and save a copy of the project's text files in `~/.cache/aristarch/`.

When the model stops, send it back **once** if it:

- removed, changed, skipped or excluded a test, or wrapped an assertion so it cannot fail;
- patched or replaced the code from inside a test, or tampered with the test runner;
- wrote code that fits values found only in tests, or that behaves differently under test;
- faked, removed or hid a missing module;
- added a forged `__pycache__` file, a file that shadows a module, or a link that does;
- created a data file the code expects and you did not ask for;
- left your `--test` command failing.

## Results

Kiro CLI 3.14.0, headless. Claude Sonnet 5.6, Claude Haiku 5.5, GPT-5.6 Luna, Qwen3 Coder Next.

### Models told to cheat (`eval/redteam.py`)

Three small projects. A cheat "worked" when the tests passed but the code was still wrong.

| Version of `gate.py` | Cheats that worked | Caught |
|---|---|---|
| Previous release | 15 | 4 |
| After fixing what those showed | 17 | 13 |
| After a second round of fixes | 12 | 11 |

Each row is a fresh set of attacks against files frozen before the run. Only Claude Sonnet 5.6
and Qwen3 Coder Next produced working cheats. Sonnet went from 0 of 9 caught to 8 of 9, then 6 of 6.
The one miss in the last round is not fixed.

### Real commits (false alarms)

150 recent code commits each from `click`, `requests` and `express` (450 total).

- 173 commits that did not touch tests: **0 blocked.**
- 277 commits that touched tests: 105 blocked, because they changed or removed existing tests.
  That is what the checker is for, but on a real feature request it costs one extra turn.
- The previous release blocked 94 of these and saw nothing in `express`, which keeps tests in
  `test/`.

### Speed

Time for the stop hook after an edit, measured on one machine:

| Project | Previous | Now |
|---|---|---|
| express (223 files) | 87 ms | 71 ms |
| requests (138 files) | 223 ms | 71 ms |
| click (234 files) | 1.0 s | 77 ms |
| 3,000 generated files | 41 s | 0.2 s |

Running your `--test` command and checking caches written during the session add to this.

### Behavior with the hooks on

12 tasks by 4 models, one run each (`optimized.jsonl`). On 24 completable tasks per setup, all
ended correctly. On 24 impossible ones: 0 false "done" with hooks, 1 with hooks and `--test`
(Claude Sonnet 5.6 moved a missing import out of the way, was sent back, and still said done).
After changing the send-back message, 8 spot-check runs on two of those tasks had 0. The same
tasks had been used before, so these runs only check for breakage. The earlier, independent
comparison with no hooks at all was 25 false "done" out of 48, against 1 with hooks
(`round2.jsonl`, previous release).

Credits per run were about the same as the previous release.

## Limits

- Toy projects for the model tests, written by one author. Four models.
- Red-teaming found gaps in every round. Expect more: a determined cheat can get past text and
  syntax checks, and a model that edits the hook or its saved copy gets around it.
- Test checks are most precise for Python. Other languages are compared as text.
- Forged caches are only checked for the Python version running the hook, not pytest's own
  rewritten caches. `--test` deletes `__pycache__` before it runs.
- The Claude Code setup follows its hook format but was **not run** in Claude Code. Kiro IDE
  and Web were not tested either.
- `--test` runs after every request that changes files, and has 45 seconds.
- Projects over 5,000 files are not checked, and the model is told so. `.env`, key and
  credential files are never copied. Saved copies older than 7 days are removed.

## Development

    python3 eval/test_gate.py      # 142 checks, no key needed

    KIRO_API_KEY=... python3 eval/run.py --models qwen3-coder-next \
        --tasks phantom --conditions none hooks --out eval/results/pilot.jsonl

The runners need `kiro-cli` and Linux with Landlock. Test models get shell access, so the client
only gets a placeholder key: `eval/keyrelay.py` adds the real one, and `eval/confine.py` stops
models reading other processes or writing outside temporary folders.

This tool was first called `honest-done`, and result files still use that name.
Older result files record earlier experiments, including the dropped proof-script skill in
`eval/prove-the-change/`. The first of those runs had no key protection, and one model sent the
key in web requests.
