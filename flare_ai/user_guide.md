# FLARE-ELN user guide

Reference for the website in this repository, not live laboratory data. Labels
in bold correspond to visible controls. Relative links refer to FLARE-ELN, not
LM Studio. Examples are fictional. Update this manual when the website changes;
a deployed version may differ. Source files at the end of each topic document
where its instructions were verified.

## overview
### Navigation, tables and forms

FLARE stands for FAIR Lab Animal Records & Experiments; ELN means electronic
lab notebook. FLARE-ELN is species-generic: use **animals** unless a specific species is
established by the user or the records. Legacy code names such as `Mouse`,
`mouse_id`, `search_mice` and the `/mice/` URL do not restrict records to mice.

Sign in with your website account. The navigation has **Home**, **Animals**,
**Procedures**, **Projects**, **Services**, **Reports**, **Needs attention**,
**Lines & Crossings** and **Settings**. Your coloured name tag at the top right opens **User
settings**; the tag also shows your role (Read-only, Researcher, Lab Manager or
Administrator) below your name; **Enter code** sits beside it. Only technical superusers see **Admin**. **Log out** ends your website session.
Breadcrumbs and **Back to …** return to the surrounding page.

- [Animals](/mice/) lists animals across protocols, including older records
  without a protocol.
- [Procedures](/procedures/) groups animals by project licence and protocol.
  A protocol with a blank licence (one that does not allow regulated
  procedures, such as breeding or holding) appears under every licence.
  The Home card **Experimental animals and procedures** opens this area.
- [Projects](/projects/) organises research as Project → Experiment → Recording.
  A regulatory project licence is separate from a research Project.

Each level has its own colour and icon: Projects are violet with a folder,
Experiments teal with a flask and Recordings amber with a trace. A project's
experiment list is headed by the project's name under the label **Project**;
an experiment's recording list is headed by the experiment's name under
**Experiment · in <project>**, which links back to the project's experiments (or to Services for a service
experiment). The add, edit and delete pages and the breadcrumb trail use the
same colours and icons.
- [Services](/services/) contains lab-wide service experiments, such as
  genotyping when configured. A service card opens its recordings. Everyone,
  including Read-only users, can view Services. Adding and editing service
  records needs the **Services** permission (lab managers and administrators
  always have it).
- [Reports](/reports/) includes the Home Office Return and an Animals shortcut.
- [Lines & Crossings](/lines-crossings/) is the genetic catalogue. All signed-in
  users can browse; lab managers, administrators and researchers with its
  additional capability can manage it.
- [Settings](/settings/) (Researcher or higher; hidden from Read-only users)
  holds the workspace configuration allowed by your role; see settings.
  Personal **User settings**, where you change your attribution-tag colour and
  account password, opens from your name tag in the header for every user.

On lists, enter filters and press **Apply filters**; **Clear filters** resets
them. Some lists first require **Show filters**; **Hide filters** collapses the
controls. Linked column headings change sorting. **Rows** controls page size
where offered; pagination opens further results. The count is the displayed
range and total, not proof that every matching record is currently displayed.
Check filters and status tabs when something appears missing.

Tick row checkboxes to select records. The checkbox in the table header
selects displayed rows, not every record on every page; untick it to clear the
selection. Shift-click selects a range. Verify the selection count. On Animals,
selecting rows changes **Add animals** to **Edit selected**. On Procedures it
changes to **View selected**, which opens a summary first. Clear the selection
to create new animals instead.

