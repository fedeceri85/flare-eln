"""Weekly rounds: during each week, people pick their favourite code from the
week before. One vote each, and it is final."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Max
from django.utils import timezone

from .models import Vote
from .phrases import phrase_in, phrases

WEEK = timedelta(days=7)


class VoteError(Exception):
    pass


def week_start(day):
    return day - timedelta(days=day.weekday())


def current_round(today=None):
    """The round open for voting today: last week's codes (Monday start)."""
    return week_start(today or timezone.localdate()) - WEEK


def ballot(round_start):
    return phrases(round_start, round_start + WEEK)


def my_vote(user, round_start):
    return Vote.objects.filter(user=user, round_start=round_start).first()


def cast_vote(user, phrase, today=None):
    round_start = current_round(today)
    if not phrase_in(phrase, round_start, round_start + WEEK):
        raise VoteError(
            f"Only codes made {round_start:%-d %b} – {round_start + WEEK - timedelta(days=1):%-d %b} are in this round."
        )
    already = "You have already voted in this round. Votes are final."
    if my_vote(user, round_start):
        raise VoteError(already)
    try:
        with transaction.atomic():
            return Vote.objects.create(user=user, phrase=phrase, round_start=round_start)
    except IntegrityError:
        # A second tab voted at the same moment.
        raise VoteError(already)


def leaderboard(round_start, limit=20):
    """Phrases in a round ranked by votes. Ties share a rank (1, 2, 2, 4)."""
    rows = list(
        Vote.objects.filter(round_start=round_start)
        .values("phrase")
        .annotate(votes=Count("pk"), last_vote=Max("cast_at"))
        .order_by("-votes", "phrase")[:limit]
    )
    previous_votes = None
    rank = 0
    for position, row in enumerate(rows, start=1):
        if row["votes"] != previous_votes:
            rank = position
            previous_votes = row["votes"]
        row["rank"] = rank
    return rows
