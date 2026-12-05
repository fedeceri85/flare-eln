"""Project ownership rules shared by the project edit and members forms.

- Lab Managers can set, change or clear the owner.
- The owner can hand ownership to another member, but cannot leave the
  project (or leave it ownerless) while still the owner.
- A researcher who saves a non-empty member list for an ownerless project
  becomes its owner.
- A request that omits the Owner field leaves the owner unchanged.
- The owner is always a member.
"""

from ..access import can_change_project_owner, eligible_collaborators, is_lab_manager
from ..user_display import UserChoiceField, use_user_picker


class ProjectOwnershipMixin:
    def setup_ownership(self, project, actor):
        self.ownership_project = project
        self.ownership_actor = actor
        if actor is None or not project.pk or not can_change_project_owner(actor, project):
            return
        manager = is_lab_manager(actor)
        self.fields["owner"] = UserChoiceField(
            queryset=eligible_collaborators(),
            required=not manager,
            initial=project.owner_id,
            empty_label="No owner" if manager else None,
            help_text=(
                "The owner manages this project's members and must be a member. "
                + ("Leave as 'No owner' to let the next researcher who saves the members take ownership."
                   if manager else
                   "To leave the project, first choose another member as owner.")
            ),
        )
        use_user_picker(self.fields["owner"], "Type a name to choose the owner")

    def _owner_submitted(self):
        return self.add_prefix("owner") in self.data

    def clean_ownership(self, members):
        if members is None:
            return
        self.ownership_members = list(members)
        if "owner" not in self.fields:
            return
        if not self._owner_submitted():
            self.cleaned_data["owner"] = self.ownership_project.owner
            self.errors.pop("owner", None)
        owner = self.cleaned_data.get("owner")
        if owner is None:
            return  # required=True already reports this for non-managers
        if owner.pk in {member.pk for member in members}:
            return
        actor = self.ownership_actor
        if owner.pk == actor.pk:
            message = "You are the owner. Choose another member as owner before removing yourself."
        elif is_lab_manager(actor):
            message = "The owner must be a project member. Add them as a member, choose another owner, or choose 'No owner'."
        else:
            message = "The owner must be a project member. Add them as a member or choose another owner."
        self.add_error("owner", message)

    def save_ownership(self, project):
        actor = self.ownership_actor
        if actor is None:
            return
        if "owner" in self.fields:
            project.owner = self.cleaned_data.get("owner")
        elif (
            project.owner_id is None
            and not project.is_service
            and not is_lab_manager(actor)
            and getattr(self, "ownership_members", None)
        ):
            project.owner = actor  # a researcher claims an ownerless project
        project.save(update_fields=["owner"])
        if project.owner_id:
            project.members.add(project.owner_id)
