"""Verifier agent — goal-oriented end-state verification via VM probing."""

from __future__ import annotations

from typing import Any

from .config import config
from .llm_client import LLMClient
from .prompts import VERIFIER_SYSTEM_PROMPT
from .task_logger import get_agent_logger, log_agent_api_call, save_screenshot_bytes
from .tools import (
    LIST_WINDOWS,
    READ_FILE,
    RUN_BASH,
    RUN_PYTHON,
    SCREENSHOT,
    SUBMIT_VERDICT,
    read_file_on_vm,
    run_bash_on_vm,
    run_python_on_vm,
    take_screenshot_on_vm,
)
from .types import (
    ExecutorAction,
    ExecutorDecision,
    Plan,
    VerificationResult,
    VerifierDecision,
)
from .utils import ToolResult

_task_log = get_agent_logger("verifier")
VERIFIER_TOOLS = [
    LIST_WINDOWS,
    READ_FILE,
    RUN_BASH,
    RUN_PYTHON,
    SCREENSHOT,
    SUBMIT_VERDICT,
]

# Minimum number of probing tool calls (run_bash, run_python, read_file)
# required before the verifier can submit 'done'. This is a structural
# guard against false positives — verifiers that accept screenshots or
# executor claims without actually probing the filesystem.
_MIN_PROBES_FOR_DONE = 3

# Probe tools that count toward the minimum
_PROBE_TOOLS = {"run_bash", "run_python", "read_file"}


# MARK: Tool Handlers


