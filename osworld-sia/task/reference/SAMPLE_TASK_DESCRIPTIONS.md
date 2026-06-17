# Sample OSWorld task descriptions

OSWorld tasks are natural-language requests carried out on a real Ubuntu desktop VM, graded
pass/fail by an execution-based checker that inspects real file/app/system state inside the
VM. The harness (Pointer) must drive the GUI and shell to satisfy them.

These are the actual tasks in the default starter subset (`subset.json`):

**os / files & system (lightest — terminal + file manager):**
- "I am currently using an Ubuntu system, and I have wrongly deleted a poster of party
  night. Could you help me recover it from the Trash?"
- "Please create an SSH user named \"charles\" with password \"Ex@mpleP@55w0rd!\" on Ubuntu
  who is only allowed to access the folder \"/home/test1\"."

**chrome / browser settings & features:**
- "Can you make Bing the main search engine when I look stuff up on the internet?"
- "Can you help me clean up my computer by getting rid of all the tracking things that
  Amazon might have saved? I want to make sure my browsing is private and those sites don't
  remember me."
- "Hey, I need a quick way back to this site. Could you whip up a shortcut on my desktop for
  me using Chrome's built-in feature?"

Other OSWorld domains (not in the starter subset, but the harness must handle them in
general): `gimp`, `vlc`, `thunderbird`, `vs_code`, `libreoffice_calc/impress/writer`, and
`multi_apps` (cross-application workflows). Many are graded on **on-disk file state** (e.g. a
saved `.xlsx`/`.docx`/`.pptx` compared against ground truth), which is why "actually save the
file in the right format" is so often the difference between pass and fail.
