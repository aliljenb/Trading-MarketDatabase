# What Copilot won't do the way Claude Code does:
- It ignores the per-skill model setting, so you pick the model yourself with `/model`.
- It doesn't run `/review` in a separate subagent.
- It doesn't restrict which files each phase may write to, so those rules rely on the agent following them.
- It has no equivalent of the `.claude/settings.json` deny-list. The ban on reading `specs/**/prompt.txt` and `prompts.txt` is only stated in the instructions.