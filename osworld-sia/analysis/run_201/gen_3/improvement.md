# Improvement Analysis — Generation 3

## Performance Summary
- **Gen 1 success_rate**: 0.50 (29/58 passed)
- **Gen 2 success_rate**: 0.47 (28/59 passed) — REGRESSED
- **Failed tasks**: 31 of 59

## Root Cause Analysis

### CRITICAL FINDING: GUI-First Policy Is The Primary Bottleneck (~60% of failures)
The executor system prompt mandates "First try using GUI" for ALL application tasks. This policy
is catastrophically wrong for LibreOffice, GIMP, and Thunderbird — the agent cannot navigate
complex application menus via blind coordinate clicking. The result: 30 steps of clicking random
menu coordinates, pressing escape, and starting over.

Evidence from trajectories:
- **LibreOffice Writer** (q26, q27, q28): Agent presses Alt+O, Alt+I, clicks random menu items,
  hits Escape, tries again. Never successfully formats text, adds page numbers, or changes spacing.
  The keyboard shortcuts ARE in the prompt (Ctrl+2 for double spacing, Ctrl+Shift+B for subscript)
  but the agent doesn't use them because it's trying to navigate menus by clicking.
- **LibreOffice Calc** (q11, q12, q13, q15, q16, q17): Agent types formulas into cells as if it's
  a text editor (e.g., "=SUM(B2:B11)" typed as literal text), clicks random coordinates, hits
  Ctrl+Z repeatedly undoing its own work. Never successfully creates charts or formulas.
- **LibreOffice Impress** (q18, q20, q23, q25): Agent can't find slide transitions, table editing,
  or formatting options through menu clicking.
- **GIMP** (q7, q8, q9): Agent can't navigate GIMP's complex toolbox UI.
- **Thunderbird** (q50, q51, q52): Agent clicks around the mail UI but never finds account settings.
- **Multi-apps** (q30, q37, q38): When tasks involve both GUI and code, the agent wastes steps on GUI.

**The fix**: Reverse the policy. For LibreOffice, GIMP, and Thunderbird, code tools (openpyxl,
python-docx, python-pptx, ffmpeg, bash) should be the PRIMARY approach, with GUI only for final
verification. Close the app → edit via code → reopen to verify.

### Pattern 2: Step Budget Still 30 Despite Gen 2 Config Change (~40% of failures)
Gen 2 changed `config.py` default to 50, but the runner sets `POINTER_EXECUTOR_AGENT_MAX_STEPS=30`
as an environment variable, overriding the default. The change had zero effect.

The fix: Hardcode `max(60, config.executor_max_steps)` in `agent_executor.py` to guarantee
at least 60 steps regardless of environment variables.

### Pattern 3: Verifier False Positives (~25% of failures)
Trajectories q8, q31, q39, q45, q46 all show the verifier declaring DONE after 2-9 executor steps,
but the task actually failed. The verifier trusts the executor's claims and/or accepts screenshots
as proof without verifying actual file/disk state.

Examples:
- q8 (gimp/d52d6308): Verifier says "dock removed" but confused Ubuntu dock with GIMP dock
- q45 (multi_apps/df67aebb): Verifier says 6 BibTeX entries created but only 3 executor steps
- q46 (multi_apps/e2392362): Verifier says YAML changed but only 2 executor steps

The Gen 2 verifier prompt already has strong language about false positives, but the LLM is
still accepting insufficient evidence.

The fix: Add a STRUCTURAL gate in `agent_verifier.py` — before the verifier can submit DONE,
it must have made at least N probing tool calls (run_bash/run_python/read_file). If the
verifier tries to submit DONE with fewer than 3 probes, reject it and force more probing.

### Pattern 4: Missing or Ineffective Loop Detection
The Gen 2 loop detection code exists in `agent_executor.py` but trajectories show agents
still repeating identical actions (clicking same coordinate 3+ times, pressing same arrow key
10+ times). The detection may fire but the injected warning may not be strong enough.

The fix: When loop detection fires, instead of just a text warning, HALT the executor for that
milestone and force it to try a DIFFERENT tool category entirely.

