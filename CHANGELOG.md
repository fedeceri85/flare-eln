# Changelog

Changes by release, newest first. Entries under **Unreleased** are on `dev_branch` but not yet in a release.

## Unreleased

## 0.13.3 (2026-12-17)

- Fixed: changing an animal's birth date could be refused with "This local identifier is already used by another animal with the same birth date, breeding pair, crossing and Local ID type", even though the two were different animals with different IDs. The check is now limited to animals with a temporary ID and a breeding pair, which is when those details really identify one litter. It no longer applies to animals whose ID status is Unknown (added before FLARE recorded it) or that have no breeding pair. This release includes a database migration that relaxes the matching rule.
- Fixed: in an animal's edit form, **Add record** on the Services tab failed with "The requested recording page is unavailable" when many animals were selected (from about 14 with temporary IDs). The same limit could also send you back to the wrong page after saving. It now works for about 60 animals with long temporary IDs, or about 110 with short IDs. For larger selections, FLARE says so before saving anything and suggests selecting fewer animals or using **Add one recording** on the experiment page.
- Fixed: saving **Add animals** from its popup left a blank page instead of returning to the table with the new animals' summary, and reloading that page tried to add the same animals again (they had already been saved).

## 0.13.2 (2026-12-14)

- Security: Django is updated from 5.2.18 to 5.2.20, which fixes 9 known vulnerabilities.

## 0.13.1 (2026-12-14)

- **Needs attention** has a new check, **Alive with a cull date**: animals that have a cull date but are still marked Alive.
- Fixed: importing recordings from a spreadsheet saved a matched person in a user field as raw text such as `{'user_id': 3, ...}` instead of linking the person. Recordings imported before this fix keep the raw text until they are edited.
- Fixed: in Add animals, the **Crossing** field lost focus after a few letters, so you had to click it again to keep typing.
- The **Name** column of the Experiments table is wider, so long experiment names wrap less.
- The animal's **Max severity** is now labelled **Max severity experienced** (animal forms, Add animals, bulk edit, animal summary and history), so it is not confused with the protocol's maximum severity, which keeps its name.

## 0.13.0 (2026-12-11)

- Projects and Experiments tables now show where each row leads. A new **Experiments** column on Projects ("12 experiments ›") and **Recordings** column on Experiments ("48 recordings ›") give the count in the next level's colour and open that list; empty ones read **No experiments yet** / **No recordings yet**. A project whose experiments are all archived shows, for example, **2 archived experiments ›** and opens the Archived tab. Project and experiment names now end in a › arrow, with a tooltip saying what they open, instead of looking like animal links.
- New **demo mode** for running a public demo with fictional data (`FLARE_DEMO_MODE=1`). The login page offers a **Try the demo** button that signs visitors in as a Read-only account, every page shows a demo banner, and all changes, Django admin and the AI assistant are switched off. Never switch it on for an installation with real data. See `docs/demo.md` for running a demo on the NAS (internal only) or on free hosting.
- Backups: new scripts back up the database, uploaded media and configuration together into one dated folder with checksums, check every night that the backup restores, keep 7 daily, 4 weekly and 12 monthly backups, and restore everything with one command (keeping the previous database). They work on any Docker host. Backups are not encrypted; keep the backup folder private and encrypt any off-site copy. See `docs/backup-and-recovery.md`, which also covers rebuilding on a new server and rolling back a failed upgrade with `rollback_upgrade.sh`.
- Backups, restores and rollbacks no longer collide with automatic updates: they wait while an update is running (up to 60 minutes, `UPDATE_WAIT_MINUTES`), and the updater skips its hourly run while one of them is running. Copy the new backup scripts and `auto_update_synology_release.sh` to the NAS `automation/` folder together.
- Automatic updates now remove old FLARE images after a successful update, keeping the running image and the one before it (for rollback). Copy the new `auto_update_synology_release.sh` to the NAS `automation/` folder to get this.
- The old database-only scripts `backup_synology_db.sh`, `restore_synology_db.sh`, `backup_local_stack_db.sh` and `restore_local_stack_db.sh` are removed; `backup_flare.sh`, `verify_flare_backup.sh` and `restore_flare.sh` replace them (see `docs/backup-and-recovery.md`). A NAS task that still runs `backup_synology_db.sh` keeps working from its own copy, but should be switched to `scheduled_backup.sh`.
- Fixed: people who cannot add animals had no way to open a summary of ticked rows. On Procedures (Read-only users, or researchers not registered on that licence) there was no button at all, and on Animals Read-only users got **Add animals** and **Edit selected**, which only led to a "not allowed" page. They now get a **View selected** button that appears when rows are ticked and opens the summary.
- Fixed: in an animal summary for animals on a licence you are not registered on, the long "You can only edit animals..." message squeezed the tabs. It now appears on its own line under the selected animals.

