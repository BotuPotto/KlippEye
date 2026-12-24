---
paths:
  - "docs/superpowers/**"
  - "docs/audits/**"
---

# Running a plan with subagents

The owner wants plans run with subagents. A plan is in `docs/superpowers/plans/`; the status table at its top is the
record that survives between chats.

1. Read the plan and its spec. Take the first `todo` task, unless the owner names another.
2. Use `superpowers:subagent-driven-development`. The controller (this chat) never writes the task's code itself. For
   each task: one implementer subagent with the task's brief (`scripts/task-brief` of that skill), the plan's Global
   Constraints and the line «read CLAUDE.md sections 3 and 4 and the note of the area in `.claude/rules/` first (for the
   dashboard also `frontend/DESIGN.md`): /ponytail for code, /humanizer for texts, 13 languages»; then one reviewer
   subagent on the diff (`scripts/review-package`), and fix rounds until it is clean. Name the models: sonnet for
   implementers and reviewers, opus for the final review of a large task. Never two implementers at once, there is one
   working tree. The skill's ledger is in `.superpowers/sdd/` (git-ignored, gone with the container).
3. Each task is one branch from `origin/main`, one release and one PR, as in `CLAUDE.md` section 4. In the task's own
   commit set its row to `done (<version>, branch <name>)`, without a PR number, and bring
   `docs/superpowers/STATUS.md` up to date if a topic changed.
4. Watch CI, merge when green (`CLAUDE.md` section 3, Git), then the next task. When CI runs long, schedule a check-in
   with `send_later` so the work goes on if the chat is idle. The owner's standing order is to go on by yourself after
   the usage limits reset.
5. Stop and ask the owner only for what the plan marks (a merge that waits for a yes) or for an action on the real
   printer outside the tests. Optional tasks (`O1`, `O2`, …) start only when the owner asks for that task by name.

Finished plans and audits are history: their file names, line numbers and figures are those of their day.
