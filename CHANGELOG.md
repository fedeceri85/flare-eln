04/12/2026
- Services access is now a per-account **Services** permission, alongside AI Assistant and Lines & Crossings, instead of member management on the Services page. The "Manage members" button has been removed. Lab managers and administrators always have it, it is ticked by default for new accounts, and every existing account has been granted it. Everyone, including Read-only users, can still view Services; without the permission, service records cannot be added or edited. The capabilities section of the user form is now called **Permissions**; for lab managers and administrators its boxes are shown ticked and greyed out, since their role always includes them.
- Recording history now appears in a History section at the bottom of the Edit recording page. The History button has been removed from the Actions column of the recordings tables, and the separate recording history page is gone.
- Projects now have a transferable owner, separate from the permanent creator. The owner manages the project's members and its experiments' members, and can hand ownership to another member but cannot leave without doing so. Lab managers and administrators can set, change or clear the owner. Older projects without an owner can be claimed by the first researcher who saves them with members, which fixes researchers locking themselves out of legacy projects.
- Lab managers can now open User access to create Researcher and Read-only accounts and to edit, reset the password of or deactivate them. They cannot assign higher roles or edit other lab managers, administrators or superusers. Nobody can change their own role or deactivate their own account, and the user list is sorted alphabetically by name.
- Lab managers, administrators and superusers now always have the AI assistant and Lines & Crossings management; other users still need the capability ticked on their account. AI provider settings remain administrator-only.
- Member and Owner fields are now searchable dropdowns: start typing a name or login to filter, and chosen people appear as coloured tags that can be removed with ×.
- Added a "Regenerate temporary ID" button to the Animal IDs tab, for one animal or a selection. It rebuilds the ID from date of birth, crossing, breeding pair and local identifier, and linked records and history follow the renamed animal.
- The header now shows your coloured name tag, which opens User settings. Settings is hidden from Read-only users. In the Procedures table, "Added by" shows initials in a narrow column and dates no longer wrap.
- Protocols, Species and Procedure types are now managed from Settings by lab managers and above, instead of Django admin. Each table shows how many records use an entry, and entries in use cannot be deleted.
- Settings pages now have a grouped sidebar (Recording data, Animals & genetics, Project licence, Workspace, People), with the current page highlighted.
- The AI assistant's default name is now FLARE-AI. A name set in Settings → AI Assistant still takes precedence.
- Expanded the README with features, setup, configuration and screenshots, and updated the in-app user guide that the AI assistant uses to answer how-to questions.
- Added personal User settings for every account. Users can choose their own attribution-tag colour and change their password there; it opens from the coloured name tag in the header, which replaces the old password shortcut.
- Researchers, lab managers and administrators now have write access to every Services experiment by default; Read-only users remain unable to change service records.
- The Lines & Crossings Home card is now visible to every signed-in user. Users without catalogue-management permission get the same searchable tables in read-only mode; authorised users retain the editing controls.
- Existing projects are no longer assigned to every researcher when workspace roles are introduced. Legacy projects start without explicit members and can be assigned deliberately.
- New and renamed animal IDs must contain at least three characters; existing shorter legacy IDs remain accessible until renamed.
- Recording tables now always show both image and PDF attachment controls; controls without an attached file are semi-transparent while remaining available for uploads.
- Added a “User or text” recording-field type. Exact user selections display as coloured initials (or username), while manual, imported-unmatched, and deleted-user fallback values remain readable in white tags.
- Experiment tables now show effective members, and recording tables and exports show who added each recording.
- User names now display as first and last name with the login name as fallback. Users receive an administrator-editable colour, selected with a colour picker, and attribution/member columns use consistent coloured name tags with automatic text contrast. Procedure attribution uses initials, or the username when no name is set; legacy free-text attribution uses a white neutral tag.
- Added administrator, lab manager, researcher, and read-only workspace roles, with separate AI and Lines & Crossings specialist capabilities.
- Added collaborative project and experiment memberships. Effective members can modify all recordings in an experiment, while immutable creator/owner fields remain attribution rather than edit boundaries.
- Added administrator user-access management for accounts, roles, capabilities, activation, and password resets, with audit events for access changes.
- Lines and crossings are now visible to every authenticated user and editable only by lab managers, administrators, and researchers granted the catalogue capability.
- Replaced procedure performer free text in normal workflows with authenticated-user attribution while retaining legacy values for old records.
- Added an append-only audit ledger for scientifically relevant records, retaining who made each change, when it occurred, its source, and the previous and new values.
- Added visible animal history, with one clear table per animal covering animal changes, procedure creation and cancellation, and linked recording activity.
- Added recording history for web and spreadsheet-import creation, edits, linked-animal changes, attachment additions/removals, and deletion. Attachment history stores metadata without duplicating files.
- Animal deletion is now reversible archival: deleted animals leave normal workflows and Home Office returns while their IDs, procedures, recordings, family relationships, and history remain intact. Archived animals can be viewed and restored.
- Project and experiment creation, changes, archival/restoration, and activation changes are retained in the backend audit ledger without adding history controls to their normal interface.

