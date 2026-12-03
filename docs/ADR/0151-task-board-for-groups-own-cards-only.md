# Task board for groups: own and assigned cards only

**Context:** ADR 0034 made the task board admin/board only, for viewing
and editing. Issue #456: other people (the water team, the electricity
team, ...) should work on their own tickets on the same board, without
seeing the board's internal cards.

## Decision

1. **`tasks` joins the group permission matrix** (`MODULES` in
   `app/permissions.py`), like every other module. No new role, no
   per-card ACL. Existing groups get no rights by default, so nothing
   opens up on update.
2. **Full access (admin/board, or a full-access group) sees every card.
   Everyone else sees only cards they created or are assigned to**
   (`_visible_to()` in `app/routers/tasks.py`). A card outside that set
   is a 404, not a 403, so its existence doesn't leak.
3. **What the levels mean for a group user:** Read = see and comment;
   Write = create, edit, move, assign on visible cards; Delete = only
   cards they created themselves. Comments: they delete only their own.
   Lists, tags, the activity export, the "/" link picker (#455) and its endpoints and
   adopting Deck cards stay board only (`require_admin`).
4. **Web UI only.** The REST API (`/api/v1/tasks`) keeps its own
   admin/board check; opening it would mean the same filter in the
   JWT role system (CLAUDE.md: the two are deliberately separate).
5. **The web form now records `created_by_id`** on create. Before this
   it was only set by the API, which didn't matter while everyone saw
   everything; cards created earlier through the web stay creator-less
   and are visible to group users only by assignment.

**Drag and drop on a filtered board:** the browser sends the index among
the visible cards; the router translates it to the index among all cards
(drop in front of the visible card at that index, or right after the last
visible one), so hidden cards keep their order.

**The nav overdue badge and the dashboard card stay board only:** both
count every card, which would leak the number of hidden ones.

Supersedes point 2 of ADR 0034 for the web UI.
