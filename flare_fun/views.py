from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from lab.access import is_researcher
from lab.user_display import user_tag_html

from .phrases import creators, display_phrase, normalize_phrase, vote_count
from .voting import WEEK, VoteError, ballot, cast_vote, current_round, leaderboard as ranked, my_vote, week_start

SORTS = {
    "new": ("Newest", ("-first_seen", "phrase")),
    "votes": ("Most votes", ("-round_votes", "phrase")),
    "az": ("A–Z", ("phrase",)),
}
PAGE_SIZE = 50
TITLE = "Share code awards"
DAY = timedelta(days=1)


def can_vote(user):
    # lab's RolePermissionMiddleware refuses every POST from Read-only users,
    # so they can browse and watch the leaderboards but not vote.
    return is_researcher(user)


def tallies_visible(user, vote, ballot_is_empty):
    """Voters see the open round's tallies only after voting, so the counts
    cannot sway them. Read-only users cannot vote, so they see them."""
    return not can_vote(user) or vote is not None or ballot_is_empty


def first_name_tags(people):
    """Name tags showing first names only (login name if none is set)."""
    people = [person for person in people if person is not None]
    if not people:
        return "—"
    return format_html_join(" ", "{}", (
        (user_tag_html(person, label=person.first_name.strip() or person.get_username()),)
        for person in people
    ))


def with_display(rows):
    for row in rows:
        row["display"] = display_phrase(row["phrase"])
    return rows


@login_required(login_url="lab:login")
@require_GET
def index(request):
    today = timezone.localdate()
    round_start = current_round(today)
    query = request.GET.get("q", "").strip()
    vote = my_vote(request.user, round_start)
    rows = ballot(round_start).annotate(round_votes=vote_count(round_start=round_start))
    reveal = tallies_visible(request.user, vote, not rows.exists())
    sorts = {key: value for key, value in SORTS.items() if reveal or key != "votes"}
    # Sorting by votes would give the ranking away while tallies are hidden.
    sort = request.GET.get("sort") if request.GET.get("sort") in sorts else "new"
    if query:
        rows = rows.filter(phrase__icontains=normalize_phrase(query))
    page_obj = Paginator(rows.order_by(*SORTS[sort][1]), PAGE_SIZE).get_page(request.GET.get("page"))
    with_display(page_obj.object_list)
    filters = {key: value for key, value in (("q", query), ("sort", sort)) if value}
    return render(request, "flare_fun/index.html", {
        "page_title": TITLE,
        "round_start": round_start,
        "round_end": round_start + WEEK - DAY,
        "voting_ends": week_start(today) + WEEK - DAY,
        "page_obj": page_obj,
        "query": query,
        "sort": sort,
        "sorts": [(key, label) for key, (label, _) in sorts.items()],
        "query_string": urlencode(filters),
        "my_vote": vote,
        "my_vote_display": display_phrase(vote.phrase) if vote else "",
        "can_vote": can_vote(request.user),
        "voting_open": can_vote(request.user) and vote is None,
        "reveal": reveal,
        "top_so_far": with_display(ranked(round_start, limit=5)) if reveal else [],
        "hidden_placeholders": range(3),
    })


def _back(request):
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}) \
            and target.startswith(reverse("flare_fun:index")):
        return redirect(target)
    return redirect("flare_fun:index")


@login_required(login_url="lab:login")
@require_POST
def vote(request):
    phrase = normalize_phrase(request.POST.get("phrase"))
    if not can_vote(request.user):
        messages.error(request, "Voting needs a Researcher account or above.")
    elif not phrase:
        messages.error(request, "Choose a code first.")
    else:
        try:
            cast_vote(request.user, phrase)
        except VoteError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Your vote for “{display_phrase(phrase)}” is in. The tallies are now visible.")
    return _back(request)


def _requested_round(value, default):
    """Any date in a week selects that week's round; anything else, the open round."""
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        return default
    return min(week_start(day), default)


@login_required(login_url="lab:login")
@require_GET
def leaderboard(request):
    today = timezone.localdate()
    open_round = current_round(today)
    round_start = _requested_round(request.GET.get("round"), open_round)
    is_open = round_start == open_round
    reveal = not is_open or tallies_visible(
        request.user, my_vote(request.user, round_start), not ballot(round_start).exists(),
    )
    rows = with_display(ranked(round_start)) if reveal else []
    made_by = creators([row["phrase"] for row in rows], round_start, round_start + WEEK)
    for row in rows:
        row["generated_by"] = first_name_tags(made_by.get(row["phrase"], []))
    following = round_start + WEEK
    return render(request, "flare_fun/leaderboard.html", {
        "page_title": TITLE,
        "round_start": round_start,
        "round_end": following - DAY,
        "rows": rows,
        "reveal": reveal,
        "is_open": is_open,
        # A round's voting runs through the week after its codes.
        "voting_ends": following + WEEK - DAY,
        "previous_round": round_start - WEEK,
        "next_round": following if following <= open_round else None,
    })
