# Gen 1 Improvements

## Diagnosis
Since this is the first generation, there are no prior trajectories to analyze.
I identified common OSWorld failure patterns from the task specification and the
harness architecture review:

1. **Budget exhaustion incorrectly declares DONE** — when the executor runs out
   of internal steps, it was setting `ExecutorDecision.DONE`, telling the verifier
   "task complete" when the executor actually gave up. This could cause the
   verifier to skip thorough checking.

2. **No hard "save before done" enforcement** — the executor prompt has guidance
   about saving files but no mandatory pre-done checklist. Many OSWorld tasks
   fail because the agent performs the work but never saves the file to disk.

3. **Verifier may use stale screenshots** — the verifier receives a screenshot at
   initialization but isn't forced to take a fresh one before submitting its
   verdict. A stale screenshot could lead to incorrect pass/fail decisions.

4. **Sparse knowledge bank** — the preseeded knowledge lacked specific patterns
   for the subset tasks (Trash recovery, SSH user creation, Chrome settings).

5. **Verifier treats executor FAIL as "infeasible"** — when the executor declares
   failure, the verifier prompt frames it as "the executor thinks this is
   INFEASIBLE" even when the executor simply ran out of budget or couldn't
   complete a doable task.

## Changes

### main.py
- **Budget exhaustion now sets `ExecutorDecision.FAIL`** instead of `DONE`,
  so the verifier knows the executor did NOT claim success.
- **When verifier says DONE but executor said FAIL, trust the verifier** —
  the previous code set Phase.FAILED in this case, which is contradictory.
  Now it sets Phase.DONE, trusting the verifier's actual VM inspection over
  the executor's self-assessment.

### prompts.py — Executor prompt (CONSOLIDATED_EXECUTOR_SYSTEM_PROMPT)
- **Added MANDATORY PRE-DONE CHECKLIST** with 6 concrete items:
  1. Save every open file (Ctrl+S)
  2. Verify files are on disk (read_file / stat)
  3. Close and reopen every GUI app that owns a modified file
  4. Take a final screenshot
  5. Check for unsaved dialogs
  6. Confirm all milestones are addressed
- This checklist is presented as a hard rule that must be satisfied before
  calling `done`.

### prompts.py — Verifier prompt (VERIFIER_SYSTEM_PROMPT)
- **Made screenshot mandatory before every verdict** — the WORKFLOW section
  now says "MANDATORY: Call `screenshot` before EVERY submit_verdict call"
- **Added file freshness check** — verifier must check mtime of task-relevant
  files to confirm they were actually saved by this task run
- **Added unsaved work check** — verifier should run `lsof` to check for
  open file handles from GUI apps
- **GUI vs DISK CONSISTENCY** section now applies to ALL tasks, not just
  those explicitly involving GUI apps

### agent_verifier.py
- **Auto-captures screenshot in `_handle_submit_verdict`** — when the verifier
  submits its verdict, the handler now takes a fresh screenshot automatically
  as a safety net, even if the verifier forgot to call `screenshot` explicitly.
- **Improved initial prompt for FAIL executor actions** — now says "failed to
  complete" instead of just "believes task is INFEASIBLE", giving the verifier
  better context to distinguish between "gave up" and "truly impossible".

### knowledge.py
- Added environment facts: Desktop path, Trash paths
- Added file safety reminders: save, close/reopen, correct path/format
- Added common save mistake patterns
- Added Trash recovery patterns (shell and GUI methods)
- Added SSH user creation patterns (useradd, passwd, sshd_config, Match User)
- Added Chrome search engine change pattern with verification command
- Added Chrome desktop shortcut creation pattern
- Added Chrome clear browsing data pattern
- Added LibreOffice-specific save guidance (format matching)

### agent_executor.py
- No functional changes — kept structurally identical (same dispatch table,
  same handlers, same class interface). The improvements are all in the prompt.

## Expected Impact
These changes target the highest-frequency failure modes in OSWorld:
- **Unsaved files** → addressed by mandatory pre-done checklist + verifier freshness check
- **Stale app state** → addressed by close/reopen requirement in checklist
- **Verifier missing failures** → addressed by mandatory screenshot + auto-capture
- **Budget exhaustion confusion** → addressed by correct FAIL vs DONE signaling
- **Missing domain knowledge** → addressed by enriched knowledge bank
