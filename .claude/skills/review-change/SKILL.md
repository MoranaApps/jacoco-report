---
name: review-change
description: Have the reviewer agents review the current change before it is committed. Use when the user types /review-change or asks for a review of their change, a branch or a pull request.
---

<!-- From agentic-defaults. Kit updates replace this file except a "## This project" section at the end, which belongs to the project. Edit nothing else. Rules for all work go in AGENTS.md "This project". -->

# Review a change

The user asked for a review by the agents, so hand it to them. Don't review the change yourself first.

1. **Find the change:** the range, branch or pull request given after the command, else the uncommitted changes. If there is no change, say so and stop.
2. **Start the `reviewer` agent** on it. Give it the range and the task's `plan.md` if there is one. Don't give it your opinion of the change.
3. **Also start the `security-reviewer` agent** when the change touches input handling, authentication or access control, secrets, cryptography or dependencies.
4. **Also start the `ux-designer` agent** for a UX review when the project has it and the change alters what users see or type: pages, components, styles, user-facing text, commands, flags, output or messages. Run the reviewers at the same time when you can.
5. **Report** their findings as they gave them, most severe first, one line each with `file:line`, then each agent's verdict. Mark a finding you checked and found wrong, and say why.
6. **Stop.** Fix nothing. Offer to fix the findings the user picks.