Long table Notes and Recording paths have **Show more**/**Show less**. Hidden
table columns do not imply that stored values are absent.

On forms, follow field labels and help text. People fields such as
**Members** and **Owner** are searchable: click the box or start typing a name
or login to filter the list, then click a person or use the arrow keys and
Enter. Chosen people appear as coloured tags; **×** removes one, and Backspace
in the empty box removes the last. Date widgets use the browser's
date control; dates are commonly displayed as day/month/year. Tabs organise one
form: switching tabs does not save it. The main save action also appears in the
page action bar on relevant forms. **Cancel** leaves without submitting that
form. Read the error summary and field errors after a failed save; animal tabs
can show **contains errors**. Existing procedure edits and image management
have separate saves; cancelling the main form does not undo those operations.

Detailed topics: animal_ids, add_animals, edit_animals, genetics, parentage,
procedures, projects, recordings, history, files_and_images,
spreadsheet_import, reports, sharing, user_roles and settings. The assistant
explains these workflows and can prepare a temporary Add animals draft from a
conversation. The returned link opens the normal populated form for review;
the assistant cannot click Save, submit the form or create records. Use
search_mice for its supported live animal searches. This manual cannot
establish which laboratory records or files actually exist. Missing edit or
configuration controls usually reflect the signed-in user's role, capability
or project/experiment membership; see user_roles.

Sources: lab/navigation.py; lab/ui.py; lab/templates/lab/base.html;
lab/templates/lab/components/filter_form.html; lab/templates/lab/components/table.html;
lab/static/lab/app.js; lab/static/lab/table_text.js; lab/static/lab/user_picker.js.

## animal_ids
### Animal ID (mouse_id) versus Local identifier

**Animal ID** is the unique identity of an animal record in FLARE-ELN. The model
calls it `mouse_id`; this legacy name means **Animal ID** for any species,
not just mice. It links procedures, genotypes and recordings to that animal. Every
animal needs one; two records cannot share it. An assigned ID can come from
your animal management system, but FLARE-ELN does not automatically retrieve
records from Labtrack.

**Local identifier** is an optional marking such as a tattoo or ear clip.
**Local ID type** is **Other**, **Tattoo** or **Ear clip**. Leave the identifier
blank for an unmarked animal. The legacy model field is named tattoo even for
other marking types. A marking such as `3` can recur in different litters; it
is not globally unique. Use birth date, breeding pair and crossing to distinguish
them. Matching local markings do not prove two references mean the same animal.

Example: Animal ID `LAB-00123`, Local ID type **Ear clip**, Local identifier `3`.
Use the unique Animal ID when linking that animal to a recording. When importing
local markings, explicitly confirm the actual animal match.

In **Add animals**, each Animal ID is **Prefix** directly followed by an entry
in **Numbers**. Prefix `LAB-` and Numbers `001,002` gives `LAB-001`, `LAB-002`;
leading zeros are preserved. For one arbitrary ID put its full value in Prefix
and leave Numbers blank. Prefix can be blank for complete numeric IDs in
Numbers. Numbers is not the local marking field: enter markings in the animal
rows separately.

**No ID available — generate IDs** generates a prefix from birth date, crossing
and breeding pair, then appends each Number. These IDs are **Temporary**.
Manually entered IDs are **Assigned**; older records can have status **Unknown**.
ID status differs from animal status **Alive/Deceased**. Temporary IDs work for
ELN links and can later be renamed to assigned IDs.

To rename, open an Animal summary → **Edit animals** → **Animal IDs**. Edit the
ID, tick **Confirm Animal ID changes**, then **Save changes**. Procedures,
genotypes, recording links and share identities are retained; the new ID becomes
Assigned. IDs must be nonempty, unique and at most 100 characters. Editing birth
date or a local marking is separate from renaming an Animal ID.

Sources: lab/models.py (Mouse); lab/forms/common.py; lab/forms/litter.py;
lab/forms/bulk_mice.py; lab/utils.py;
lab/templates/lab/components/mouse_ids_editor.html.

## add_animals
### Add one animal or several animals

1. Open [Animals](/mice/) → **Add animals**, with no rows selected. Alternatively,
   open **Procedures**, choose the licence and protocol, then **Add animals**;
   that route preselects the protocol. The form opens in a popup over the
   table; **Open full page** shows it as a normal page, and Ctrl/Cmd-click opens
   it in a new tab. **Cancel**, **Close** or Esc close it, asking first if you
   have unsaved changes; clicking outside does not. After saving, the table
   refreshes and the popup shows the new animals' summary. Adding animals from
   a recording's animal selector still uses full pages.
2. In **Animal IDs**, enter **Prefix** and **Numbers**. Prefix `LAB-` and Numbers
   `1,3,5-7` creates five animals: LAB-1, LAB-3, LAB-5, LAB-6, LAB-7. For one
   arbitrary ID, put the full ID in Prefix and leave Numbers blank. Ranges must
   ascend; repeated numbers and existing IDs are rejected. Maximum: 500 animals
   per batch.
3. If you lack assigned IDs, check **No ID available — generate IDs**. Supply
   **Date of birth**, **Breeding pair**, an existing **Crossing**, and Numbers.
   The generated prefix is read-only while checked; uncheck to enter your own.
4. In **Animal details**, fill shared origin, animal status and protocol values.
   **Protocol** is required even when no regulated procedures are planned.
   Choose the configured appropriate protocol. **Protocol start date** differs
   from birth date. **Max severity** and **Cull date** describe the animal.
   Expand **Notes (optional)** for shared notes.
5. Select an existing **Crossing** from suggestions. Fill each animal's Local
   identifier, Sex and per-line genotype. Multiple animals use **Genotype
   details**; for one animal these controls sit within **Animal details**.
   Crossing is required for new animals. Local markings are optional in manual
   creation, including generated-ID mode; spreadsheet generated IDs have
   additional requirements.
6. Expand **Individual animal overrides** for animals differing from shared
   values. Open an animal and check the specific fields to override. Unchecked
   fields follow shared values; checked blanks clear optional values.
7. **Parents and offspring** accepts optional mother/father IDs and individual
   overrides. **Procedures** builds an optional pending list if the protocol
   permits it. Save animals before adding **Experimental records**.
8. Review all tabs and press **Add animals** to commit. If a possible duplicate
   warning appears, compare existing records first. **Save as new animal anyway**
   confirms a genuinely different animal. It does not bypass errors such as an
   already-used Animal ID.

Rows normally refresh when IDs or crossing change. If this fails, use **Retry
updating animal rows**. Without JavaScript, use **Update animal rows** before
saving after such changes. Verify the previewed animals, markings and genotypes.

Sources: lab/forms/litter.py; lab/forms/genetics.py; lab/utils.py;
lab/templates/lab/add_animals.html; lab/templates/lab/components/litter_individual_editor.html;
lab/templates/lab/components/possible_duplicate_warning.html.

## edit_animals
### View and edit animals, including bulk changes

Click an Animal ID in **Animals** or **Procedures** to open its **Animal
summary**. For several animals, tick rows in Animals → **Edit selected**, or
Procedures → **View selected** → **Edit animals**. A summary also offers
**Share animal(s)** and **Generate report**.

Summaries open in a popup over the current page, so the list and its filters
stay where they were. This includes a recording's **Summary**/**View all**
link in the Recordings table. Close it with **Close**, Esc or by clicking outside it;
**Open full page** shows the standalone summary, and Ctrl/Cmd-click on an
Animal ID opens it in a new tab. Animal IDs inside the popup (parents,
offspring, genotype rows) open in the same popup. **Edit animals**, procedure
**Edit** links and **Generate report** open full pages; saving or cancelling
an edit returns to the page you were on with the summary popup reopened.
Deleting animals returns without reopening it.

The summary has **Animal details**, **Genotype details** for multiple animals,
**Parents and offspring**, **Procedures**, and **Experimental records**. Expand
differing summary values to see individual details. Multiple-animal summaries
normally start on Genotype details; single-animal summaries embed genetics in
Animal details. Editing also offers **Animal IDs**. Check **Selected animals**
before applying shared changes.

1. In **Animal details**, check each shared field you intend to update and enter
   its value. Unchecked fields stay unchanged. A checked blank clears an optional
   value; required fields still need values.
2. **Notes** offers **Leave unchanged**, **Append** and **Replace**. Append adds
   text; Replace overwrites existing notes, and Replace with blank clears them.
3. Use checked **Individual animal overrides** for values differing per animal;
   they take precedence. Local identifiers, sex and per-line genotypes are in
   the animal table (embedded in Animal details for one animal).
4. Use **Genotype details** for shared/individual genotype choices. A crossing
   change requires its update checkbox. Use **Parents and offspring** for
   explicitly selected parent changes and **Animal IDs** plus **Confirm Animal
   ID changes** for renames.
5. Press **Save changes**. This applies animal changes and pending new procedures.
   Existing procedure changes have their own preview/save workflow.

**Delete selected** opens a separate confirmation page. Review the animals and
impact before completing **Delete selected animals**. This archives the animal
instead of erasing its scientific record: its procedures, family relationships
and recording links are retained. Archived animals disappear from normal
animal selection and are read-only. Open **Animals → Archived animals**, filter
if needed, then open the Animal ID or press **Restore**. Confirm **Restore
animal** to return it and its retained relationships to normal use without
changing its biological Alive/Deceased status. Deletion and restoration are
recorded in History and must be done by a Researcher or higher, not the guide
tool.

