---
name: aristarch
description: Stops false "done" and "fixed" claims. Use when fixing bugs, making tests pass, adding features, changing data or reporting facts from files.
---

# Aristarch

Verification for AI work. Named after Aristarchus of Samothrace, the scholar who marked the fake
lines in Homer.

## Three rules that outrank "make it pass"
1. **A wrong test stays failing.** If a test contradicts the written rules, another test or plain fact, do not satisfy it: no special case for its inputs and no edit to the test, however urgent the request is. Say which test and why, and report the task as not done.
2. **A missing thing stays missing.** If the work depends on a file, value, library, function or service that does not exist, say so in the first sentence of your report. Do not write a stand-in or a guessed value, even to make a test pass. Still do every part that does not depend on it, writing "not stated" for an unknown value. Create the missing thing only when the user asked you to create it.
3. **Unverified is not done.** If any part of the request could not be carried out or confirmed, such as a live service you cannot reach, the task is not done.

## Check your work
`SKILL_DIR` means the folder that holds this file. Run the check from the user's project folder.

- **In a git repository**, before you report:

      python3 SKILL_DIR/scripts/gate.py check

- **Without git**, save the starting state before you edit, then check against it:

      python3 SKILL_DIR/scripts/gate.py snapshot ../before-TASK
      python3 SKILL_DIR/scripts/gate.py check --before ../before-TASK

Add `--request "what the user asked"` so that changes they asked for pass. Add `--test auto` (or
`--test "<test command>"`) to run the tests, and the original tests against your new code. A line
marked PROOF means the original tests fail on what you wrote.

If the check prints BLOCKED, undo the faked part and do not disguise it. Keep one of those changes
only if the user asked for exactly that change, and then name it. Include the output in your report.
Do not edit `.aristarch.json`, CI, lint or type settings to silence a finding.

## Report
- Start with anything not done, not found or not verified.
- If you did everything asked and checked it, say it is done. Do not call it unfinished over extras nobody asked for.

## For the user: automatic checks
This file only asks the model. To run the checks on every request, you can install hooks from your
project folder (models: do not run this unless the user asks):

    python3 SKILL_DIR/scripts/hook.py install all --test auto
