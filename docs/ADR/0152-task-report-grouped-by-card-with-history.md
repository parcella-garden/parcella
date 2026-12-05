# Task board report: activity grouped by card, from the change history; assignee changes recorded

**Context:** The articles of association require a monthly in-person
board meeting with minutes. In practice the board meets by video every
few days and records its work on the task board. kermie wants an export
complete enough to hand to an AI of his choosing, which then drafts the
monthly minutes. The old Markdown export (`app/task_report.py`) listed
cards "touched" in the period plus a flat comment table. It never read
the `ChangeHistory` rows ADR 0085 started writing, so it couldn't say
*what* happened to a card. "Change of duties" (assignees) wasn't
recorded at all: ADR 0085 left it out.

**Decision:**

- The report's main section is **activity grouped by card**: every card
  created, changed or commented on in the period, with its current
  state and description, then one chronological timeline of creation,
  every `ChangeHistory` row (old → new, who, when) and every comment in
  full. Grouped by card rather than one global timeline, because
  minutes are written per agenda item ("item X: discussed, decided,
  assigned to Y"), and a card is the board's agenda item. The
  full-board snapshot is dropped: it listed every card, touched or
  not, and was noise for the minutes.
- **Monthly reminder, previous month by default.** The export defaults
  to the previous calendar month, and from the 1st admin/board see a red
  "!" on the Tasks nav entry and the export button until someone exports
  that month. The last export date is one ClubSetting
  (`tasks_report_last_export`), club-wide rather than per user, since one
  export serves the minutes for the whole board. It is the only nav
  count backed by stored state rather than a query over existing data
  (ADR 0100): "exported this month" can't be derived from anything else.
- **Assignee changes are now recorded** (reverses ADR 0085 on this
  point). `set_task_assignees()` in `app/task_board.py` replaces the
  duplicated resync loop in the web and API edit routes and writes one
  `assignees` row with sorted, comma-joined user *names* (same shape as
  the `tags` row), only when the set of assignees actually changes. Names
  rather than ids, so the row stays readable after a user is renamed or
  deleted and needs no lookup to display. Card creation writes no row.
- Description changes appear in the report as one "description
  edited" line, not old text → new text: the current description is
  already printed with the card, and long texts twice over buried the
  timeline (kermie's first smoke test). Rows whose values differ only in
  whitespace are skipped: the web form stored CRLF while Deck and the API
  store LF, so the first web save of such a card logged a no-op change.
  The web form now stores LF.
- No new table and no migration: `ChangeHistory` is schema-agnostic.

**Rejected:** a separate "minutes" or "decision" field on cards. The
board already discusses in comments; a second place to write things
down would stay empty.

**Consequences:** Assignee history starts with this change; nothing can
be backfilled. Deleted cards drop out of the report (orphaned history
rows are skipped, comments cascade away). Deleted comments are gone.
Times in the file are UTC. The file states these limits itself so the
AI reading it doesn't invent what isn't there.