def _handle_run_bash(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    result = run_bash_on_vm(verifier.env, inp.get("script", ""), timeout=inp.get("timeout", 30))
    verifier._probe_count += 1
    return None, result


def _handle_run_python(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    result = run_python_on_vm(verifier.env, inp.get("code", ""))
    verifier._probe_count += 1
    return None, result


def _handle_read_file(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    result = read_file_on_vm(verifier.env, inp.get("path", ""))
    verifier._probe_count += 1
    return None, result


def _handle_list_windows(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    result = run_bash_on_vm(verifier.env, "wmctrl -lx", timeout=10)
    return None, result


def _handle_screenshot(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    result, png_bytes = take_screenshot_on_vm(verifier.env)
    saved_path = save_screenshot_bytes(png_bytes, label="verifier_screenshot") if png_bytes else ""
    if result.error:
        _task_log.info("Tool ERROR [screenshot]: %s", result.error)
    else:
        _task_log.info("Tool result [screenshot]: captured %s", saved_path)
    return None, result


def _handle_submit_verdict(verifier: Verifier, inp: dict) -> tuple[VerificationResult | None, ToolResult]:
    verdict = _parse_verdict(inp)
    if verdict is None:
        err = (
            "Invalid verdict. decision must be 'done' | 'failed' | "
            "'infeasible'; when decision='failed', both 'diagnosis' "
            "and 'suggestion' must be non-empty. Please re-submit."
        )
        return None, ToolResult(error=err)

    # --- STRUCTURAL GUARD: Minimum probe requirement for 'done' verdicts ---
    # The verifier MUST have run at least N probing tool calls (run_bash,
    # run_python, read_file) before it can declare the task 'done'.
    # Screenshots and list_windows do NOT count — they don't verify file/disk
    # state. This prevents false positives where the verifier accepts a
    # screenshot or the executor's claims without checking actual files.
    if verdict.decision == VerifierDecision.DONE and verifier._probe_count < _MIN_PROBES_FOR_DONE:
        err = (
            f"REJECTED: You have only made {verifier._probe_count} probing tool call(s) "
            f"(run_bash, run_python, or read_file). The system requires at least "
            f"{_MIN_PROBES_FOR_DONE} independent probes before you can submit 'done'. "
            f"Screenshots and list_windows do NOT count as probes — they don't verify "
            f"actual file/disk/config state.\n\n"
            f"Please continue probing. For browser tasks, check Preferences/History/Cookies "
            f"files on disk. For file tasks, verify mtimes and file contents with "
            f"run_python or read_file. For system tasks, use run_bash to query gsettings "
            f"or check config files."
        )
        _task_log.warning(
            "SUBMIT_VERDICT REJECTED: only %d probes (need %d) for 'done' verdict.",
            verifier._probe_count, _MIN_PROBES_FOR_DONE,
        )
        return None, ToolResult(error=err)

    # Auto-capture a fresh screenshot so the verifier's visual evidence is
    # always current — never rely on a stale screenshot from earlier in the
    # verification conversation.
    ss_result, png_bytes = take_screenshot_on_vm(verifier.env)
    ss_path = save_screenshot_bytes(png_bytes, label="verdict_screenshot") if png_bytes else ""
    if ss_result.error:
        _task_log.info("Screenshot at verdict failed: %s", ss_result.error)
    else:
        _task_log.info("Screenshot captured at verdict: %s", ss_path)

    output = (
        f"Tool result [submit_verdict]: decision={verdict.decision.value}\n"
        f"  reasoning: {verdict.reasoning or '(none)'}\n"
        f"  diagnosis: {verdict.diagnosis or '(none)'}\n"
        f"  suggestion: {verdict.suggestion or '(none)'}"
    )
    return verdict, ToolResult(output=output)


_TOOL_DISPATCH: dict[str, Any] = {
    "run_bash": _handle_run_bash,
    "run_python": _handle_run_python,
    "read_file": _handle_read_file,
    "list_windows": _handle_list_windows,
    "screenshot": _handle_screenshot,
    "submit_verdict": _handle_submit_verdict,
}


# MARK: Verifier


class Verifier:
    """End-state verifier. Probes the VM and returns DONE / FAILED / INFEASIBLE.

    Unlike the prior action-review verifier, this one never inspects the
    executor's trajectory. It reads files, runs shell commands, and queries
    application state — the same way the benchmark grader does — then emits
    a single verdict.

    Includes a structural guard: the verifier MUST make at least
    _MIN_PROBES_FOR_DONE probing tool calls before it can submit 'done'.
    This prevents false positives from verifiers that accept screenshots
    or executor claims without actually checking file/disk state.
    """

    def __init__(
        self,
        env: Any,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        self.env = env
        self.llm = LLMClient(
            name="verifier",
            system_prompt=VERIFIER_SYSTEM_PROMPT,
            tools=[t.schema for t in VERIFIER_TOOLS],
            model=config.verifier_model,
            provider=config.provider,
            only_n_most_recent_images=config.verifier_n_recent_images,
            effort=config.verifier_effort,
        )

        # Probe counter for structural guard against false positives.
        self._probe_count: int = 0

        global _task_log
        _task_log = get_agent_logger("verifier")

    def reset(self) -> None:
        self.llm.reset()
        self._probe_count = 0

    def log_usage(self) -> None:
        _task_log.info(self.llm.print_usage())

    def run(
        self,
        instruction: str,
        plan: Plan,
        screenshot_b64: str,
        executor_action: ExecutorAction | None = None,
    ) -> VerificationResult:
        """Probe the VM until a verdict is reached."""
        self.llm.reset()
        self._probe_count = 0

        prompt = self._build_initial_prompt(instruction, plan, executor_action)
        images = None
        if screenshot_b64:
            images = [screenshot_b64]
            prompt += "\nThe current screenshot is attached for context only."
        self.llm.add_user_message(text=prompt, images=images)

        _task_log.info(
            "\n=== VERIFIER START ===\nTask: %s\nPlan:\n%s",
            instruction,
            plan.format(),
        )

        budget = config.verifier_max_steps
        for _ in range(budget):
            verdict = self._execute_step()
            if verdict is not None:
                _task_log.info(
                    "\n=== VERIFIER END | decision=%s | probes=%d ===",
                    verdict.decision.value,
                    self._probe_count,
                )
                return verdict

        _task_log.info(
            "\nBudget exhausted after %d iterations — entering forced verdict phase.",
            config.verifier_max_steps,
        )
        return self._handle_budget_exhausted()

    def _execute_step(self) -> VerificationResult | None:
        """Dispatch a single LLM turn's tool calls. Returns verdict if submit_verdict fired."""
        tool_calls, text_blocks, thinking_blocks, _ = self.llm.generate_and_process()

        if not tool_calls:
            return None

        tool_call_results: list[tuple[str, ToolResult]] = []
        final_verdict: VerificationResult | None = None

        for i, tc in enumerate(tool_calls):
            handler = _TOOL_DISPATCH.get(tc["name"])
            if handler is None:
                tool_call_results.append((tc["id"], ToolResult(error=f"Unknown tool: {tc['name']}")))
                continue

            verdict, result = handler(self, tc["input"])
            tool_call_results.append((tc["id"], result))

            if verdict is not None:
                final_verdict = verdict
                for remaining in tool_calls[i + 1 :]:
                    tool_call_results.append(
                        (
                            remaining["id"],
                            ToolResult(error="Not executed: a prior tool returned control."),
                        )
                    )
                break

        log_agent_api_call(
            agent_name="verifier",
            tool_calls=tool_calls,
            text_blocks=text_blocks,
            thinking_blocks=thinking_blocks,
            tool_call_results=tool_call_results,
            agent_action=final_verdict,
        )

        self.llm.add_tool_results(tool_call_results)
        return final_verdict

    def _handle_budget_exhausted(self) -> VerificationResult:
        """Fallback when the verifier runs out of probing steps.

        Default to 'failed' — if we couldn't confirm success after exhaustive
        probing, the task is almost certainly not done. Only a verifier that
        found concrete evidence of success should return 'done'.
        """
        _task_log.warning(
            "Verifier budget exhausted — returning 'failed' as safe default."
        )
        return VerificationResult(
            decision=VerifierDecision.FAILED,
            reasoning="Verifier budget exhausted — could not confirm task completion.",
            diagnosis="The verifier ran out of probing steps before reaching a conclusion.",
            suggestion="The executor should ensure all files are saved, all settings are confirmed on disk, and the GUI state matches.",
        )

    @staticmethod
    def _build_initial_prompt(instruction: str, plan: Plan, executor_action: ExecutorAction | None = None) -> str:
        parts = [
            f"TASK: {instruction}",
            ("\nPLAN (executor's milestones, for context only — do NOT grade them):\n" + plan.format()),
        ]

        if executor_action and executor_action.decision == ExecutorDecision.FAIL:
            parts.append(
                f"\nEXECUTOR CLAIM: The executor was unable to complete this task "
                f"(either ran out of steps or declared failure)."
                f"\nExecutor's reason: {executor_action.reason}"
                f"\n\nCRITICAL: The executor did NOT complete the task. The current VM state "
                f"is almost certainly INCOMPLETE. Be EXTRA skeptical — verify EVERY requirement "
                f"independently. The executor likely gave up because it was stuck, not because "
                f"the task is impossible."
                f"\n\nYour job: Verify whether the task is genuinely infeasible for "
                f"the stated reason, OR whether the executor simply failed to complete "
                f"a doable task. Probe the VM to confirm the missing "
                f"capability/resource/state. If the task IS doable but the executor "
                f"did not complete it, verdict is 'failed' "
                f"with a concrete suggestion for how to accomplish it."
            )
        elif executor_action and executor_action.decision == ExecutorDecision.DONE:
            parts.append(
                f"\nEXECUTOR CLAIM: The executor believes this task is COMPLETE."
                f"\nExecutor's summary: {executor_action.reason}"
                f"\n\nYour job: (1) INDEPENDENTLY verify the task was actually completed — "
                f"probe the VM for evidence. Do NOT trust the executor's summary — it can be "
                f"wrong. The executor may claim files are saved when they are not, or may "
                f"claim a setting is changed when it only appears changed in a screenshot. "
                f"(2) Check whether this looks like a workaround for an infeasible task — "
                f"if the executor produced a substitute, stub, or imitation instead of the "
                f"real thing, the verdict is 'infeasible'. (3) For Chrome/browser tasks: "
                f"you MUST check the actual browser state on disk (Preferences, History, "
                f"Cookies files) — NEVER accept a screenshot alone as proof. (4) Check file "
                f"mtime for every file the task claims was saved — if mtime predates the "
                f"task, the file was NOT saved by the executor."
            )

        parts.append(
            "\nProbe the VM with run_bash / run_python / read_file / screenshot, "
            "then call submit_verdict once with your decision. "
            "ALWAYS call `screenshot` before `submit_verdict` so you have a fresh "
            "view of the desktop for your final assessment."
            f"\n\nIMPORTANT: You must make at least {_MIN_PROBES_FOR_DONE} probing calls "
            f"(run_bash, run_python, or read_file) before you can submit 'done'. "
            f"Screenshots and list_windows do NOT count."
        )
        return "\n".join(parts)


def _parse_verdict(inp: dict[str, Any]) -> VerificationResult | None:
    decision_str = inp.get("decision", "")
    try:
        decision = VerifierDecision(decision_str)
    except ValueError:
        return None

    diagnosis = (inp.get("diagnosis") or "").strip()
    suggestion = (inp.get("suggestion") or "").strip()

    if decision == VerifierDecision.FAILED and (not diagnosis or not suggestion):
        return None

    return VerificationResult(
        decision=decision,
        reasoning=(inp.get("reasoning") or "").strip(),
        diagnosis=diagnosis,
        suggestion=suggestion,
    )