## 0.12.0 (2026-12-10)

- Fixed: after editing animals from a popup and coming back to a table (recordings, animals, procedures and others), changing the number of rows, sorting, changing page or saving another change could open the same popup again unexpectedly. The popup now reopens only once, right after the edit.
- **Needs attention** has a new check, **Procedures without a severity**: animals (alive or deceased) that have at least one procedure (cancelled ones excluded) but no severity experienced set.
- Security: the image library Pillow is updated to 13.0, which fixes 42 known vulnerabilities in reading and saving images.
- Import from spreadsheet now uses the same text size as the rest of the site; its text, buttons and tables were one size smaller.
- Fixed: pages in popups (animal summaries and edit forms) showed smaller text than the rest of the site. They now use the same size. In Safari the popup content also stopped short of the right and bottom edges, leaving the top buttons misaligned and the History tab hidden under the action buttons; it now fills the popup.
- **Add animals** (on Animals and Procedures) now opens in a popup over the table, like the Edit project, experiment and recording forms. **Open full page** shows it as a normal page, and Ctrl/Cmd-click opens it in a new tab. Cancel, Close or Esc close it, asking first if you have unsaved changes. After saving, the table refreshes and the popup shows the new animals' summary. Adding animals from a recording's animal selector still uses full pages.
- Lines & Crossings has a new layout. The bar that stays in view as you scroll holds the **Lines** and **Crossings** tabs (now underlined, with the same style and font size as the protocol tabs on Procedures) and the **Species** and **Name** filters. The letter index sits directly above the table, and **Add lines** and **Create crossing** are at the top right of the page.
- Lines & Crossings: **Add lines**, **Create crossing**, **Edit** and **Edit order** open in a popup over the table instead of a panel below it. Saving refreshes the table on the same tab, filters and page; errors stay in the popup. The **Add crossing** link in the animal forms opens the Create crossing page in a new tab.
- Recording **User or text** fields now link a person when you type their full name or initials, not only their login name, so typing "FC" no longer saves plain text by mistake. A line under the field says, as you type, whether the entry will be linked to someone, kept as text, or matches several people; initials shared by two people must be resolved before saving. To keep initials as text when they match someone (an external collaborator, say), type them differently, for example "AL (external)"; the hint and the error say so. Spreadsheet imports follow the same rules. Existing recordings are unchanged.

## 0.11.1 (2026-12-09)

- Procedures table: an empty procedure cell now shows **+ Add** when you hover over it or move to it with the keyboard. Clicking it opens that animal's editor on the Procedures tab with the procedure type already chosen; Save changes or Cancel brings you back to the table. It only appears on protocols where you can add and edit animals.
- New **Needs attention** card on the home page. It counts animals with lab book problems and turns red while there are any. Its page lists each problem with the animals grouped by date of birth and crossing, as in the recordings table: **Summary** opens the whole group's summary so you can edit them, and the ▶ *N animals* toggle expands the group to list each animal with a link to its own summary. A **People** column shows, as initials tags, everyone linked to the animals: who added them, who performed their procedures (cancelled ones excluded) and who owns recordings that include them, so you know whom to ask. The checks so far: alive animals older than P21 whose ID is still temporary; alive animals older than 180 days on a protocol that allows regulated procedures; and deceased animals with no cull date. Archived animals are not checked.
- **Needs attention** is also in the top navigation, between Reports and Lines & Crossings.