28/11/2026
- The animal report export now has an optional "Custom line" field: when filled in, it prints as a single line just below the strain/share code and above the data table (left-aligned in the PDF, centered and sized like the strain cell in Excel); leaving it blank omits the line entirely.
- Added a "Visualisation" settings category with a "Visually separated animals in Procedure tables" toggle (default off, staff-only). When enabled, the Procedures table tints each row by the animal's date of birth while sorted by Date added or DOB, so animals born on the same day share a colour.
- Added an “Add crossing” shortcut next to the crossing selector in the animal genetics editors (add animal, edit selected animals, and the import genetics step) that opens the Lines & Crossings “Create crossing” form in a new tab; shown to staff only.
- Table column titles now stay visible while scrolling long pages: on the Procedures page, the Recordings page, and the animal Genotype details tab (view and edit), the header row docks just below the page toolbar instead of scrolling away, and it stays column-aligned with the table while scrolling horizontally.
- Added "Notes" to the bulk editing Procedures function.
- Changed "Culled" to "Deceased"

26/11/2026
- Added PDF upload support.

24/11/2026
- Display genotyping and crossing in all experiments, not just the genotyping ones.

22/11/2026
- AI assistant now sees the lab's active crossings in its vocabulary up front (e.g. TMC1), so short animal codes are recognised without an extra tool call; inactive crossings are excluded and the list is capped with a pointer to list_crossings.
- AI assistant now recognises short animal codes such as gene symbols (e.g. TMC1) as crossings or constituent lines and routes them to the crossing search before giving up.
- Hardened the AI assistant settings: the assistant name is now validated as a short single-line label and is presented to the model as an explicitly untrusted display name, so it can no longer be used to inject instructions into the system prompt.
- AI chat now shows which tools the assistant used for each answer as a small collapsed line that expands to the raw tool names with repeat counts.

21/11/2026
- Added vision attachment support: upload images (PNG, JPG, WEBP) and PDFs (up to 15 pages) for AI transcription of handwritten lab notes.
- Added search_procedures and search_projects tools to the AI assistant.
- Added list_crossings tool so the assistant can reference the genetic crossing catalogue when disambiguating transcriptions.
- Added read_attachment tool for reading CSV and XLSX files in chat; presents structured data with sheet selection support.


19/11/2026
- Improvements to "Add recording" interface
- General bug fixes
- Added ages to experiments (age of animal at the time of experiment.)

18/11/2026
- Added file attachment to AI assistant.
- Added "add animals" functionality to AI assistant.

16/11/2026
- First version of FLARE-AI assistant. 
- Added a conversational, review-only Add animals form draft; the existing Save action remains the only record-creation path.
- Four tools are available: search animals, search recordings, the app guide and preparation of animal form drafts.

29/10/2026
- Added shareable link creation, allowing sharing group of animals or individual recordings. 
- Shortened automatic animal ids. 
- Added reports.

27/10/2026
- Added optional external and linked mother/father IDs, family summaries, grouped offspring, and explicit matching of external parent IDs.
- Added parent matching and approvals to spreadsheet imports within the existing workflow.

25/10/2026
- Added page for simultaneous view of multiple animals
- Added the possibility to add an experiment from edit animal view.
- Added Media support.

24/10/2026
- Import experiments from spreadsheet - first version. 
- Added aliases to animal lines, to favour matching in spreadsheet imports


23/10/2026
- Improved lines and crossings page
- Visual enhancements to the procedure tables.
- Changed all references to "mice" in the interface to "animals". 

22/10/2026
- Upgraded Django from unsupported 4.2.30 to 5.2.18 LTS and updated deprecated HTML helpers.
- Visual overhaul and code cleanup.
- Unification of the add one mouse/litter and edit interfaces.

21/10/2026
- Refreshed the lab interface and login with consistent navigation, breadcrumbs, and a light theme.
- Added persistent Save and Cancel actions on long forms, clearer validation, and responsive tables.
- Preserved list filters and workflow context when opening and returning from records.
- User-determined zygozity choices through admin panel. Added "Uncertain" label to genotype result to mark not clear-cut results.
- NEW add litter form, which supports mixtures of ranges and individual ids. 
- Change the rule to check for existing animals with auto-generated IDs. 

21/10/2026
NEW: switch to Docker images.
- Feature: allow easy import of mulitple paths at once.
Solved bugs
- home office return crashes with "non recovery" status.
- date erased when procedure updated
- add positional argument to gene lists, so that they are displayed in the correct order.
- allow bulk changes in the notes.
- preserve entered information in forms if switching forms in between. 


25/08/2026
- Added entry log to the admin website.


24/08/2026
- Enforced uniqueness of DOB-BreedingPair-crossing-tattoo
- Warning if trying to add a mouse where a similar mouse with the same dob,breeding pair and crossing already exists.
- Cleaned admin page.
- Improved visualisation on procedure page by only showing procedures that are actually present in the filtered mice.

