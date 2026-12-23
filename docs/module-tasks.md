# Task board module

A general-purpose kanban board for club business that isn't tied to a
work session -- "renew the insurance policy," "call the electrician,"
"follow up with the roofer." Admin/board see and edit every card; a
group with the `tasks` permission sees only the cards its members created
or are assigned to (issue #456, [ADR 0151](./ADR/0151-task-board-for-groups-own-cards-only.md)). Columns ("lists") are user-configurable: a board/admin user can
add, rename, reorder, and delete them (issue #100).

## Why a separate module from WorkTask

The work-hours module already has a `WorkTask` model (see
`docs/module-work-hours.md`), but it's deliberately scoped to a single
work session: a task there is either in the backlog, scheduled to a
session, or assigned to one of that session's signed-up participants.
That's a fundamentally different shape from a general club task --
there's no session to schedule against, no participant to assign to,
and no reason a card should ever need to "belong" to a work session.

Rather than stretch `WorkTask` to cover both use cases (nullable session
fields growing more nullable, status semantics diverging), this is a
fully separate model, table, and pair of routers. Confirmed with the
person requesting the feature before building it -- see
[Architecture Decisions](./ADR/0034-task-board-a-separate-module-from-worktask-admin-board-only.md).

## Data model

```
task_lists     -- one row per kanban column
tasks          -- one row per kanban card
task_comments  -- one row per comment on a card (issue #108)
```

**`TaskList`** (issue #100, [ADR 0044](./ADR/0044-task-board-configurable-lists.md))
is a column: `name` (free text -- see "Column labels are no longer
translated" below) and `position` (a gapless 0-based index among all
lists on the board). Originally (v1, [ADR 0034](./ADR/0034-task-board-a-separate-module-from-worktask-admin-board-only.md))
columns were a fixed `TaskStatus` enum (`TODO`/`IN_PROGRESS`/`DONE`);
migration `0054_task_lists` replaced it with this table and seeded
those same three as the default lists, so existing boards look
unchanged right after the upgrade.

**`Task`** has `list_id` (FK to `TaskList`, replacing the old `status`
enum column) and `position` (a gapless 0-based index within its list,
used for both drag-and-drop ordering and the CSV/API iteration order).
`created_by_id` references `User` (not `Member`) -- consistent with this
being an internal admin/board tool, not member-facing club business
(compare `ChangeHistory.changed_by_id`, `WorkSession.created_by_id`).

**`TaskAssignee`** (issue #109, [ADR 0046](./ADR/0046-task-board-multiple-assignees-per-card.md))
is a card's assignment to a `User` -- a card can have any number of
assignees. Migration `0057_task_multiple_assignees` replaced the original
single `Task.assigned_to_id` FK with this join table, mirroring
`GroupMembership`'s shape (own `id`, `UniqueConstraint` on the
task_id/user_id pair). `Task.assigned_to_ids` is a Python `@property`
(`[a.user_id for a in self.assignees]`), not a mapped column, so callers
must eager-load `Task.assignees` before reading it or serializing a
`KanbanTaskOut` -- see the routers for the `selectinload(Task.assignees)`
call on every fetch, and note that a write there refreshes only the
specific attributes touched (`attribute_names=[...]`) rather than a
blanket `db.refresh()`, since that would expire the already-loaded
`assignees` collection (see CLAUDE.md's identity-map sharp edge).
Web-form and API updates fully resync the assignee set on every write
(delete what's no longer submitted, add what's new), the same pattern
`finances.py` already uses for `parcel_scopes`/`member_scopes`.

`priority` (issue #106, migration `0055_task_priority`) is an optional
`TaskPriority` enum (`LOW`/`MEDIUM`/`HIGH`). Nullable with no default --
unset means "no priority" rather than implicitly `MEDIUM`, since every
card that existed before this migration has no real basis for a guessed
priority. Shown on the board as a small colored badge on the card
(`app/templates/tasks/board.html`) and editable from the same
create/edit form as due date and assignee; there's no separate
"priority" column or swimlane, and cards aren't auto-sorted by
priority -- `position` (drag-and-drop order) still governs ordering
within a list.

**Tags (issue #259, [ADR 0116](./ADR/0116-task-board-predefined-coloured-tags.md))**
are predefined: a `TaskTag` row (`name`, unique ignoring case; `color`,
one of `TASK_TAG_COLORS` in `app/models/`) linked to cards through
`task_tag_links` (both FKs `ON DELETE CASCADE`, `passive_deletes` on both
relationship sides so deleting a card or tag never loads the other
side). `Task.tags` is that relationship, ordered by name -- not
lazy-loadable under asyncio, so every query that reads it has
`selectinload(Task.tags)`. Cards can only carry tags from this list:
the web form is a checkbox per tag (`tag_ids`), the API takes tag
*names*, and anything unknown is a 400 in both (`tags_by_ids()` /
`tags_by_names()` in `app/task_board.py`) -- never created on the fly.
The list is managed on `/tasks/tags` ("Manage tags" on the board
header) and `/api/v1/tasks/tags`, both admin/board only like the rest of
the module; renaming or recolouring shows on every card at once,
deleting removes the tag from every card. The colour is a plain string
validated in code, not a Postgres enum, so adding a colour later needs
no `ALTER TYPE`; each key has a `.task-tag-<key>` class in
`app/templates/tasks/_tag_colors.html`, shared by the board and the
tag page. The board's tag filter works on tag *ids* (`data-tags`), since
a predefined name may contain a comma.

Before issue #259, `tags` was a free-text Postgres text array (issue
#107, migration `0056_task_tags`), typed as a comma-separated input.
Migration `0115_task_tags` turned every distinct existing value into a
grey `TaskTag` (spellings differing only in case/spaces merged), linked
the cards and dropped the array column.

**Migration gotcha, the mirror image of the one in
[docs/module-work-hours.md](./module-work-hours.md#known-pitfalls):**
inside `op.create_table(...)`, an inline `sa.Enum(...)` column
auto-creates the Postgres type as a side effect -- but a standalone
`op.add_column(...)` on an *existing* table does not. `0055_task_priority`
needs an explicit `op.execute("CREATE TYPE taskpriority AS ENUM (...)")`
before the `add_column` call (with `create_type=False` on the column's
`sa.Enum(...)` to stop SQLAlchemy from trying a second, redundant
`CREATE TYPE`), same pattern as `0008_zaehlerwesen`'s `medium` column.
Skipping it fails at `alembic upgrade head` with `type "taskpriority"
does not exist` -- caught before merge because `run_tests.sh` runs
migrations against the disposable web image entrypoint, not just
`create_all` in the test suite itself.

## Comments (issue #108)

`TaskComment` is a simple append-only comment thread per card -- `task_id`
(FK, `ON DELETE CASCADE` -- a comment can't outlive its task), `content`
(plain text), `created_by_id` (FK to `User`, `ON DELETE SET NULL`), and
`created_at`. Modeled after `TicketMessage`
(`docs/module-tickets.md`) but without that model's
email/direction/HTML-sanitization concerns, none of which apply to an
internal task comment.

Add and delete only, no edit -- an append-only log is enough for "leave a
note for whoever picks this up next," and keeping it add/delete-only
avoids a second write path and an audit-trail question (was this
comment edited after someone read it?) that wasn't asked for. Delete is
not restricted to the comment's own author: like the rest of this
module, every admin/board user already has full read/write access to
every card, so there is no finer-grained permission to enforce here
either.

Web: comments live on the task edit page (`/tasks/{id}/edit`,
`app/templates/tasks/form.html`) since that's the only page a single
card is ever shown on -- `POST /tasks/{id}/comments` to add, `POST
/tasks/{id}/comments/{comment_id}/delete` to remove, both redirecting
back to the edit page. API: `GET`/`POST /api/v1/tasks/{id}/comments` and
`DELETE /api/v1/tasks/{id}/comments/{comment_id}`, same
`require_admin_api` boundary as the rest of `/api/v1/tasks`.

## Card and list ordering: `app/task_board.py`

Shared between the web router and the REST API so both move cards/lists
with identical semantics:

- `next_position()` / `next_list_position()`: a new card/list is
  appended to the end of its list/the board.
- `move_task()`: moves a card to a list + index. Renumbers the affected
  list(s) in one pass -- correct whether it's a cross-list move or a
  pure same-list reorder, since a same-list move is just "exclude this
  card, reinsert at the new index, renumber."
- `move_list()`: same reinsert-and-renumber shape as `move_task()`, for
  reordering the columns themselves (there's only one board, so no
  cross-container case).
- `close_gap_after_delete()`: renumbers the remaining cards in a list
  after one is deleted, so `position` never has holes.
- `delete_list()`: the one genuinely new piece of logic -- see "List
  management" below.

All of these fully rewrite the affected list's `position` values rather
than doing fractional/gap-based positioning -- correct and simple at
the card/list counts a club's task board will realistically ever have.

## List management

A board must always have at least one list. `delete_list()` enforces
two rules, each raising a `ValueError` with a short code
(`last_list`/`missing_target`/`target_not_found`) that the routers turn
into a translated 400 (web) or a plain-English 400 (API):

- The last remaining list on a board cannot be deleted.
- Deleting a list that still has cards requires a `move_to_list_id`
  identifying a *different*, existing list -- its cards are appended (in
  their existing relative order) to the end of that list, which is then
  renumbered. Chosen over silently cascade-deleting the cards (this
  repo historizes rather than deletes, see ADR 0005) and over an
  Inventory-style `ON DELETE SET NULL` (which doesn't fit here: a card
  must always be in a visible column, unlike an inventory item, which
  can fall back to "uncategorized").

The web UI enforces the same "last list" rule client-side too (the
delete action is disabled in the dropdown when only one list remains) --
belt and braces, not a substitute for the backend check.

## Column labels are no longer translated

Before configurable lists, `column_todo`/`column_in_progress`/
`column_done` were i18n keys, translated per viewer language. Now that
an admin can add or rename lists, a list's `name` is free text stored
once per club -- like `InventoryCategory.name` -- not re-translated per
viewer. The migration seeds the three default lists in English; a club
that wants them in another language renames them once, the same way
they'd rename an Inventory category.

## Web UI: drag-and-drop

`app/templates/tasks/board.html` implements native HTML5 drag-and-drop
(no library) for both cards and columns, using the same insertion-point
technique for each (comparing the pointer position against the target's
siblings' bounding rects) but kept in separate JS state (`draggedCard`
vs. `draggedColumn`) so the two gestures never interfere:

- Dragging a **card** shows an insertion point among the target list's
  other cards and calls `POST /tasks/{id}/move` with the resulting
  `list_id` + index as JSON.
- Dragging a **column header** reorders the columns and calls
  `POST /tasks/lists/{id}/move` with the resulting index.

On any request failure, the page reloads to resync with the server
rather than leaving the UI in a state the backend disagrees with.
Rename/delete are Bootstrap modals (one shared modal per action,
populated from the clicked column's `data-*` attributes), following the
same `data-bs-toggle="modal"` pattern as the CSV-import modal in
`app/templates/members/list.html`, rather than one modal per column.

## Infinite scroll (issue #517)

Each column shows 20 cards; the next 20 appear when its end comes within
300px of the viewport (an `IntersectionObserver` on `.kanban-more`).
**Every card is still rendered into the page** and only hidden
(`.kanban-card-later`): search, filters and sort are client-side (ADR
0049, ADR 0050) and would miss cards that were never sent, and the index
a drag posts counts all siblings. Batches count matching cards, and
start over when a filter or the sort changes. A card dropped below the
last visible one goes in front of the hidden ones, not to the list's
end. So this shortens the page, not the response; if a board ever gets
slow from sheer card count, filters and sort have to move to the server
together with the loading.

## Search and filter (issue #119)

A search box (title, description, tags, comment content) plus filters
for priority, tag, owner (assignee), and due month/year sit above the
board. All of it is client-side JS over `data-*` attributes already
rendered on each card -- see [ADR 0049](./ADR/0049-task-board-search-and-filter-client-side.md)
for why (the board is a single all-at-once page, same as admin
settings' own card search) and for why card dragging is disabled while
any filter is active (position ambiguity among hidden siblings) while
column/list dragging stays unaffected. `board()`'s query gained
`selectinload(Task.comments)` to make comment text searchable -- the
one server-side change this needed, since everything else the search/
filter reads was already loaded for some other reason (assignees for
the meta line, tags for the tag pills, etc.).

## Sort (issue #120)

A "Sort tasks" dropdown next to the filter bar reorders each column's
cards by due date (`data-due-month`, month/year granularity -- same as
the due-month filter, not exact day) or priority (High -> Medium ->
Low, no-priority last), or back to "Manual" (drag order). Purely
visual, client-side, and never touches `Task.position` -- see
[ADR 0050](./ADR/0050-task-board-sort-client-side-visual-only.md) for
why sorting doesn't persist and, like an active filter, disables card
dragging while it's non-manual (there's no meaningful `position` to
write while the board isn't showing manual order).

## Done lists and `completed_at` (issue #257)

**Only done is done.** A card is done if and only if `Task.completed_at`
is set -- nothing else counts. A list *named* "Done", "Done!" or
"Erledigt", the rightmost column, or a card sitting there untouched for
months does not make a card done, and the app never guesses from names
or positions. The only things that set `completed_at` are the explicit
actions below (a move into a list flagged as a done list, or the "Done"
checkbox); everything that asks "is this finished?" -- overdue styling,
the nav badge, the dashboard card, the report -- reads `completed_at`
and nothing else. A club whose done column isn't flagged gets no
automatic done marks until someone flags it -- migration 0114 only
flagged lists named "done" ignoring case, spaces and punctuation
("DONE!" yes, "Erledigt" no). While no list is flagged, the board shows
an info notice (`#no-done-list-hint`) explaining how to flag one -- the
international answer to names the migration can't and shouldn't guess.

A list can be flagged as a **done list** (`TaskList.is_done_list`, column
dropdown -> "Mark as done list", or `is_done_list` on the list API). A
card is done when `Task.completed_at` is set:

- moving a card into a done list sets it (drag-and-drop, the modal's list
  dropdown, the API's move endpoint, creating a card in that list, the
  reassignment when a list is deleted);
- moving it out of a done list into a normal list clears it;
- moving between two normal lists leaves it alone;
- the "Done" checkbox in the card modal (`completed` on the API's `PUT`)
  sets or clears it in any list.

All of this lives in `app/task_board.py` (`apply_done_state()`,
`set_completed()`, `set_done_list()`). Flagging a list marks the cards
already in it done; unflagging changes no card. Done cards are shown
muted with a "Done <date>" line and never count as overdue. Changes are
recorded in the card's history as `completed_at`. Migration
`0114_task_done_list` flagged every list named "Done" (ignoring case,
spaces and punctuation, so "DONE!" too) and marked its
cards done as of their `updated_at`. See
[ADR 0115](./ADR/0115-task-board-done-lists.md).

## Dashboard overdue-tasks card (issue #127)

The dashboard (`/`, `app/main.py`'s `startseite()`) shows an "Overdue
Tasks" count (gated on `module_flags.tasks`) linking to
`/tasks/?overdue=1`, which pre-checks the board's own "Overdue only"
filter checkbox -- same `data-overdue="1"` attribute and definition of
"overdue" (`due_date` in the past and not done, any list -- see "Done
lists" below) the board already uses to color a card red. See
[ADR 0051](./ADR/0051-dashboard-overdue-tasks-card.md).
The Tasks nav entry shows the same count as a red badge
(`app/nav_counts.py`, [ADR 0100](./ADR/0100-nav-badges-for-needs-attention-counts.md)).

Lists themselves are managed inline on the board (rename/delete via the
column header's dropdown), since there's no other data to edit on a
list besides its name.

## Create/edit as a modal, with a real per-card URL (issue #232 follow-up)

`/tasks/new` and `/tasks/{id}/edit` used to render a separate page
(`app/templates/tasks/form.html`, now deleted) -- a deliberate choice
for consistency with Members/Parcels/Work Hours. That's since been
reversed: both routes now render the *board* itself
(`app/routers/tasks.py::_render_board()`, shared by all three of
`board()`/`task_new_page()`/`task_edit_page()`) with a `#taskModal`
pre-opened on top of it, instead of navigating to a separate page. See
[ADR 0084](./ADR/0084-task-board-modal-editing-with-real-urls.md) for
why, and for the alternative (a true AJAX/pushState modal) explicitly
rejected in favor of this simpler, reload-based approach: clicking a
card is a normal navigation to `/tasks/{id}/edit`, which is a real,
unique, bookmarkable/refreshable URL -- there's no client-side routing
in this codebase, deliberately not introduced here either. Closing the
modal (X, backdrop, Esc, or Cancel) all funnel through Bootstrap's
`hidden.bs.modal` event, which navigates back to `/tasks/`.

The edit modal now also shows the card's change history -- see below.

## Change history per card (issue #232 follow-up)

Each card's edit modal has a "Change history" section below Comments,
listing every recorded field change (timestamp, field, old value, new
value, changed by), newest first. This reuses the app's existing
generic audit log rather than a bespoke table -- see
[ADR 0085](./ADR/0085-task-board-change-history-via-change-history.md).
Tracked fields: `title`, `description`, `due_date`, `priority`
(via `app/change_tracker.py`'s `ChangeTracker`, in both
`app/routers/tasks.py::task_update` and
`app/routers/api_tasks.py::task_update`) and `list_id` (written
directly inside `app/task_board.py::move_task()` -- the single funnel
every list change goes through, web drag-and-drop and the API's move
endpoint included -- only when the list actually changes, not on a
same-list reorder). `list_id`'s old/new values are resolved to list
*names* in the template, not shown as raw ids. `tags` is written by
`set_task_tags()` in `app/task_board.py` as the sorted, comma-joined tag
names -- a relationship since issue #259, which `ChangeTracker` can't
diff. Rows from before that store the old array's text form
(`['a', 'b']`). `completed_at` is written by `set_completed()` (issue #257).

`assignees` is written by `set_task_assignees()` in `app/task_board.py`
(web and API edit paths) as the sorted, comma-joined user names, only
when the set actually changes -- since
[ADR 0152](./ADR/0152-task-report-grouped-by-card-with-history.md),
which reversed ADR 0085 on this point. Card creation writes no row (the
initial assignees are in the card itself).

**Not tracked, deliberately:** the bulk list reassignment
`delete_list()` does when a list with cards is deleted (a side effect of
deleting the list, not a deliberate per-card edit).

History only exists from when this feature shipped onward -- there's no
retroactive data for moves/edits that happened before it.

## Activity report export (Markdown)

A third header button ("Export report", next to "Add list"/"New task")
opens a modal to pick a date range and downloads a Markdown file
(`GET /tasks/export?date_from=...&date_to=...`, `app/task_report.py`)
meant to be pasted into an LLM to draft board minutes or a monthly
protocol. Defaults to the previous calendar month (the modal's
fields and the route without query params alike, `previous_month()`).

**Monthly reminder:** every export stores today's date in the
`tasks_report_last_export` ClubSetting. Until that date falls in the
current month, the `tasks_report_due` nav count (`app/nav_counts.py`)
is 1 and admin/board see a red "!" bubble on the Tasks nav entry and on
the "Export report" button. Club-wide on purpose: one export covers the
minutes for everyone. Unlike the other nav counts this one needs stored
state, since "exported this month" isn't derivable from task data.
Admin/board only, same `require_admin` check as every other route in
`app/routers/tasks.py`.

The report has one section (ADR 0152 -- it's the raw material for
the monthly minutes the articles of association require, while the
board actually meets by video every few days and protocols on the
board):

1. **Activity by card** -- every card created, changed (a
   `ChangeHistory` row) or commented on in the window. Per card: its
   current state (list, assignees, tags, priority, due, done) and full
   description, then one timeline, oldest first, of creation, every
   change (`field label: old → new`, list ids resolved to names,
   priorities translated) and every comment in full as a blockquote.
   A description change shows as just "description edited" (the
   current text is printed above), and rows whose old and new values
   differ only in whitespace are skipped: before ADR 0152 the web form
   stored CRLF line breaks, so the first web save of a Deck/API card
   logged a no-op description change. `_form_text()` in
   `app/routers/tasks.py` now stores LF.

There is no full-board snapshot any more: it repeated every card,
including untouched ones, and added nothing to the minutes.

**Limits, stated in the generated file itself:** history only exists
from when each field started being recorded (ADR 0085; assignees since
ADR 0152); deleted cards are left out (their history rows are orphaned
and their comments cascade away); deleted comments are gone. Times are
UTC.

## "/" links to other things (issue #455)

Typing `/` at the start of a word in a card's description or the new
comment box opens a picker (JS at the end of `tasks/board.html`):
support ticket, calendar entry, announcement, inventory item, work
session, cloud file -- each only when its module flag is on. Picking a
result inserts a plain Markdown link `[label](/same/site/path)` into the
text. Modelled on the Nextcloud Deck smart picker.

**No link table, on purpose.** The link is part of the text, so there is
no migration, the REST API returns it unchanged, and the Markdown report
export carries it as-is. The price: no backlinks ("which tasks point at
this item"), and a link to something deleted later just 404s. A
`task_links` table was the rejected alternative.

**Rendering** (`app/task_links.py`, Jinja filters `task_links` and
`task_link_list`): comments are escaped and only `[label](/path)` with a
whitelisted path character set becomes an `<a>`; `//host` and `/\host`
(protocol-relative) are excluded. The description stays a plain textarea;
its links show as chips below it.

**Endpoints** (board/admin, `require_admin` like the rest of the board):
`GET /tasks/link-search?kind=&q=` (JSON, 20 results), `GET
/tasks/cloud-browse?path=` (one folder of the provider root) and `GET
/tasks/cloud-file?path=&name=` (download through Parcella, so it works
for every storage backend -- no Nextcloud-only share links). Paths go
through `sanitize_browse_subpath()`, the filename is rejected if it
contains a slash, and the header is built with `content_disposition()`.

**Known gaps:** calendar links point at `/calendar/community#event-<id>`
(or the custom calendar page); that page lists upcoming entries only, so
a past entry's link opens the page without jumping anywhere. Members,
parcels, notes and other tasks aren't linkable yet. The picker and its
endpoints stay board only since #456 (group users see the links, not the
picker), so the cloud picker browsing from the provider root exposes
nothing new.

## E-mail on assignment and @mentions (issue #510)

See [ADR 0159](./ADR/0159-task-board-email-on-assignment-and-mentions.md).
All in `app/task_notifications.py`:

- `notify_assigned()` gets the ids `set_task_assignees()` returns (newly
  added only; on create, the submitted ids) and mails each one except the
  actor.
- `notify_mentioned()` parses `@Name` with `find_mentions()` over
  `mention_candidates(task)` -- active users for whom `can_see_task()`
  holds, the same rule as `_visible_to()` -- minus the mentions already
  in `old_text` and minus the actor.
- Both are called after `db.commit()` from the web routes
  (`/tasks/new`, `/tasks/{id}/edit`, `/tasks/{id}/comments`) and the
  matching API routes, never from `create_task()`/`set_task_assignees()`
  themselves, so Deck sync and the helpdesk bridge send nothing.
- `can_see_task()` checks `TaskAssignee` with a query, not
  `task.assignees`: right after `set_task_assignees()` that collection is
  stale (the identity-map sharp edge in CLAUDE.md).
- The `@` picker (`textarea[data-mention-picker]`, `board.html`) gets
  `mention_names` from `_render_board()`; for a new card that's the
  full-access users only. Comments render through
  `task_links|task_mentions(mention_names)`, which badges `@Name` in the
  already-escaped HTML.

Tests: `tests/test_task_notifications.py`.

## Group access: own and assigned cards (issue #456)

See [ADR 0151](./ADR/0151-task-board-for-groups-own-cards-only.md) for
the decision. In code: every card route calls `_board_user(request, db,
level)` (`require_permission(..., "tasks", level)` plus the full-access
flag) and passes the user to `_get_task_or_404()` when they aren't full
access, which adds `_visible_to(user)` to the query. The board render
loads the lists with `TaskList.tasks.and_(_visible_to(user))` -- a
filtered relationship load, safe because that render never writes the
collection back. The template gets `full_access`, `can_write` and
`can_delete` and hides lists/tags/export/Deck adoption and the list
modals (and their JS) without full access. `_absolute_position()`
translates a drag-and-drop index on the filtered board.

Known gaps: the REST API stays admin/board; cards created through the
web before this change have no `created_by_id`, so a group user sees
them only when assigned; the dashboard "Overdue Tasks" card and the nav
badge stay board only.

## A full REST API, alongside the web UI

`/api/v1/tasks` covers list (with an optional `list_id` filter),
retrieve, create, update, delete, a dedicated `POST .../move`
endpoint that runs the same `move_task()` logic the web UI's
drag-and-drop uses, and `.../{id}/comments` (list/add) plus
`.../{id}/comments/{comment_id}` (delete) for the comment thread (issue
#108, see "Comments" above). `/api/v1/tasks/lists` (registered before the
`/{task_id}` routes so a literal path like `/lists` is never captured by
a `{task_id}` path parameter) covers the equivalent CRUD + move for
columns, plus `DELETE .../lists/{id}?move_to_list_id=...` for the
reassign-then-delete flow above. Admin/board only (`require_admin_api`),
matching the web UI's permission level -- unlike most modules, viewing
is not open to regular members here (see the ADR entry for why).

**Breaking change (issue #100):** `status` (`TODO`/`IN_PROGRESS`/`DONE`)
on the task endpoints was replaced by `list_id`. There's no versioning
scheme in this API to preserve the old shape alongside the new one, and
once lists are user-renameable/addable, "status" has no stable meaning
left to preserve.

**Breaking change (issue #109):** `assigned_to_id` (a single, optional
user id) was replaced by `assigned_to_ids` (a list) on
`KanbanTaskCreate`/`KanbanTaskUpdate`/`KanbanTaskOut`, same
no-versioning rationale as the `status` -> `list_id` change above.

**Breaking change (issue #259):** `tags` on `KanbanTaskCreate`/
`KanbanTaskUpdate` must name predefined tags (`GET /api/v1/tasks/tags`,
matched ignoring case); an unknown name is now a 400 instead of creating
a free-text tag. Responses are unchanged -- `KanbanTaskOut.tags` is still
a list of names. New: `GET`/`POST /api/v1/tasks/tags`,
`PUT`/`DELETE /api/v1/tasks/tags/{id}` (registered before `/{task_id}`).

## A naming collision found while building this

`app/schemas.py` already defined `TaskBase`/`TaskCreate`/`TaskUpdate`/
`TaskOut` for `WorkTask`. Python doesn't error on a duplicate class
name in the same module -- it silently lets the later definition shadow
the earlier one. This first went unnoticed (both sets of names looked
individually correct in isolation) and broke `api_work_hours.py`'s task
endpoints at runtime, caught by the existing
`test_task_lifecycle` test in `tests/test_work_hours.py`. Fixed by
prefixing this module's schemas `KanbanTask*` instead, with a comment
in `app/schemas.py` explaining why -- worth checking for whenever a new
module's domain noun (here, "task") is generic enough to already be in
use elsewhere.

## Testing

`tests/test_tasks.py` covers: default placement in the first list at the
end, cross-list moves (and that the old list compacts correctly),
same-list reordering, delete closing the gap in the remaining list,
field updates, list create/rename/reorder, deleting an empty list,
deleting a list with cards (reassignment, order preserved, target
renumbered), the "can't delete the last list" and
"non-empty delete needs a target" 400s, the admin/board-only permission
boundary on both the web UI and the API (403 for a readonly member, on
both task and list endpoints), the full web create/edit/move/delete flow
for both cards and lists, the module-disabled-returns-404 case,
setting/updating/clearing `priority` via both the API and the web
form (including that the priority badge disappears from the rendered
board once cleared), (issue #109) creating/reading a task with
multiple assignees, resyncing the assignee set on update (including
that omitting `assigned_to_ids` from a `PUT` body leaves existing
assignees untouched), the web form's checkbox grid pre-selecting
existing assignees on edit, (issue #108) adding/listing/deleting
comments (both web and API, plus the 404s for a comment on a
nonexistent task or a nonexistent comment id), and (issue #119) that
the board renders the right `data-search-text`/`data-priority`/
`data-tags`/`data-assignee-ids`/`data-due-month` attributes (including
comment content folded into the search text) and that the tag/owner
filter dropdowns only offer options actually present on the board, and
(issue #120) that the sort dropdown and its options render -- the
search/filter/sort behavior itself is client-side JS, untestable via
`pytest`, so these tests only cover the server-rendered data/markup it
reads.

Done lists (issue #257): into/out of a done list, a manual "Done"
surviving moves between normal lists, flagging backfilling the cards
already in a list, done cards excluded from overdue (board and
dashboard), the board's "no done list" notice. Predefined tags (issue
#259): unknown tags rejected by the API (400, nothing auto-created) and
the web form, tag CRUD via API and web (case-insensitive uniqueness,
colour validation, rename/recolour visible on cards, delete removing the
tag from cards), the `tags` history row, and admin/board-only access to
both tag management surfaces.

**Test-DB sharp edge:** the test suite builds its schema from
`app/models/` via `Base.metadata.create_all` (see `tests/conftest.py`),
not by running Alembic migrations -- so migration `0054`'s seeded
"To Do"/"In Progress"/"Done" rows never exist in tests. Any test that
creates a `Task` needs to seed its own `TaskList` rows first (see
`_seed_lists()` in `tests/test_tasks.py` and `_seed_task_lists()` in
`tests/test_sample_data.py`, both of which mirror the migration's seed
data). `app/sample_data.py`'s `_seed_tasks()` looks its three default
lists up by name for the same reason -- it runs after migrations in
production, but tests have to seed them manually first.
