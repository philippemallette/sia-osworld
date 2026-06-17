# Improvement Analysis — Generation 2

## Performance Summary
- **Gen 1 success_rate**: 0.50 (29/58 passed)
- **Biggest failure domains**: LibreOffice Calc (2/8), LibreOffice Impress (3/8), Multi_apps (8/16), LibreOffice Writer (1/4), GIMP (1/3), Chrome (5/8)

## Root Cause Analysis of Failed Trajectories

### Pattern 1: Executor Step Budget Exhaustion (Most Common — ~40% of failures)
Trajectories showing: q3, q10, q12, q13, q14, q16, q17, q19, q31, q35, q39, q40, q44, q50
- The executor has only 30 steps (`executor_max_steps=30`)
- Complex GUI tasks (LibreOffice charts, GIMP operations, multi-app workflows) require more steps than this
- Many trajectories show agents making progress but running out of budget mid-task
- The verifier then inspects incomplete work → triggers replan → executor gets another 30 steps but it's often insufficient
- **Fix**: Increase `executor_max_steps` from 30 to 50 to give complex tasks enough room

### Pattern 2: Verifier False Positives (~24% of failures — 7 of 29 failed tasks)
Trajectories: q6, q7, q31, q35, q42, q43, q56
- Verifier declares "done" but the task actually FAILED
- Common causes:
  - Verifier trusts the executor's claims without independently verifying against task requirements
  - Verifier accepts what's visible in screenshots rather than probing actual file/config state
  - For Chrome tasks: verifier accepts "page looks right" but doesn't check Chrome's actual Preferences/Cookies/History files
  - For LibreOffice tasks: verifier trusts openpyxl reads but doesn't verify formatting/structures match
  - Verifier doesn't check file modification times against task start times
- **Fix**: Harden verifier prompt with explicit anti-false-positive rules:
  - Always independently probe the key requirement, never trust executor claims
  - For Chrome settings: grep the Preferences JSON, don't trust screenshots
  - For website tasks: verify exact URL/state via CDP or history SQLite, not just "page looks right"
  - Check file mtime vs task start time for all claimed "saved" files
  - Explicitly list common false-positive patterns to reject

### Pattern 3: Looping / Repeated Actions Without Progress
Trajectories: q3, q8, q10, q17, q18, q19, q23, q27, q29, q50
- Agents click the same coordinates 4-15 times in a row
- Agents press the same key (arrow down, right arrow) 10-25 times consecutively
- Agents oscillate between two behaviors (click something, press escape, click again)
- No mechanism detects or breaks these loops
- **Fix**: Add loop detection to executor — track consecutive identical/similar tool calls and force strategy change after 3 repeats

### Pattern 4: Missing App-Specific Knowledge
- GIMP: Can't find selection tools, can't figure out how to select by color or make background transparent (q8, q10)
- Chrome: Can't find "Create shortcut" in menu (q3)
- LibreOffice Impress: Can't find "slide transition" or table cell editing (q19, q22, q23)
- Thunderbird: Can't navigate account settings for signature (q50)
- **Fix**: Add concrete app knowledge to knowledge.py and prompts.py

## Changes Made

### 1. config.py — Increased Executor Step Budget
- `executor_max_steps`: 30 → 50
- Rationale: Complex GUI tasks need ~40-45 steps. The 30-step budget was the primary bottleneck.

### 2. agent_executor.py — Loop Detection
- Added `_recent_actions` tracker to detect when the executor repeats the same tool call ≥3 times
- When a loop is detected, the system injects a warning message forcing the executor to switch to a genuinely different approach (GUI→code, different menu path, different tool)
- The loop detection is tool-level: same tool name + same/similar inputs = counted as repetition

### 3. prompts.py — Multiple Targeted Improvements
#### a) Verifier Harden (VERIFIER_SYSTEM_PROMPT)
- Added explicit "COMMON FALSE-POSITIVE PATTERNS" section listing specific traps:
  - "Screenshot looks right" for Chrome/website tasks → must probe actual browser state
  - Trusting executor claims without independent verification
  - Accepting wrong tab/window state
  - Not checking file mtime against task start
- Added harder requirement: for browser tasks, MUST probe Preferences/Cookies/History via run_bash or run_python, not just screenshots
- Added explicit instruction: when executor claims DONE with budget exhaustion, verifier must be EXTRA skeptical

#### b) Executor Anti-Loop (CONSOLIDATED_EXECUTOR_SYSTEM_PROMPT)
- Added explicit loop-break instructions: "If you've made 3+ attempts at the same mechanism without visible progress, you MUST switch to a genuinely different mechanism"
- Added examples of what constitutes "genuinely different": GUI→code, menu→keyboard shortcut, one app→another tool

#### c) App-Specific Shortcuts & Navigation
- Added GIMP "Add Alpha Channel" and "Color to Alpha" workflow to knowledge
- Added Chrome "Create shortcut" menu path explicitly
- Added LibreOffice Impress "Slide Transition" sidebar panel navigation
- Added Thunderbird account settings path for signatures

#### d) Pre-Done Checklist Enhancement
- Added check: "For Chrome tasks: verify the setting appears in Preferences JSON, not just the screenshot"
- Added check: "For any file-based task: verify file mtime is AFTER the task started"

### 4. knowledge.py — App-Specific Knowledge Expansion
- Added GIMP transparent background workflow (Add Alpha Channel → Color to Alpha)
- Added GIMP selection tools reference (Fuzzy Select for color-based, Rectangle for shape)
- Added Chrome "Create shortcut" path
- Added LibreOffice Impress slide transition path
- Added Thunderbird signature settings path