Sources: lab/templates/lab/animal_summary.html; lab/templates/lab/edit_selected_mice.html;
lab/templates/lab/delete_selected_mice.html; lab/templates/lab/archived_mice.html;
lab/templates/lab/restore_mouse.html; lab/forms/bulk_mice.py;
lab/templates/lab/components/individual_animal_overrides.html; lab/static/lab/app.js.

## genetics
### Lines, crossings and genotype results

A **Line** is a genetic catalogue entry, with aliases for alternative names.
A **Crossing** is an approved combination of lines in one species. It determines
the animal's per-line genotype fields. Crossing describes the background, not
the actual genotype result: animals from one crossing can have different calls.
Use the configured genotype categories rather than assuming universal labels.

In animal creation/editing, type in **Crossing** and select a suggestion.
Suggestions include constituent line aliases. Arbitrary typed text does not
register a crossing. Multiple animals use **Genotype details**; one animal has
genetics within **Animal details**.

Each line starts with **Select individually** checked: enter results per animal.
Uncheck it to choose a shared result for that line. The result immediately fills
matching rows and disables their individual cells. Check it again to edit them
separately; the last displayed results remain. Other lines are unaffected.
On existing animals **Leave unchanged** preserves separate values. Mark
**Uncertain** where appropriate. A crossing change requires its update checkbox;
individual crossing overrides take precedence. Changing crossing can remove
genotype calls for lines outside the new crossing.

Browse [Lines & Crossings](/lines-crossings/). The bar at the top stays in view
as you scroll: the **Lines**/**Crossings** tabs (underlined, as on Procedures) on
the left, and the **Species** and **Name** filters on the right. The letter index
and the table follow. Everyone can browse; management requires a lab manager,
administrator or Researcher with the **Lines and Crossings Manager** capability.
**Add lines** and **Create crossing** are at the top right of the page.

The forms open in a popup over the table, like the Edit project and Add animals
forms. Saving closes it and refreshes the table on the same tab, filters and page
(creating a crossing from the Lines tab switches to Crossings); errors stay in
the popup. **Cancel**, **Close** or Esc close it, asking first if you have
unsaved changes. **Open full page** and Ctrl/Cmd-click open the form as a page.

- **Add lines**: select Species, enter comma-separated **Line names**, optional
  **Aliases**, and **These are wild-type/reference lines** if applicable, then
  press **Add lines**.
- **Create crossing**: select Species, use **Line search**, select the intended
  lines, then **Create crossing**. All must belong to that species; single-line
  crossings are supported.
- A line's **Edit** changes its name/aliases with **Save changes**. A crossing
  with multiple lines offers **Edit order**, **Move up**/**Move down** and
  **Save order**; this changes line order, not membership.

Ask staff to register missing entries rather than choosing a vaguely similar
line. Genotype labels are configured in **Settings → Genotype categories**.
Imported genotypes update the animal's current calls; recordings do not hold
separate historical genotype snapshots.

Sources: docs/animal-genotypes.md; lab/forms/genetics.py; lab/forms/bulk_mice.py;
lab/templates/lab/lines_crossings_page.html; lab/templates/lab/catalogue_form.html;
lab/views/genetics.py.

## parentage
### Parents, offspring and matching recorded parent IDs

Open **Parents and offspring** in an animal add/edit form. Mother and father
are optional: enter external text without creating a parent record, or link an
existing ELN animal. The website does not retrieve external parent information
from Labtrack.

Type for suggestions and select the intended parent. Leaving the field or
pressing Enter resolves a unique exact Animal ID, ignoring case and surrounding
whitespace. Enter checks without submitting the form. Partial/ambiguous text
stays external unless a suggestion is selected. Local markings are not used to
establish parent identity.

New animals can share parents or have individual overrides. Existing-animal
editing groups by current parent pair; check **Update mother/father** for the
role being changed. Individual overrides take precedence. **Remove parent**
asks for confirmation and stages removal until **Save changes**. Checked blank
values clear parents. Self-parenting, the same linked animal in both roles and
ancestry cycles are blocked. Sex/birth-date conflicts can produce warnings.

The summary's **Parents and offspring** tab loads confirmed parents and
offspring. Linked IDs open summaries; **View parents** opens the linked parent
selection. **View all** opens an offspring group; **View all offspring** opens
the whole recorded set. This is only confirmed ELN parentage, not a complete
colony history. Shared external text does not establish sibling identity.
If loading fails, use **Retry loading parents and offspring**.

If parents were added later, go to **Settings → Maintenance** → **Find matching
parents**. Scanning changes nothing. Review matches, uncheck unwanted ones and
press **Link selected parents**. Eligible matches across all pages start
selected; Previous/Next retains choices, and the final action covers selections
on every page. Unique exact Animal ID matches are offered; ambiguous/missing
parents stay text. Original text is preserved and confirmed links are not
overwritten. Scans expire after one hour; scan again if records changed.

Sources: docs/animal-parentage.md; lab/templates/lab/maintenance.html;
lab/templates/lab/components/parent_editor.html; lab/templates/lab/animal_summary.html.

## procedures
### Add and edit animal procedures

Open [Procedures](/procedures/), choose the licence and protocol tabs, and find
the animals. With a protocol selected, the page is headed by the protocol's name,
with "Procedures · Licence <reference>" above it. Procedures and the other
animal pages use the default blue and a mouse icon.
The **Licence** row switches licence; a green dot marks licences where you can
add and edit animals (not shown to Administrators, who can work under every
licence), and inactive or expired licences are greyed with a tag. The
**Protocol** row lists the licence's protocols, separated by thin vertical
lines; hovering a protocol that applies to every licence says so. A long
protocol row scrolls sideways. The matrix shows their procedures by type: each cell shows who
performed the latest procedure of that type ("Done" if nobody was recorded) and
"N procedures" when there are several; click a cell to open the animal's
Procedures tab. An empty cell (—) shows **+ Add** when you hover over it or tab
to it, on protocols where you can edit animals; click it to open that animal's
editor on the Procedures tab with the procedure type already chosen, then fill
in the date and the rest, **Add procedure** and **Save changes**. An animal whose severity experienced exceeds its protocol's
maximum shows "Exceeds protocol max" in the Severity column. **View all animals**
opens the ungrouped list. Tick animals → **View selected** → **Edit animals**,
or open one Animal ID → **Edit animals**. Open **Procedures**.

