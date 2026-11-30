---
name: run-plan
description: Carry out a task's plan step by step with the agents it names, then have the reviewer agent check the goal. Use when the user types /run-plan or asks to implement or continue a plan.
---

<!-- From agentic-defaults. Kit updates replace this file except a "## This project" section at the end, which belongs to the project. Edit nothing else. Rules for all work go in AGENTS.md "This project". -->

# Run a plan

The user asked for the plan's agents, so hand each step to the one it names.

1. **Find the plan:** the path after the command, else the one `.local_context/*/plan.md` with open steps. If there is none, or more than one, ask which and stop.
2. **For each open step, in order,** start the agent the step names (a framework developer, `developer`, `tester` or `documenter`) with the plan's path and the step's number. Do a step yourself only when it names no agent.
3. **After each step,** run the step's `Verify:` command, tick the step in the plan, and record what the agent reported. If the step is blocked or its `Verify:` command fails twice, stop and report the blocker to the user.
4. **When every step is done,** start the `reviewer` agent to check the plan's goal and its Must requirements against the code.
5. **Report** the steps done, the reviewer's verdict and what is left.
