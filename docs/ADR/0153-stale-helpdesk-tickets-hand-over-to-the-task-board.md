# Stale helpdesk tickets hand over to the task board

**Context:** Quick support requests are answered in the helpdesk, and
`/support/` reminds staff of open ones. Some requests drag on for weeks
(a broken water pipe, a dispute between neighbours). In the inbox they
get buried; the task board is where the board tracks long-running work.
Until now a conversation reached the task board only by hand ("Create
task"), and the data model said explicitly that signals like
`message_count` are shown, never acted on automatically (issue #465).

**Decision:**

- An open (`active`/`pending`) conversation that hasn't been updated for
  **N days** becomes a card on a chosen task list, **once**: the link's
  `task_id` marks it as handed over. It runs at the end of the existing
  5-minute helpdesk sync, using the same `promote_to_task()` as the
  "Create task" button and the REST endpoint.
- Afterwards the conversation can be **closed or set to pending** in the
  helpdesk, or left alone. That needs a new provider capability,
  `SET_STATUS`. A status change sends nothing to the customer, so this
  is not a reply and ADR 0111 stands. Only FreeScout implements it so
  far, and only with an agent user ID configured (its API records every
  status change "by user"). Without the capability the card is still
  created and the ticket stays as it is.
- The conversation gets an **internal note** linking to its card (new
  capability `ADD_NOTE`; FreeScout, with the agent user ID), on the
  automatic hand-over and when a card is made by hand. Notes are never
  sent to the customer, so ADR 0111 stands here too. The note is written
  before the status change, so it can't reopen a ticket just closed.
  The background sync has no request to take Parcella's address from;
  it's remembered (`helpdesk_parcella_base_url`) when an admin saves the
  hand-over settings, with no extra field to fill in.
- When the customer writes back and a handed-over conversation turns
  `active` again, the sync adds a comment to the card. The card shows an
  **Answer in {helpdesk}** button that opens the conversation there.
- Everything is a club setting (`helpdesk_handover_days`,
  `helpdesk_handover_list_id`, `helpdesk_handover_status`), off by
  default: other clubs see no change until they set N.

**Rejected:** writing to the customer from a card comment (through the
helpdesk API or by SMTP). It would bring back everything ADR 0111
removed (no signature, templates or collision detection) and, via SMTP,
leave the helpdesk's transcript incomplete. If that is ever wanted, it
needs its own ADR and an opt-in setting.

**Consequences:**

- No migration: four `ClubSetting` keys. New behaviour and a new
  setting, so a MINOR release.
- The card is created before the status change and committed on its
  own, so a failing helpdesk call never loses or duplicates a card; the
  ticket then simply stays open.
- "Active again" is detected from any other status → active (a ticket
  deleted in the helpdesk can come back with a reply, too). With "leave the ticket as it is" an active ticket stays active,
  so a reply produces no comment. An agent reopening the ticket by hand
  produces one too, so the comment says "probably a new reply".
