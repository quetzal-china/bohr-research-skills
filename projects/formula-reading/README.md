# Formula reading with source evidence

This Skill for [Formula Interpretation and Mathematical Reasoning](https://play.bohrium.com/challenge/challenge-7c37626c/guide) links scientific claims about an equation to the paper, preserves nested MathML, and checks replayable substitutions with explicit units. Its numerical component uses the Python standard library.

Run `python examples/demo.py`, `python -m pytest -q`, and `python tools/pack_check.py` from this project root. The demo uses self-authored examples to exercise nested source structure, unit conversion, an incorrect expected value, and absent formula evidence.

The [Skill](skill/SKILL.md) describes the reading and handoff workflow. The [audit reference](skill/references/AUDIT.md) documents inputs and limitations. Organizers supply the formal cases and output contract at runtime. The public task download contained instructions and metadata without the three original datasets. Local examples exercise the mechanism without establishing an official score or a matched Agent quality improvement.