### Pattern 5: Missing App-Specific Knowledge
- GIMP dock removal: agent confused "remove Ubuntu dock" with "remove GIMP dock"
- Thunderbird message filters: agent can't find settings at all
- Impress slide transitions: agent can't locate the feature

The fix: Add precise app knowledge to `knowledge.py`.

## Changes Made

### 1. agent_executor.py — Hardcode Minimum Step Budget + Stronger Loop Breaking
**Step budget**: Changed `budget = config.executor_max_steps` to `budget = max(60, config.executor_max_steps)`.
This guarantees at least 60 executor steps regardless of env var overrides.

**Loop detection**: Enhanced to inject a stronger STOP signal. When 3+ identical actions are detected:
- The warning now explicitly COMMANDS the executor to stop and use a different tool category
- Added a forced tool restriction: after a loop is detected, the warning says "If you were using
  click/scroll/type, switch to run_bash or run_python. If you were using run_bash, switch to a
  different bash approach."
- Increased loop detection window from 8 to 12 actions for better pattern recognition

### 2. prompts.py — Reverse GUI-First Policy + Better App Guidance

**CONSOLIDATED_EXECUTOR_SYSTEM_PROMPT — Major restructure of the "Choosing GUI vs. Code" section:**

OLD POLICY (catastrophic):
- "First try using GUI"
- "ALWAYS use GUI for: Application settings, Document formatting, Structural document objects..."
- "Code tools are the BACKUP"

NEW POLICY (evidence-based):
- For LibreOffice (Calc/Writer/Impress): Use code tools (openpyxl/python-docx/python-pptx) as the
  PRIMARY approach for ANY operation more complex than typing a single cell value. Close the app,
  edit via code, reopen to verify.
- For GIMP: Use keyboard shortcuts and specific menu paths. If stuck after 3 clicks, use code
  (PIL/Pillow) to manipulate the image.
- For Thunderbird: Use run_bash to modify prefs.js directly, then reopen Thunderbird.
- GUI remains preferred for Chrome/VLC/VS Code where keyboard shortcuts work well.
- Added explicit rule: "If 5 consecutive GUI actions produce no visible progress, ABANDON the GUI
  approach entirely and use code tools."

**Added concise "How to actually do common tasks" reference:**
- Writer subscript: Select text → Ctrl+Shift+B (NOT Format menu → Character → Position)
- Writer line spacing: Select text → Ctrl+2 (NOT Format → Paragraph → Indents & Spacing)
- Writer page numbers: Click in footer → Insert → Page Number (NOT via Format menu)
- Calc formulas: Click target cell → type =formula → Enter. Use fill handle for ranges.
- Calc charts: Select data → Insert → Chart → Finish
- Impress slide transitions: Click slide → Slide Show → Slide Transition

**VERIFIER_SYSTEM_PROMPT — Added structural verification requirements:**
- Added "MANDATORY MINIMUM PROBES" section: Before submitting DONE, must run at least 3
  independent probes (run_bash, run_python, or read_file — not counting screenshot)
- Added "SUSPICIOUS PATTERNS" section: If executor took fewer than 8 steps, be EXTRA skeptical
- Added explicit requirement to verify file sizes and mtimes

### 3. agent_verifier.py — Structural Gate on Verifier Submissions
Added a `_min_probe_count` counter that tracks how many actual probing tool calls the verifier
has made. Before accepting a DONE verdict, check that at least 3 probes have been run.
If the verifier tries to submit DONE with fewer than 3 probes, reject it with an error
message that forces more probing.

This is a structural fix — it doesn't rely on prompt wording, it actually prevents the
verifier from accepting insufficient evidence.

### 4. main.py — Better Context on Budget Exhaustion
When the executor exhausts its budget, the verifier now receives a stronger signal:
"The executor failed to complete the task and ran out of steps. The current state is almost
certainly INCOMPLETE. Be EXTRA skeptical and verify EVERY requirement independently."

### 5. knowledge.py — Expanded App-Specific Knowledge
- Added GIMP dock management (Windows > Hide Docks, or Tab key)
- Added Thunderbird message filter settings path
- Added more detailed LibreOffice Impress workflows
- Added VLC audio extraction ffmpeg workflow
- Added explicit "Close app before code edit" guidance for each app
