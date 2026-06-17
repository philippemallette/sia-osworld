import os
from sia.profiles import load_target_agent_profile
from sia.agent_reference import resolve_agent_reference
from sia.layout import TaskLayout
from sia.prompts import build_feedback_prompt
from sia.run_setup import TaskFiles

prof = load_target_agent_profile("osworld-pointer-target")
layout = TaskLayout(os.path.abspath("osworld-sia/task"), "/tmp/_chk")
resolved = resolve_agent_reference(prof.agent_reference, layout)
print("resolved.ref_dir is not None ->", resolved.ref_dir is not None)
print("carry_forward ->", resolved.carry_forward)

tf = TaskFiles(sample_task_descriptions="DESC", reference_target_agent_py="",
               sample_agent_execution={}, task_md="# t")
common = dict(current_gen=1, max_gen=3, task_files=tf, agent_py="RUNNER_CODE_XYZ",
              task="# t", execution_status="ok", execution_section="logs",
              run_dir="/r", next_gen_dir="/r/gen_2", previous_gens="None",
              task_model="claude-opus-4-7")
dir_prompt = build_feedback_prompt(reference_dir="/r/gen_2", **common)
single = build_feedback_prompt(**common)

print("dir-mode invites whole-harness edits ->",
      ("multi-file agent harness" in dir_prompt) and ("NOT limited to one file" in dir_prompt))
print("dir-mode does NOT inline runner code ->", "RUNNER_CODE_XYZ" not in dir_prompt)
print("single-mode unchanged (two-files) ->", "exactly TWO files" in single)