Under **Add new procedure**, enter **Procedure type**, **Date**, **Performed
by** and Notes, then **Add procedure**. The signed-in user is selected initially;
another eligible research collaborator can be selected. Repeat for further entries.
These are pending until the main **Save changes**, which creates one procedure
per entry for every selected animal. It does not replace an existing procedure
of the same type. During animal creation, the final **Add animals** saves them
instead. Review/edit/remove pending entries before the final save.

Disabled fields can mean the selected protocol does not allow regulated
procedures. Use the correct protocol; do not change it just to bypass the
restriction. Moving an animal to a protocol that disallows regulated procedures
requires removing existing procedures first.

For existing procedures, tick the exact procedure rows and the fields to change.
Enter new values → **Preview procedure changes** → review Before/After →
**Save procedure changes**. Checked blanks clear optional dates, performers or
notes. Previews expire after one hour. These edits save separately from animal
details. A procedure row's **Edit** opens an individual editor with **Save
procedure**. To remove an erroneous procedure from active use, enter the
required **Cancellation reason** and press **Cancel procedure**. In bulk, select
the exact procedure rows, enter the reason and press **Cancel selected
procedures**. Cancellation retains the procedure and its reason in the animal's
History; it is not a hard deletion.

The read-only summary lists procedures; use **Edit animals** to change them.

Sources: lab/templates/lab/procedure_page.html; lab/forms/procedures.py;
lab/templates/lab/components/litter_procedure_editor.html;
lab/templates/lab/components/existing_procedure_editor.html; lab/forms/mice.py.

## projects
### Projects, experiments and services

**Project → Experiment → Recording** is the research hierarchy. A Project groups
research; an Experiment belongs to a Project and selects the recording type;
a Recording is one dated entry with metadata, optional animals, notes and paths.
A regulatory project licence is separate from a research Project.

1. A Researcher or higher opens [Projects](/projects/) → **Add a project**.
   Enter Name, Description, Start date, End date, Active and **Members** as
   applicable, then **Save project**. End date must not precede start date. The
   creator becomes the project's owner and a member automatically.
2. Open the Project → **Add an experiment**. Fill its name/description/dates,
   choose a registered active **Experiment type**, then **Save experiment**.
   If a typed name matches several types, choose the full name or keep typing.
3. Open the Experiment → **Add one recording** or **Import from spreadsheet**.
   Its type determines the recording fields, units, defaults and validation.

