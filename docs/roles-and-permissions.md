# Roles and permissions

## Status and purpose

This document records the implemented access-control model for FLARE-ELN. FLARE-ELN is a collaborative laboratory ledger: records are visible across the workspace, while modification rights depend on a user's workspace role, project or experiment membership, and any additional capabilities they have been granted.

The design should remain understandable to a small research group. It should not introduce formal approval chains, record sign-off, or unnecessary ownership rules for shared animal and procedure records.

## Implementation

The application now uses central role and capability checks:

- Core roles and specialist capabilities are represented by stable Django permissions and seeded default groups.
- Project and experiment membership controls collaborative modification, while creator fields retain attribution.
- Recording ownership is attribution rather than an edit boundary for effective experiment members.
- `is_staff` is reserved for Django administration and does not grant laboratory privileges.
- Administrators manage ordinary accounts, roles and specialist capabilities through the User access page. Lab managers use the same page with a restricted scope (see [Lab manager](#lab-manager)).
- Existing installations are mapped to the new roles and memberships by the data migration.

## Access-control concepts

FLARE-ELN has three distinct forms of access control:

1. **Workspace role** — the user's general level of responsibility.
2. **Project and experiment membership** — which collaborative experimental records the user can modify.
3. **Additional capability** — narrowly scoped access such as managing lines and crossings, using the AI assistant, or using Services.

These concepts must remain separate. Project membership must not grant administrative privileges, and a special capability must not elevate a read-only user into a researcher.

### Creator, owner, and member

- **Creator** is permanent attribution: the person who created a project, experiment, recording, or other attributable record.
- **Project owner** is the person who manages a project's membership. It starts as the creator but can be handed over; see [Project ownership](#project-ownership).
- **Member** is a person allowed to collaborate on a project or experiment.
- Recording `owner` should be interpreted as its creator for attribution and audit history. It should not prevent other effective experiment members from editing the recording.
- Only designated membership administrators may add or remove project or experiment members.

## Workspace roles

Each ordinary user should have exactly one core workspace role. Roles are hierarchical: administrator includes lab-manager capabilities, and lab manager includes researcher capabilities.

### Administrator

Administrators can:

- Manage users, roles, and additional capabilities.
- Access technical administration functions.
- Configure shared visualisation settings.
- Configure the AI provider and AI assistant settings.
- Perform all lab-manager and researcher actions.

Django `is_staff` should mean eligibility to enter the Django administration site, not “lab manager.” Django superuser status remains a technical emergency override rather than an ordinary laboratory role.

### Lab manager

Lab managers can:

- Perform all researcher actions.
- Modify any project, experiment, recording, animal, or procedure regardless of membership or creator.
- Manage project and experiment memberships.
- Modify lines and crossings without joining an additional capability group.
- Manage genotype categories.
- Run workspace family maintenance and apply its proposed parent links.
- Use the User access page to create Researcher and Read-only accounts, and to edit, reset the password of, or deactivate those accounts, including their specialist capabilities. They can edit their own account details but not their own role or active status. They cannot assign the Lab Manager or Administrator role, or edit other lab managers, administrators, or superusers.

### Researcher

Researchers can:

- View workspace scientific records.
- Create and edit shared animal and procedure records.
- Create projects and experiments.
- Modify projects, experiments, and recordings when granted access through the membership rules below.
- Use ordinary recording imports and other scientific workflows available within experiments they can modify.
- Modify lines and crossings only when granted the additional Lines and Crossings Managers capability.

Animals and procedures remain shared laboratory records. They do not gain per-record ownership, because that would obstruct collaboration and require substantial additional model and interface complexity.

### Read-only

Read-only users are viewers. They can view records and existing attachments and generate exports or sharing links, but cannot create, edit, archive, restore, cancel, delete, import, run maintenance, change membership, or alter workspace configuration.

Membership of a project, experiment, or additional capability group must never override the read-only restriction.

## Project collaboration

Each project has:

- One immutable creator.
- An optional owner, who is always a member.
- A set of project members.

All project members may:

- Edit project metadata.
- Create experiments in the project.
- Modify every experiment in the project.
- Add and modify recordings in every experiment in the project.

The project owner, lab managers, and administrators may add or remove project members. Other project members may collaborate on content but may not change project membership.

### Project ownership

- A new project is owned by its creator. The creator field never changes; ownership can.
- The owner may hand ownership to another member. The owner cannot remove themselves, or leave the project without an owner, until they have done so.
- Lab managers and administrators may set, change, or clear the owner of any ordinary project. If they remove the owner from the members, they must choose a new owner or "No owner" in the same save.
- A project without an owner (for example, a legacy project created before roles existed) can be claimed: a researcher who saves a non-empty member list becomes its owner and stays a member. While an ownerless project has members, only those members may claim it. Editing only project details does not claim it.
- Service projects have no owner and no member management. Access to Services comes from the `lab.use_services` capability (see [Services](#services)).
- Owner changes are recorded in project history.

Project access is inherited dynamically. Project members must not be copied into the membership list of every experiment. Adding a project member immediately grants access to all current and future experiments; removing a member removes that inherited access without rewriting every experiment. Removal never changes historical creator attribution or audit events.

## Experiment collaboration

Each experiment has:

- One immutable creator.
- An optional set of experiment-specific members.
- Its inherited project members.

The experiment's **effective members** are the union of:

- Project members.
- Experiment-specific members.
- The project owner and the experiment creator.

All effective members may:

- Edit experiment metadata.
- Add recordings.
- Edit or delete any recording in the experiment, regardless of which member created it.
- Manage recording attachments and animal links.

This is intentionally collaborative. Recording ownership remains visible attribution but is not an edit boundary within an experiment.

The experiment creator may manage experiment-specific membership. The project owner may manage membership for every experiment within the project. Lab managers and administrators may manage all experiment memberships.

An experiment-specific member does not automatically become a project member and receives no access to other experiments unless access is separately granted.

Authenticated non-members may view projects, experiments, and recordings but cannot modify them. Lab managers and administrators override membership restrictions.

## Lines and crossings

The lines and crossings catalogue is visible to all authenticated users.

It may be modified by:

- Administrators.
- Lab managers.
- Researchers granted the additional **Lines and Crossings Managers** capability.

Read-only users may never modify the catalogue, even if mistakenly placed in the additional group. Lab managers and administrators do not need membership of the additional group.

## Settings and maintenance

Settings access is divided as follows:

| Area | Read-only | Researcher | Lab manager | Administrator |
| --- | --- | --- | --- | --- |
| Import templates | View only | View and modify initially | View and modify | View and modify |
| Recording types and fields | View only | View and modify initially | View and modify | View and modify |
| Genotype categories | No management access | No management access | Manage | Manage |
| Family maintenance | No | No | Run and apply | Run and apply |
| Visualisation settings | No | No | No | Configure |
| AI provider and assistant settings | No | No | No | Configure |

Import-template and recording-type modification will receive more specific permissions later. Until then, researchers, lab managers, and administrators may modify them; read-only users remain viewers only.

## AI access

AI availability has two separate controls:

1. The deployment feature switch `FLARE_AI_ENABLED` must enable the AI application.
2. The authenticated user must have the AI-use capability.

AI use is checked through the `flare_ai.use_assistant` permission (`lab.access.can_use_ai`). Lab Managers, Administrators and superusers always have it; other users get it through a group holding that permission, by default the one named by `FLARE_AI_GROUP_NAME` (**FLARE AI users**). AI provider settings are restricted to Administrators and superusers.

The target model is:

- Define a stable permission such as `flare_ai.use_assistant`.
- Retain **FLARE AI users** as the default database group and grant that permission to it.
- Check the permission in application code rather than checking the group's name.
- Preserve existing group membership when migrating current installations.
- Keep `FLARE_AI_ENABLED` as the deployment-level feature switch.
- Restrict AI provider configuration to administrators through a separate capability such as `flare_ai.configure_assistant`.
- Ensure AI tools enforce the same record permissions as direct interface actions. AI membership must never bypass workspace role or project/experiment membership.

AI-group membership is an additional capability, not a workspace role. Lab Managers and Administrators receive it, and Lines & Crossings management and Services, automatically through their role; Researchers and Read-only users need it granted explicitly.

## Services

The Services area (lab-wide service experiments such as genotyping) is visible to every authenticated user, including Read-only users. Adding and modifying service records is gated by the `lab.use_services` capability, granted through the default **Services users** group.

- Lab managers and administrators always have it.
- Researchers with it can add and edit records in every service experiment; membership is not used.
- Like every capability, it does not lift the Read-only restriction.
- Without it, users can still open Services and its recordings, but cannot add or edit service records, and service **Add record** actions in the animal editor are hidden.
- New accounts have it ticked by default. Migration 0091 granted it to every existing account, because Services was previously open to everyone.

## Permission and group implementation principle

Group names should not be hard-coded into model fields or permission checks. Names are organisational labels and administrators may need to rename them.

Instead:

- Declare stable capability identifiers in code, for example `lab.manage_workspace`, `lab.manage_lines_crossings`, `lab.run_maintenance`, `lab.configure_visualisation`, `lab.use_services`, `flare_ai.use_assistant`, and `flare_ai.configure_assistant`.
- Seed default Django groups and their permission assignments through a data migration.
- Check capabilities with Django's permission API rather than comparing group names.
- Treat the core role groups as mutually exclusive during user administration.
- Use additive groups only for narrow capabilities such as AI use, lines/crossings management and Services.
- Store project and experiment memberships as ordinary application relationships because they apply to particular records, not the whole workspace.

Default groups should be provisioned for:

- Administrators.
- Lab managers.
- Researchers.
- Read-only users.
- Lines and Crossings Managers.
- Services users.
- FLARE AI users.

The group assignments are editable database configuration; the permission identifiers and their meaning are the stable application contract.

## Deferred refinement

- Import templates and recording types will receive more fine-grained modification permissions later.

Read-only users may generate exports and sharing links. Animal archival/restoration and procedure cancellation remain researcher actions. The User access page enforces one core role per ordinary account and allows administrators and lab managers (within their scope) to assign the three current specialist capabilities (AI Assistant, Lines and Crossings Manager, Services) in the account's **Permissions** section. Nobody can change their own role or deactivate their own account.
