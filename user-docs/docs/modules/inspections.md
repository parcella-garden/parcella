# Inspections

Once or several times a year, board members walk the plots and check
that each one follows the law and the club's rules. Parcella records
each check-up: who was there, what you could see, and a red, yellow or
green rating for every point on your club's checklist. You can filter
for red ratings, see which plots are still open in a round, and compare
each check-up with the plot's previous one.

!!! info "Who can use this"
    - The module switch is **Parcel inspections** under **Administration
      → Turning modules on and off**. It is **on** by default.
    - The **Board** and **Administrator** roles, and members of a group
      with **Full access to every module**, can do everything.
    - Everyone else needs the **Inspections** permission in one of their
      [groups](../administration/groups.md):
        - *read*: see inspections, rounds and the comparison;
        - *write*: create rounds, record and change inspections, close
          and reopen rounds;
        - *delete*: delete inspections and empty rounds.
    - The **checklist** is set up by administrators, see
      [Custom fields](../administration/custom-fields.md).
    - Members never see inspection results in Parcella.

## The checklist

Every club checks different things, so the checklist is yours to set
up. Open **Administration → Custom fields** and choose **Inspection
checklist** (or click **Edit checklist** on the inspection list).

The checklist starts empty; you add every item yourself. Pick the field
type that fits what you want to record:

| You want to record | Field type | Example |
|---|---|---|
| A grade from good to bad | **Traffic light (red/yellow/green)** | Cultivated area |
| Something found or not, and also whether you checked it at all | **Choice** with the choices "yes" and "no" -- leaving it on "–" means not checked | Plants that don't belong (neophytes, conifers); More than one building; Hedges and fences as required |
| Something that only matters if something else exists | **Group (yes/no with sub-fields)** | Pool exists → too large |
| A remark | **Long text** | Remarks on the summer house |

The **Overall rating** of an inspection follows the worst traffic light,
so with a single traffic light such as "Cultivated area" it follows that
one. You can always change it by hand.

!!! tip
    Archiving an item hides it from new inspections, but the ratings
    already given are kept and come back if you restore it.

## Inspection list

![Inspection list](../assets/screenshots/inspections/list.png)

Open **Inspections** in the menu. The newest inspections come first.

| Field / button | What it does |
|---|---|
| **Rounds** | Opens [Rounds](#rounds). |
| **Edit checklist** | Opens the checklist in the custom fields. Administrators only. |
| **New inspection** | Opens [Recording an inspection](#recording-an-inspection). Needs *write*. |
| **All rounds** | Only the inspections of one round. |
| **All plots** | Only the inspections of one plot. |
| **From** / **To** | Only inspections on or between these dates. |
| **Any overall rating** | Only inspections with a red, yellow or green overall rating. |
| **– custom field –** | Pick one checklist item, then what to look for: for a traffic light **Red**, **Yellow** or **Green**; **filled in** / **empty** for any item. |
| **Filter** / **Reset** | Applies the filters, or clears them all. |

| Column | What it shows |
|---|---|
| **Date** | The day of the inspection, linked to its page. |
| **Plot** | The plot that was checked. |
| **Round** | The round it belongs to, if any. |
| **Overall rating** | Red, yellow or green. |
| One column per traffic-light item | That item's rating. |

## Rounds

![Rounds](../assets/screenshots/inspections/rounds.png)

A round is one walk over the plots, for example "Spring walk 2027".
**Inspections → Rounds** lists them, open rounds first, with the number
of plots checked so far. Under **New round** enter a **Name** and, if
you like, the date it's **Planned for**, then click **Create**.

### A round's page

![A round's page](../assets/screenshots/inspections/round.png)

The page shows "*n* of *m* plots checked", counting every active plot.

| Part | What it does |
|---|---|
| **Still open** | Active plots without an inspection in this round. **Check now** opens a new inspection with the round and the plot already filled in. |
| **Checked** | The plots checked in this round, with the date and overall rating, linked to the inspection. |
| **Edit round** | Change **Name**, **Planned for** and **Notes**. Needs *write*. |
| **Close round** / **Reopen round** | A closed round can't be chosen for new inspections and has no **Check now** buttons. Its inspections stay as they are. |
| **Delete round** | Only for a round without inspections. Needs *delete*. |
| **Show in list** | The inspection list, filtered to this round. |

Common areas and terminated plots aren't counted as open, but you can
still record an inspection for them.

## Recording an inspection

![New inspection](../assets/screenshots/inspections/form.png)

Click **New inspection**, or **Check now** on a round's page.

| Field | What to enter |
|---|---|
| **Plot** | Required. |
| **Date** | Required; today's date is filled in. |
| **Round** | The round, or "– no round –" for a check-up outside any round. Each plot can be checked only once per round. |
| **Checked by** | Who did the check. Your own name is filled in; add the others. |
| **Member present** | **Yes**, **No** or **not recorded**. |
| **Plot seen from the inside** | **Yes**, **No** or **not recorded**: whether you could see the plot from the inside, not just over the fence. |
| **Checklist** | Your club's checklist items. For a traffic light, click **Green**, **Yellow** or **Red**, or **–** for not rated. |
| **Overall rating** | Follows the worst checklist rating until you pick one yourself. Left empty, the worst rating is used. |
| **Notes** | Anything else worth recording. |

Click **Save**. If something is missing or wrong, the form shows why
and keeps what you entered.

## An inspection's page

![An inspection with the comparison](../assets/screenshots/inspections/detail.png)

The top card shows the plot (linked to its page), **Checked by**,
**Member present**, **Plot seen from the inside** and the **Notes**.

The card **Checklist** compares this inspection with the plot's
previous one ("Compared with the inspection of …", linked). There is a
column for each date, and a **Change** column:

- **better** / **worse**: a traffic light went up or down;
- **unchanged**: same value as last time;
- **changed**: a different value (for items that aren't traffic lights);
- **not set before**: the previous inspection had no value for it.

For a plot's first inspection, the card says "No previous inspection of
this plot" and only shows this inspection's values.

**Edit** changes the inspection (needs *write*); **Delete inspection**
removes it with its checklist for good (needs *delete*).

On a [parcel's](parcels.md) page, the card **Last inspection** shows the
date and overall rating of its newest inspection, and links to **All
inspections of this plot**.

## Related

- [Custom fields](../administration/custom-fields.md)
- [Parcels](parcels.md)
- [Roles, groups and permissions](../getting-started/roles-and-permissions.md)