Projects have **Active**/**Inactive** tabs; Experiments have **Current**/**Archived**.
Use the appropriate tab for older items. **Show filters** opens the filters.
Projects filter by Name and **Member**; Experiments by Name, **Member**, Type,
Description and start date (**Started from**/**Started until**). **Member**
accepts a login name, first name, surname or full name (for example "Ada
Lovelace") and matches the people shown in the Members column. Tick **Show only
my projects** or **Show only my experiments** to list only those you own or are
a member of (for experiments, including through the project). Row **Edit** links open the forms in a
popup over the table; **Save changes** applies edits, closes the popup and
refreshes the table. Errors stay in the popup. **Cancel**, **Close** or Esc
close it (asking first if there are unsaved changes); clicking outside does not. Inactive/Archived are status changes, not record
deletions. An Experiment's type is locked once it contains recordings.

Projects and experiments are visible workspace-wide, but modification is
collaborative and membership-based. A project member can edit that project and
all its experiments and recordings. An experiment's effective members are its
own additional members plus inherited project members and the project and
experiment creators. Experiment-only membership does not grant access to other
experiments. Lab managers and administrators can modify records and manage
membership throughout the workspace. Where permitted, use the **Members** field
on Edit forms. Services has no members: anyone can view it, and the
**Services** permission on each account controls who can add and edit records.

Each ordinary project has an **owner**, who manages its members. The
**Creator** shown on the Edit page never changes, but ownership can be handed
over:

- The owner manages project members and the members of every experiment in
  the project. An experiment's creator manages that experiment's own members.
- To hand over, the owner opens **Edit**, chooses another member in **Owner**
  and saves. An owner cannot remove themselves from **Members**, or leave the
  project without an owner, until someone else is the owner.
- Lab managers and administrators can choose any member as **Owner** or set
  **No owner**. If they remove the owner from Members, they must choose a new
  owner or **No owner** in the same save.
- Older projects created before roles existed may have **No owner**. A
  researcher who saves the project with at least one member selected becomes
  its owner and stays a member. If an ownerless project already has members,
  only those members can do this. Editing only the name, dates or description
  does not change the owner.
- Services have no owner or members.

[Services](/services/) holds lab-wide experiments. Select a service card, such
as Genotyping if configured, to use the same recording/import workflows. Service
names depend on configuration. Researchers or higher register experiment types
through **Settings → Recording types**.

Sources: lab/forms/projects.py; lab/forms/project_ownership.py; lab/views/projects.py; lab/access.py; lab/ui.py;
lab/templates/lab/projects_page.html; lab/templates/lab/experiments_page.html;
lab/templates/lab/services_page.html.

## recordings
### Create, edit and find recordings

1. Open **Projects** → Project → Experiment, or a **Services** card, then
   **Add one recording**.
2. Enter **Date**, required type-specific fields, optional **Recording paths**
   and **Notes**. Date is required. Other required fields and units depend on
   the configured recording type.
3. Under **Animals**, press **Add animals**. In the selector, filter/find
   animals, tick rows and press **Add selected animals** to return. That
   selector also offers **Add animals** to create missing records. Verify
   the selected Animal IDs.
4. Optionally attach images under **Media**, then **Save recording**.

Animals are generally optional. **Genotyping is an exception**: it needs at
least one animal; each must have a crossing, and all must share one crossing.
The genotyping crossing is inferred. Use separate records for different
crossings. Linking animals does not copy them or create genotype snapshots.

The table's **Edit** action appears when you may modify the experiment. It
opens the Edit recording form in a popup over the table. Edit fields or the
animal selection → **Save changes**, which closes the popup and refreshes the
table; errors stay in the popup. **Cancel**, **Close** or Esc close it (asking
first if there are unsaved changes); clicking outside does not. **Add animals**
continues on full pages and returns to the full Edit recording page. Effective experiment
members can modify any recording in it; the recording owner remains creator
attribution, not an edit boundary. Lab managers and administrators can modify
all recordings. The Edit page also shows the recording's **History** at the
bottom. **Share** provides a code/link. **Images (N)** opens registered image attachments. Expand
multi-animal cells for IDs; **View all** opens their combined summary.

Use **Show filters** → available fields → **Apply filters**. Fields vary by
recording type. Notes/paths can be hidden in tables but still available in the
form. Long text has **Show more**/**Show less**. **Export recordings** opens
export options. To delete, tick recording rows → **Delete selected** → review
and complete the separate confirmation. Only permitted recordings can be
deleted. Deleting a recording does not delete its animals.

An animal editor's **Experimental records** also offers service **Add record**
links. Its **Add recording** row lets you choose Recording type → Project →
Experiment, then **Add record** to open a compatible form with those animals.
Only available compatible destinations appear. Save new animals first. Existing
records in that tab offer **See in Experiment** to open their originating list.

Sources: lab/forms/recordings.py; lab/models.py (Recording.can_be_modified_by);
lab/templates/lab/recordings_page.html; lab/templates/lab/components/recording_form_fields.html;
lab/templates/lab/select_recording_mouse.html; lab/templates/lab/components/new_animal_recording.html;
lab/templates/lab/edit_recording.html; lab/ui.py.

## history
### View record history and understand retained records

FLARE-ELN keeps append-only audit events for important scientific changes. An
event shows when it occurred, the action, who made it, its source and the
changed values. **Unknown** can appear when an older or automated change has no
available user attribution. History documents changes; it is not an undo
button and cannot be edited from the website.

- Open an Animal summary and select **History**. For each selected animal this
  combines animal changes with its procedure events and recording changes that
  involved it. It records creation, edits, Animal ID renames, parentage and
  genotype changes, procedure creation/edit/cancellation, animal archival and
  restoration, and relevant recording changes. A cancellation reason is shown
  with its procedure event.
- On an Experiment's Recordings table, choose a row's **Edit** action. The
  **History** section at the bottom of the Edit recording page shows creation,
  field and animal-link edits and attachment changes captured for that
  recording. It is only reachable by users who may modify the recording.
  Recording deletion is captured too, but after deletion there is no recording
  to open; formerly linked animals can retain that event in their combined
  History.
- Spreadsheet imports, family maintenance, management commands and the web
  interface are identified separately in the Source column when applicable.

History capture starts when this feature is installed; it does not reconstruct
every change that occurred beforehand. Project and experiment metadata,
membership changes, and user-access changes are also captured for audit, but
this release has no dedicated user-facing history page for those event types.
Do not claim that a missing visible event proves a change never occurred.

Sources: lab/history.py; lab/models.py (HistoryEvent);
lab/templates/lab/animal_summary.html; lab/templates/lab/edit_recording.html;
lab/views/common.py; lab/views/recordings.py; lab/views/user_access.py.

## files_and_images
### Recording paths and attached images

**Recording paths** stores text references to raw files/folders, typically on
the NAS. Enter one path per line → **Save recording** or **Save changes**.
This does not upload, copy, analyse or open those files, scan folders or verify
all files exist. A path only works on machines with access to that location;
Mac, Windows and container mount paths can differ.

Images are separate attachments. When adding a recording, use **Media** →
**Browse images** or drag/drop, then save. For an existing recording, open
**View** → **Manage images**, or the list's **Images (N)**. Open **Add images**,
choose files and **Upload images** where shown. Effective experiment members,
lab managers and administrators can manage images; other signed-in users can
view available ones.

Accepted formats: JPEG, PNG, WebP, TIFF; up to 10 at a time, 20 MB each. Stored
files are compressed viewing copies. Multipage TIFFs use only the first page.
Keep original scientific images separately: attachments are not an archive of
full-resolution TIFFs/stacks. The gallery has **Previous**, **Next**, **Enlarge**,
**Download**, **Close** and, for permitted users, **Remove image**. Download
returns the stored viewing copy. Image operations save separately from the
recording form. Counts reflect registered attachments; availability is checked
on opening.

In spreadsheet imports, **Import settings → Media** attaches shared images to
every resulting recording. Check that this is intended.

Current AI tools do not index NAS folders, inspect TIFF/XML/ABF contents, detect
Mask.tif analysis outputs or execute Python. A folder path alone is not evidence
that a specific analysis file exists inside it.

Sources: lab/forms/recordings.py; lab/forms/recording_images.py;
lab/templates/lab/components/media_uploader.html;
lab/templates/lab/components/recording_image_dialog.html;
lab/templates/lab/edit_recording.html; lab/views/recording_images.py.

## spreadsheet_import
### Import recordings and animals from Excel or CSV

Open an Experiment's Recordings page → **Import from spreadsheet**. It needs a
recording type. Choose `.xlsx` or UTF-8 CSV → **Preview spreadsheet**. Limits:
10 MB upload, 50 MB expanded workbook, 20 worksheets, 5,000 rows/100 columns per
sheet. Formulas use cached values saved by Excel; the importer does not calculate
them. Drafts belong to the uploader/Experiment and expire after 24 hours.

Follow these seven tabs:

1. **Source & rows**: choose worksheet, header and rows. **Update preview / save
   selection** refreshes. **Select data rows**/**Clear selection** adjusts rows;
   flagged metadata starts unselected. Changing sheet/header resets mappings
   and animal resolutions. Press **Save and configure import**.
2. **Import settings**: set date interpretation, separate-row/combined layout,
   identifier rules, and shared animal Protocol, species, Local ID type and
   other values. **Distinguish reused local identifiers** helps separate repeated
   markings. Check default dates, which may initially be today. Optional Media
   is shared across all resulting recordings. Press **Save and map fields**.
3. **Recording fields**: choose a source column **or** shared value per field.
   Editing/clicking one activates it and clears the alternative; shared values
   do not fill empty source cells in column mode. Map **Animal ID** and/or
   **Local identifier** deliberately: populated Animal ID takes precedence;
   otherwise local markings are used. Optional **Mother ID**/**Father ID** map
   parents. Duplicate headers show column letters/occurrences. Press **Save
   and resolve animals**.
4. **Animals**: confirm each existing-animal match or create a new one. Local
   markings are not unique: check the Animal ID. New animals require Protocol
   and existing Crossing. Generated temporary IDs additionally require birth
   date, breeding pair and local identifier. Expand **Overrides** for individual
   details; **Save and refresh IDs** updates previews. Parent IDs can resolve
   to exact matches or remain external text. Press **Save and map genetics**.
5. **Crossings & genotypes**: map source strains to existing crossings. Suggestions
   use names, aliases or close spelling; confirm ambiguous matches. **Save
   mappings and refresh genotype fields** updates the next controls. Choose each
   line's source column or shared result → **Save genotype columns**. **Resolve
   unknown terms** maps unfamiliar labels once → **Save term definitions**.
   Individual genotype overrides are available. Results update current animal
   calls, not recording history snapshots. Press **Save and add procedures**.
6. **Add procedures**: optionally build entries with **Add procedure**. Protocols
   must allow them. Each entry creates one procedure per resolved animal even
   when it appears on several rows. Press **Save and review import**.
7. **Review & import**: inspect **Animals and proposed changes**, **Recordings
   to create**, procedures and errors. Existing-animal changes start unchecked;
   tick only approved changes. Unchecked changes preserve values. If data or
   configuration changed, **Refresh review**. Correct errors, then **Import N
   recordings** to commit.

Combined recordings group by date and crossing. Other populated recording
fields must agree after conversion. Fix source conflicts or revise mapping/
grouping; the importer will not guess. Genotyping cannot combine crossings.
Keep Excel identifiers as text to preserve zeros; lost source zeros cannot be
recovered.

At **Recording fields**, **Template** loads column associations for that type.
**Save as template** → name → **Save template** stores column associations, not
shared values, animal choices or approvals. **Manage templates** opens
**Settings → Import templates** for rename/delete. Review mappings for each file.

No animals/procedures/recordings are created before final Import. New records
and approved updates commit together; a failure rolls back that batch. Reopening
the same completed draft does not re-import it. A separate import does not
automatically detect duplicate existing recordings. Keep the original workbook;
it is not retained as a raw file attachment. **Start another import** starts fresh.

Sources: lab/templates/lab/import_recordings.html; lab/views/spreadsheet_import.py;
docs/spreadsheet-import.md; docs/animal-parentage.md.

## reports
### Animal reports, recording exports and Home Office returns

Animal summary → **Generate report** → **Report format** (**PDF** or **Excel
(.xlsx)**) → **Download report** exports that selection. Supported selection:
1–500 animals. **Back to animal summary** returns. Reports are snapshots;
share links open current records.

Experiment Recordings → optionally select rows → **Export recordings**.
**Recordings to export** offers **Entire experiment** or **Selected recordings
only**. Choose PDF/Excel → **Download report**. With no selection, initial scope
is Entire experiment, which is not restricted to the filtered page. Select rows
and use selected scope for a subset. Exports include dates, animals, configured
metadata, paths and notes. **Back to recordings** returns.

[Reports](/reports/) → **Home Office Return** → choose **Project licence**,
**Start date**, **End date**, **Output mode** (Table/Text) → **Generate report**.
The form accepts day/month/year and ISO dates; the range must be in order.
Animal selection uses **protocol start date**, not birth date or simply the
dates of individual procedures. Only protocols permitting regulated procedures
are included. Read the generated warning and review source records before
using the result for a submission.

The home page **Needs attention** card counts animals with lab book problems
(it turns red while there are any) and opens [Needs attention](/needs-attention/),
which is also in the top navigation.
That page lists each check with its animals grouped by date of birth and
crossing. As in the recordings table, **Summary** opens the whole group's
summary, from which **Edit animals** fixes them, and the ▶ *N animals* toggle
expands the group to list each animal with a link to its own summary. A group
of one animal shows just that animal's ID as a link.
The **People** column shows everyone linked to the animals, as initials tags
(hover for the full name): who added them, who performed their procedures
(cancelled procedures excluded) and who owns recordings that include them.
Expanded rows show each animal's own people. Everyone sees every problem. Archived animals are not checked. The checks:
**Temporary ID after P21** (Alive, ID status Temporary, older than 21 days;
animals with an Unknown ID status predate ID statuses and are not listed); **Not culled after 180 days** (Alive, older than 180 days
from birth, on a protocol that allows regulated procedures, whether or not the
animal had one); **Deceased without a cull date**; **Procedures without a
severity** (alive or deceased animals with at least one procedure, cancelled
procedures excluded, but no severity experienced set).

**Tasks** sit at the top of Needs attention, above the problems. Problems
themselves are not assigned to anyone: their **People** column only shows who
is linked to the animals. People with the **Assign tasks** permission (lab
managers and above always have it) turn work into tasks for one or more
Researchers or above, in two ways: **Assign** in a problem group's **Task**
column creates a task with that check and its animals filled in, and **New
task** creates a free-text task (a title and an optional note, no animals), for
example "Check the cage cards in room 3". The **Task** column shows who already
has an open task for a group's animals.

A task made from a problem shows how many of its animals still break the rule
and links to their summary. It closes by itself once none of them does (renamed
animals stay in the task; archived animals count as done). A free-text task
stays open until someone with the permission clicks **Dismiss**; they can
dismiss any task, including problem tasks. The people a task is for cannot
close it themselves. People with the permission see every open task (yours
have a red mark on the left); everyone else sees the tasks assigned to them.
**Closed in the last 14 days** lists recently fixed and dismissed tasks.

The checklist icon next to your name in the top bar shows a red number: your
open tasks. Problems without a task do not count. It opens the Tasks list.
Nothing is sent by email.

Sources: lab/lab_checks.py; lab/tasks.py; lab/views/tasks.py; lab/templates/lab/lab_checks.html; lab/views/animal_reports.py; lab/views/recording_reports.py;
lab/templates/lab/animal_report.html; lab/templates/lab/recording_report.html;
lab/forms/reporting.py; lab/views/reports.py; lab/templates/lab/reports_page.html.

## sharing
### Share records and enter a code

Animal summary → **Share animal**/**Share animals**, or recording row →
**Share**, opens a dialog with a code/link. Use **Copy code** or **Copy link**.
Codes start `m-` for animal selections or `r-` for recordings, then two/three
words. Sign in and press **Enter code** beside the username to open one.
Enter the code and press **Open**; case, spaces and omitted hyphens are accepted.
Direct share links also require login and grant no extra permissions.

Codes open current records. Re-sharing the same recording reuses its code;
the same animal selection and summary tab does too. Renaming animals preserves
their share identities. Partially deleted selections open surviving animals
with a notice. Entirely deleted selections/recordings are unavailable. A new
animal reusing an old ID does not inherit its deleted predecessor's codes.

Sources: docs/sharing.md; lab/templates/lab/components/share_dialogs.html;
lab/templates/lab/open_share_code.html; lab/views/sharing.py.

## user_roles
### Workspace roles, memberships and additional capabilities

Every ordinary active account has one core role. Higher roles include the
scientific abilities of the roles below them:

- **Read-only** can view workspace records and existing attachments, open
  History, generate/download reports and exports, use existing share codes and
  create share links. It cannot create, edit, archive, restore, cancel, delete,
  import, run maintenance or change configuration. Membership or an additional
  capability never makes a Read-only account a Researcher.
- **Researcher** can also create and edit shared animals and procedures, create
  projects, and work in projects/experiments where membership permits. It can
  manage import templates and recording types. Animal and procedure records
  are shared workspace records rather than individually owned.
- **Lab Manager** includes Researcher access, can modify project and
  experiment records regardless of project membership, manages project/experiment membership and
  project owners, lines and crossings, genotype categories and family
  maintenance. It can also create and edit Researcher and Read-only accounts
  (see below).
- **Administrator** includes Lab Manager access and manages all user accounts,
  roles and additional capabilities, workspace visualisation and AI provider
  settings. This application role is distinct from Django's technical
  superuser/**Admin** access.

**Project licences** limit who can change animals. Everyone sees every
licence's animals, protocols and procedures, and can generate reports and
share codes for them. To add animals, add or change procedures, edit animal
details, move animals onto a protocol, archive or restore them, or add them to
a recording (including Services recordings and spreadsheet imports), a person
must be registered on the animal's licence or be its manager. Protocols for
**Any licence** are open to anyone registered on at least one current licence.
Animals already on a recording stay there when someone else edits it. An
inactive or expired licence is read-only except for its manager.
Administrators can work under every licence. Lab managers are not exempt: they
work under the licences they manage or are registered on. Your licences are
listed in **User settings**; if an action is missing, check that you are
registered on the animal's licence.

Each licence has one managing lab manager, set by an Administrator. A lab
manager can edit only the licences they manage and those licences' protocols,
and register people on them, either in **User access** or on the licence's
own page. A licence a lab manager creates is managed by them. Any lab manager
can create and edit **Any licence** protocols, which never allow regulated
procedures.

Project and experiment membership controls collaborative editing, not
visibility. Project membership is inherited by all its current and future
experiments. Experiment-specific membership grants editing only in that
experiment. Recording ownership is retained as creator attribution; any
effective experiment member can edit the recording. Each project's owner
manages its membership; see projects.

**AI Assistant user**, **Lines and Crossings Manager**, **Services** and
**Assign tasks** are additional permissions, not core roles, and appear under
**Permissions** when editing an account. Lab managers, administrators and
technical superusers always have all four, so for them the boxes are shown ticked and greyed out;
Researchers and Read-only users need them ticked on their account. **Services** is ticked by default for new accounts, and every
account that existed before it was introduced was given it. Without it, users
can still view Services records but cannot add or edit them, and service
**Add record** actions are hidden. AI access does not bypass scientific record
permissions. **Assign tasks** lets a Researcher create Needs attention tasks
(from a problem or as free text) and dismiss any task; no Researcher has it by
default.

Accounts are managed under **Settings → User access**, listed alphabetically by
name. The page and the Add user/Edit user form show a short summary of what
each role can do. **Add new user** creates an account; **Edit** changes name, email,
colour, role, capabilities, project licences, active state and optionally
resets the password. Under **Project licences**, a lab manager can tick or
untick only licences they manage; the others are shown greyed out and are kept
as they are when saving. The user list shows each person's licences.

- Administrators can manage every ordinary account and assign any role.
- Lab managers can create Researcher and Read-only accounts, and edit, reset
  the password of or deactivate those accounts. They cannot assign the Lab
  Manager or Administrator role, and other lab managers and administrators show
  **Administrators only** instead of **Edit**.
- Anyone editing their own account can change their details and password, but
  the **Role** and **Active** fields are locked.
- Technical superusers show **Protected** and are managed only through Django
  administration.

Sources: lab/access.py; lab/middleware.py; lab/forms/user_access.py;
lab/views/user_access.py; lab/templates/lab/users_page.html;
lab/templates/lab/edit_user_access.html; lab/migrations/0084_roles_and_membership.py;
lab/migrations/0098_register_researchers_on_licences.py.

## settings
### Workspace settings and role-based configuration

[Settings](/settings/) is available to Researchers and above. Its overview
and the sidebar on every Settings page list only the areas allowed by the
signed-in user's role, grouped as **Recording data**, **Animals & genetics**,
**Project licence**, **Workspace** and **People**; empty groups are hidden.
Personal User settings are not here: open them from your name tag in the
header. Help documentation does not grant permissions. See user_roles for the
full role and membership model.

- **Import templates** (Researcher or higher): find a template, **Rename** or **Delete**, then complete
  that form/confirmation. Create them in imports via **Save as template**.
  These store column associations, not upload-specific choices or approvals.
- **Maintenance** (Lab Manager or Administrator): **Find matching parents**
  scans without changes. Review, uncheck unwanted matches → **Link selected
  parents** to save links; see parentage for scope/expiry.
- **Genotype categories** (Lab Manager or Administrator): **Add genotype category** or **Edit**. Set
  Label, Code, Position, Active → **Save changes**. Existing codes are locked.
  Uncheck Active to retire a category while retaining historical results.
- **Recording types** (Researcher or higher): **Add recording type**, enter Name, Plural name,
  Description, Active → **Save changes**. Names must be unique. FLARE-ELN gives
  each type a fixed internal identifier (slug) based on its name when it is
  created; renaming the type later does not change it, so saved spreadsheet
  import mappings keep working. **Edit type and fields** opens
  an existing type. **Add recording field** configures Key, Label, Data type,
  Required, Choices, Units, Default value, Active, Display in table, Filterable
  and Order → **Save changes**. Choices use a JSON list such as `["Low", "High"]`.
  Integer, float, text, date, choice and Yes/No types render appropriate controls.
  **User or text** links a person when you type their login name, full name or
  initials (any case), or pick them from the list; anything else is kept as
  free text. Full names and initials only match active accounts. A line under
  the field says, as you type, whether the entry will be linked ("Linked to
  …"), kept as text, or matches several people; initials shared by two people
  must be resolved by picking one or typing their login name before saving. To
  keep initials as text when they match someone (an external "AL"), type them
  differently, for example "AL (external)"; the hints and error say so.
  A linked user appears as their coloured initials (or username when unnamed);
  other text uses a white tag and remains readable if an account is later
  removed. Spreadsheet imports follow the same rules.
  **User (full name) or text** works the same way but shows a linked user's
  full name instead of their initials.
  Required affects validation; Display in table affects visibility; Filterable
  affects available filters. Deactivating fields keeps historical values while
  removing them from new forms. Built-in **Hide recording paths column** and
  **Hide notes column** only hide table columns; values remain in add/edit forms.
- **Licences** (Lab Manager or Administrator, under Project licence): each
  project licence has a reference, optional title, manager, members, expiry
  date and an **Active** flag. Renaming a licence updates all its protocols. A
  licence that has protocols cannot be deleted; mark it inactive instead. Only
  Administrators can set the manager; a lab manager edits only the licences
  they manage (others show **Read-only**), and a licence they create is managed
  by them. **Members** are the people who can change the licence's animals.
- **Protocols**, **Species** and **Procedure types** (Lab Manager or
  Administrator, under Project licence): add, edit or delete entries. A lab
  manager edits protocols only on licences they manage, plus **Any licence**
  protocols. Each
  table shows how many records use an entry; an entry in use cannot be deleted,
  and **Allows regulated procedures** cannot be turned off while animals on the
  protocol have procedure records. A protocol that does not allow regulated
  procedures can choose **Any licence** instead of a licence: it then applies to every
  licence, is listed under each licence on the Procedures page and shows as
  "Any licence". Its protocol number must not be used by any licence's
  protocols. Animals can be moved from it to any protocol on any licence.
- **Visualisation** (Administrator): controls how animals are grouped in
  Procedure tables.
- **AI Assistant** (Administrator, when enabled): configures the provider
  connection. Who may use the assistant is set per account; see user_roles.
- **User access** (Administrator or Lab Manager): creates and edits accounts,
  roles and additional capabilities. Lab managers are limited to Researcher and
  Read-only accounts and their own details; see user_roles.

If an action is absent, consider role, additional capability,
project/experiment membership or type/protocol availability. Ask an
administrator or lab manager for access changes;
the current AI tools cannot alter permissions or create catalogue entries.

Sources: lab/views/settings.py; lab/forms/settings.py; lab/access.py;
lab/templates/lab/settings_form.html; lab/templates/lab/import_templates.html;
lab/templates/lab/maintenance.html; lab/templates/lab/recording_types.html.


## flare_ai_guide
### How FLARE-AI works
FLARE-AI is the AI-powered assistant, which uses local LLMs to inspect the data 
and find relevant recordings or animals. It can also provide help in using the website.
The AI is hosted in the lab's own computer GPUs. This setup processes AI requests on lab hardware 
instead of sending them to an external AI provider, although it can connect to internet-based
LLMs thorugh its settings by using the OpenAI API. 

The deployment must enable FLARE-AI. Lab managers, administrators and
technical superusers can always use it; Researchers and Read-only users need the
**AI Assistant user** capability on their account. AI access does not bypass
record permissions. Opening an empty chat or resetting it
warms the model with a hidden greeting, then displays starter questions. FLARE's
usage events record at most one metadata-only AI usage entry per user per day,
regardless of how many explicit prompts they send. They do not store prompt
text, responses, page context or conversation IDs, and the hidden greeting is
not counted.

The assistant can prepare a temporary, session-owned Add animals draft after it
has an unambiguous protocol, active crossing and Animal ID definition. It lists
missing required information separately from optional unknowns. The review link
expires after one hour and opens the existing Add animals form. No animal is
created until the user reviews the values and presses **Save**. Unsaved form
changes are not sent back to the assistant.

The assistant only proposes protocols on project licences the user works
under. Users often do not know licence references, so when a protocol number
or name exists on several licences it picks the one the user works under; if
several remain, it describes each by protocol number, name and licence
manager. If the protocol is on a licence the user is not registered on, it
says which licence and manager to contact.

### Ask who changed records

FLARE-AI can search each animal's **History**, as shown on the animal summary's
**History** tab: changes to the animal itself, its procedures, and recordings
that include it. Ask, for example, "Which P2y1 animals did Federico modify?",
"Which animals had their genotype changed last week?" or "Who cancelled
procedures on GC6-0431?". This is different from **Added by**, which only says
who created the animal.

- People can be named by login name, first name, last name, full name or the
  initials shown in name tags. Accounts without a first and last name can only
  be found by their login name.
- If a name matches more than one person, FLARE-AI lists them and asks which one
  you mean.
- You can narrow the search by date, by the kind of change (created, updated,
  cancelled, archived, restored, deleted), by what was changed (the animal,
  its procedures or recordings) and by field, such as genotype, status or
  notes.
- For each animal it shows its most recent matching changes: when, what changed
  from what to what, and by whom. Open the animal's **History** tab for the
  complete list.
- Changes with no recorded person (shown as **Unknown** in History) cannot be
  found by person. Project, experiment and user-access changes are never
  searched.

### Attach a file to a question
Next to the message box there is an **Attach** button. Use it to add one file to
your question. FLARE-AI accepts CSV, XLSX, TXT and Markdown files, and images
(PNG, JPG, WEBP) and PDFs of up to 15 pages, each up to 10 MB. After you choose a file, a chip shows its name and size, and a **Remove**
button clears it.

The file lives only in your open browser tab. It is sent together with the next
question you send, and it is automatically resent with follow-up questions while
the drawer stays open, so you do not need to attach it again. Closing the
drawer, choosing **Remove**, navigating to another page, or reloading the page
discards the file; reopening the drawer requires you to select it again.

FLARE-AI does not retain the file after the request or create a database record
for it. While the request is being handled, Django may hold the upload in memory
or in a temporary server file; that temporary data is released when the request
ends. The assistant can read the rows of CSV and XLSX files (choosing a sheet
in workbooks), and it sees images and PDF pages as pictures, for example to
transcribe handwritten notes. Reading pictures needs a vision-capable model in
**Settings → AI Assistant**. Always check transcribed values before saving
anything.