## 0.11.0 (2026-12-07)

- Fixed: an animal's summary showed a server error (500) when one of its recordings had images or PDF documents added or removed. Opening the animal from the popup, a new tab or the full page all failed.
- Server errors are now written to the server log with their full traceback, so `docker-compose logs web` shows what went wrong. Set `DJANGO_LOG_LEVEL=WARNING` to also log refused and missing pages.
- Fixed: the "Added by" header in recordings tables no longer breaks mid-word ("Adde d by").
- Procedures: the licence and protocol tabs have been redesigned. Licences are a labelled switch; a green dot marks the licences where you can add and edit animals, and inactive or expired licences are greyed out with a tag. Protocols are underlined tabs separated by thin vertical lines. When there are many protocols the row scrolls sideways instead of wrapping onto several lines.
- Projects: the Member filter now finds people by first name, surname or full name as well as login name. A new **Show only my projects** box (unticked by default) lists only projects you own or are a member of. The filters now sit behind **Show filters**/**Hide filters**, as on other pages.
- Experiments: new filters for Member (by name or login name), Type, Description and start date (**Started from**/**Started until**), and a **Show only my experiments** box.
- Projects, Experiments and Recordings pages are now easier to tell apart. Each level has its own colour and icon (Projects violet with a folder, Experiments teal with a flask, Recordings amber with a trace), shown on the page heading, the action bar and the table. An experiment list is now headed by its project's name, and a recording list by its experiment's name, with a small label above ("Project", or "Experiment · in <project>") saying where you are. Browser tabs show the same names.
- The same colours and icons are used on the add, edit and delete pages for projects, experiments and recordings (including importing recordings, selecting animals and recording attachments), and in the breadcrumb trail next to the Projects, project and experiment links.
- The home page cards now have icons; the Projects card uses the Projects violet.
- Procedures and the animal pages (Animals, Archived animals, adding, editing, deleting and restoring animals, animal summaries and animal reports) keep the default blue and get a mouse icon. With a protocol selected, the Procedures page is headed by the protocol's name, with "Procedures · Licence <reference>" above it and in the browser tab.
- Settings → Recording types: you no longer enter a slug. Each new recording type gets one automatically from its name, and it stays fixed when the type is renamed, so saved spreadsheet import mappings keep working. Two recording types cannot share a name. The Slug column and the slug hints in the experiment forms are gone.
- The Edit recording type page is now as narrow as the other Settings pages.
- Settings → User access and the Add user/Edit user pages now explain briefly what each role (Read-only, Researcher, Lab Manager, Administrator) can do.
- FLARE-AI can now find animals by who changed them and when, using each animal's History (changes to the animal, its procedures and recordings that include it). Ask, for example, "Which P2y1 animals did Federico modify?" or "Which animals had their genotype changed last week?". People can be named by login name, first, last or full name, or initials; if a name matches several people, FLARE-AI asks which one you mean. Each matching animal shows its most recent matching changes.

## 0.10.3 (2026-12-06)

