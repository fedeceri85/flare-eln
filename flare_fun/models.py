from django.conf import settings
from django.db import models


class Vote(models.Model):
    """A person's single, final vote in a weekly round.

    A round is named after the week whose codes are on the ballot
    (``round_start`` = that Monday); its voting runs through the following
    week. The phrase is stored as text (``wobbly-pickle``), not as a link to a
    lab record, so the game never depends on or changes lab data."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fun_votes")
    phrase = models.CharField(max_length=64, db_index=True)
    round_start = models.DateField(help_text="Monday of the week whose codes are being voted on.")
    cast_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # One vote per person per round; votes cannot be changed.
            models.UniqueConstraint(fields=["user", "round_start"], name="fun_vote_once_per_round"),
        ]

    def __str__(self):
        return f"{self.user} → {self.phrase} (week of {self.round_start:%d %b %Y})"
