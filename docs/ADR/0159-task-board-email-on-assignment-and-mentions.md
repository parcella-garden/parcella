# Task board: e-mail on assignment and @mentions

**Context:** issue #510. Users on the task board want to know when a card
is assigned to them or when someone tags them with `@` in a card's
description or a comment, by e-mail.

**Decision:**

- **A mention is `@` plus a registered user's display name**, the same
  list of users the assignee picker shows. There is no separate username:
  `User` has none, and the name is what people already see on the board.
  An `@` picker in the description and comment fields inserts `@Name `.
  Matching ignores case and prefers the longest name, so `@Anna Maria`
  doesn't also mention a user called `Anna`. Mentions are not stored;
  they're parsed from the text when it's saved.
- **Only users who can open the card can be mentioned** (the ADR 0151
  rule: full access, or a `tasks` group member who created or is
  assigned to the card). The picker lists only them, and the e-mail
  goes only to them. Mentioning never changes who can see a card.
- **Only new events send e-mail:** newly added assignees
  (`set_task_assignees()` returns them), mentions in a new comment,
  and mentions a description edit adds (old text vs new text). The
  person who made the change never gets an e-mail for it.
- **Always sent, no opt-out:** kermie's call. If you're tagged, you
  hear about it.
- **Only the web and API routes send.** `create_task()` and
  `set_task_assignees()` don't, so cards that Deck sync or the helpdesk
  bridge create or update send no e-mail.
- E-mails go out after the commit, one per recipient, in the
  language of the person who made the change (users have no language
  of their own), with every user-entered value escaped.

**Rejected:** a new `username` column (one more thing to maintain, for
no gain over the display name); a per-user or club-wide opt-out (not
asked for); letting a mention grant access to the card (would change
ADR 0151's visibility rule).

**Known gap:** two active users with exactly the same name are both
mentioned by `@Name`.