- Procedures table: the Status and Severity columns are wider, so values such as "Moderate" and "Deceased" no longer break mid-word.
- The FLARE-AI button no longer covers the First/Previous/Next/Last buttons at the bottom of tables: every page now leaves room for it at the end, so you can always scroll the last controls clear of it.
- The header now shows your role (Read-only, Researcher, Lab Manager or Administrator) below your name inside the name tag at the top right.
- Procedures table: procedure cells no longer show a checkmark. Each shows who performed the latest procedure ("Done" if nobody was recorded) and "N procedures" when there are several. Clicking a cell opens the animal's Procedures tab.
- An animal whose severity experienced exceeds its protocol's maximum is now flagged once, in the Severity column ("Exceeds protocol max (…)"), instead of turning every procedure checkmark red.
- Table cells are now vertically centred, so content in tall rows (for example with long notes) lines up across columns.
- Animal summaries now open in a popup over the page you are on instead of a separate page: click an Animal ID, tick animals and press **View selected**, or press **Summary**/**View all** in a recording's Animals column. Close it with **Close**, Esc or by clicking outside it, or press **Open full page** for the standalone summary. Ctrl/Cmd-click still opens the summary in a new tab. Editing from the popup opens the full editor, and saving or cancelling returns you to the page you were on with the summary reopened.
- The **Edit** links in the Projects, Experiments and Recordings tables also open their forms in a popup. **Save changes** closes it and refreshes the table; validation errors stay in the popup. **Cancel**, **Close** or Esc close it, asking first if you have unsaved changes; clicking outside does not close an edit. **Add animals** continues on full pages and brings you back to the full Edit recording page.

## 0.10.2 (2026-12-05)

- Protocols that do not allow regulated procedures can leave the licence reference blank. They then apply to every project licence: they appear under each licence on the Procedures page, show as "Any licence", and their animals can be moved to any protocol on any licence. Their protocol number must not be used by any licence's protocols.
- Project licences are now records of their own, managed in Settings → Project licence → **Licences** (reference, title, manager, expiry date, active). Existing licence references were converted automatically. Renaming a licence updates all its protocols at once, a licence in use cannot be deleted (mark it inactive instead), and protocols pick their licence from a list, or **Any licence** for protocols without regulated procedures. Only administrators can set a licence's manager.
- People are now registered on project licences. Everyone can still view every licence's animals and protocols and generate reports and share codes, but adding animals, adding or changing procedures, editing, moving, archiving or restoring animals, and adding them to recordings (including Services and spreadsheet imports) is limited to the animal's licence members and its manager. Administrators can work under every licence; lab managers work under the licences they manage or are registered on.
- Each licence has a managing lab manager. Lab managers edit only their own licences and their protocols, register people on them (in User access or on the licence page), and manage the licences they create. Any lab manager can create **Any licence** protocols, which never allow regulated procedures.
- Inactive or expired licences are read-only except for their manager.
- Every existing researcher, lab manager and administrator has been registered on every existing licence, so nothing changes on deploy. **After deploying, an administrator should set each licence's manager**, and managers should remove people from licences they do not work under.
- User settings lists your project licences; the User access list shows each person's licences.
- The AI assistant only proposes protocols on licences you work under. If a protocol number or name exists on several licences and you work under one of them, it picks that one; otherwise it lists the choices with their licence and licence manager, or tells you which licence and manager to contact.
- Spreadsheet imports only offer protocols you can use for new or updated animals.
- Licence settings show people by name; the login name appears only when no name is set.

## 0.10.1 (2026-12-05)

- Every "Added by" column now shows the user's initials: Animals, Recordings tables in experiments, the animal summary and recording exports (Procedures already did).
- Added a "User (full name) or text" recording field type. It works like "User or text" but shows a linked user's full name instead of initials.
- Fixed: editing a recording or project no longer erases saved dates.

## 0.10.0 (2026-12-04)

- Added workspace roles: Administrator, Lab manager, Researcher and Read-only.
- Added per-account **Permissions** for AI Assistant, Lines & Crossings and Services. Lab managers and administrators always have all three (shown ticked and greyed out). Services is ticked by default and has been granted to every existing account. AI provider settings remain administrator-only.
- Services can be viewed by everyone; adding or editing service records needs the Services permission. The "Manage members" button has been removed.
- Lines & Crossings can be viewed by everyone; editing needs the Lines & Crossings permission.
- Projects and experiments now have members, and members can edit every recording in an experiment. The creator is kept for attribution only. Legacy projects start with no members.
- Projects have a transferable owner who manages project and experiment members and must hand over ownership before leaving. Lab managers and administrators can set or clear the owner. An ownerless legacy project can be claimed by the first researcher who saves it with members.
- User access: administrators manage accounts, roles, permissions, activation and passwords, and these changes are audited. Lab managers can manage Researcher and Read-only accounts. Nobody can change their own role or deactivate themselves. The user list is sorted by name.
- Member and Owner fields are searchable dropdowns that show selected people as removable coloured tags.
- Users are shown by first and last name (login as fallback) in coloured name tags. Procedure attribution uses initials, and the performer is now picked from user accounts (old free-text values are kept).
- Added User settings for every account, opened from your name tag in the header, to choose your tag colour and change your password. Settings is hidden from Read-only users.
- Added an append-only audit history: who changed what, when, from where, and the old and new values.
- Animal summaries have a History tab covering animal, procedure and linked recording changes. Recording history appears at the bottom of the Edit recording page. Project and experiment changes are recorded but not yet shown.
- Deleting an animal now archives it. Archived animals keep their IDs, procedures, recordings, family links and history, and can be restored.
- Added a "Regenerate temporary ID" button to the Animal IDs tab. Linked records and history follow the renamed animal.
- New and renamed animal IDs must be at least three characters long.
- Added a "User or text" recording field type.
- Experiment tables show members. Recording tables and exports show who added each recording.
- Recording tables always show image and PDF attachment controls, faded when nothing is attached.
- In the Procedures table, "Added by" uses a narrow initials column and dates no longer wrap.
- Removed the "Select all" / "Clear selection" button above selectable tables; use the header checkbox instead.
- Protocols, Species and Procedure types are now managed in Settings (lab managers and above). Entries in use cannot be deleted.
- Settings pages have a grouped sidebar.
- The AI assistant's default name is now FLARE-AI.
- Expanded the README and refreshed the in-app user guide.

## 0.9.3 (2026-11-28)

- The animal report export now has an optional "Custom line" field: when filled in, it prints as a single line just below the strain/share code and above the data table (left-aligned in the PDF, centered and sized like the strain cell in Excel); leaving it blank omits the line entirely.
- Added a "Visualisation" settings category with a "Visually separated animals in Procedure tables" toggle (default off, staff-only). When enabled, the Procedures table tints each row by the animal's date of birth while sorted by Date added or DOB, so animals born on the same day share a colour.
- Added an “Add crossing” shortcut next to the crossing selector in the animal genetics editors (add animal, edit selected animals, and the import genetics step) that opens the Lines & Crossings “Create crossing” form in a new tab; shown to staff only.
- Table column titles now stay visible while scrolling long pages: on the Procedures page, the Recordings page, and the animal Genotype details tab (view and edit), the header row docks just below the page toolbar instead of scrolling away, and it stays column-aligned with the table while scrolling horizontally.
- Added "Notes" to the bulk editing Procedures function.
- Changed "Culled" to "Deceased"

## 0.9.2 (2026-11-27)

- Added PDF upload support.
- Display genotyping and crossing in all experiments, not just the genotyping ones.

## 0.9.1 (2026-11-23)

- AI assistant now sees the lab's active crossings in its vocabulary up front (e.g. TMC1), so short animal codes are recognised without an extra tool call; inactive crossings are excluded and the list is capped with a pointer to list_crossings.
- AI assistant now recognises short animal codes such as gene symbols (e.g. TMC1) as crossings or constituent lines and routes them to the crossing search before giving up.
- Hardened the AI assistant settings: the assistant name is now validated as a short single-line label and is presented to the model as an explicitly untrusted display name, so it can no longer be used to inject instructions into the system prompt.
- AI chat now shows which tools the assistant used for each answer as a small collapsed line that expands to the raw tool names with repeat counts.

## 0.9.0 (2026-11-21)

- Added vision attachment support: upload images (PNG, JPG, WEBP) and PDFs (up to 15 pages) for AI transcription of handwritten lab notes.
- Added search_procedures and search_projects tools to the AI assistant.
- Added list_crossings tool so the assistant can reference the genetic crossing catalogue when disambiguating transcriptions.
- Added read_attachment tool for reading CSV and XLSX files in chat; presents structured data with sheet selection support.

## 0.8.3 (2026-11-19)

- Improvements to "Add recording" interface
- General bug fixes
- Added ages to experiments (age of animal at the time of experiment.)

## 0.8.2 (2026-11-19)

- Added file attachment to AI assistant.
- Added "add animals" functionality to AI assistant.

## 0.8.1 (2026-11-18)

- First version of FLARE-AI assistant.
- Added a conversational, review-only Add animals form draft; the existing Save action remains the only record-creation path.
- Four tools are available: search animals, search recordings, the app guide and preparation of animal form drafts.

## 0.7.1 (2026-10-29)

- Added reports.

## 0.7.0 (2026-10-29)

- Added shareable link creation, allowing sharing group of animals or individual recordings.
- Shortened automatic animal ids.

## 0.6.2 (2026-10-28)

- Added optional external and linked mother/father IDs, family summaries, grouped offspring, and explicit matching of external parent IDs.
- Added parent matching and approvals to spreadsheet imports within the existing workflow.

## 0.6.0 (2026-10-25)

- Added Media support.

## 0.5.3 (2026-10-25)

- Added the possibility to add an experiment from edit animal view.

## 0.5.2 (2026-10-25)

- Added page for simultaneous view of multiple animals

## 0.5.0 (2026-10-24)

- Import experiments from spreadsheet - first version.
- Added aliases to animal lines, to favour matching in spreadsheet imports

## 0.4.2 (2026-10-23)

- Improved lines and crossings page
- Visual enhancements to the procedure tables.
- Changed all references to "mice" in the interface to "animals".

## 0.4.1 (2026-10-22)

- Upgraded Django from unsupported 4.2.30 to 5.2.18 LTS and updated deprecated HTML helpers.

## 0.4.0 (2026-10-21)

- Visual overhaul and code cleanup.
- Unification of the add one mouse/litter and edit interfaces.

## 0.3.0 (2026-10-21)

- NEW add litter form, which supports mixtures of ranges and individual ids.
- Change the rule to check for existing animals with auto-generated IDs.

## 0.2.1 (2026-10-21)

- User-determined zygozity choices through admin panel. Added "Uncertain" label to genotype result to mark not clear-cut results.

## 0.2.0 (2026-10-21)

- Refreshed the lab interface and login with consistent navigation, breadcrumbs, and a light theme.
- Added persistent Save and Cancel actions on long forms, clearer validation, and responsive tables.
- Preserved list filters and workflow context when opening and returning from records.

## 0.1.2 (2026-10-21)

- NEW: switch to Docker images.
- Feature: allow easy import of mulitple paths at once.
- Fixed: home office return crashes with "non recovery" status.
- Fixed: date erased when procedure updated
- Fixed: add positional argument to gene lists, so that they are displayed in the correct order.
- Fixed: allow bulk changes in the notes.
- Fixed: preserve entered information in forms if switching forms in between.
- Added entry log to the admin website.

## 0.1.1 (2026-08-24)

- Enforced uniqueness of DOB-BreedingPair-crossing-tattoo
- Warning if trying to add a mouse where a similar mouse with the same dob,breeding pair and crossing already exists.
- Cleaned admin page.
- Improved visualisation on procedure page by only showing procedures that are actually present in the filtered mice.
