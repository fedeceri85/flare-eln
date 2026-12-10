from django import forms

from ..models import Task
from ..tasks import task_assignees
from ..user_display import UserMultipleChoiceField, use_user_picker


class TaskForm(forms.ModelForm):
    people = UserMultipleChoiceField(queryset=task_assignees(), label="Assign to")

    class Meta:
        model = Task
        fields = ["people", "title", "note"]
        labels = {"title": "Task", "note": "Note"}
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"note": "Optional: anything they need to know."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Re-read the assignees on every form, not once at import.
        self.fields["people"].queryset = task_assignees()
        use_user_picker(self.fields["people"], "Type a name to add someone")
