from datetime import date

from django.test import TestCase

from ..models import Vote
from ..voting import VoteError, cast_vote, current_round, leaderboard, my_vote, week_start
from ._support import NEXT_ROUND, ROUND, TODAY, make_code, make_user


class VotingTests(TestCase):
    def setUp(self):
        self.user = make_user("voter")
        for words in ("one-fish", "two-fish", "red-fish", "blue-fish"):
            make_code(f"m-{words}")

    def test_round_is_last_weeks_codes(self):
        self.assertEqual(current_round(TODAY), ROUND)
        self.assertEqual(current_round(date(2026, 12, 7)), ROUND)   # Monday
        self.assertEqual(current_round(date(2026, 12, 13)), ROUND)  # Sunday
        self.assertEqual(current_round(date(2026, 12, 14)), NEXT_ROUND)
        self.assertEqual(week_start(date(2027, 1, 1)), date(2026, 12, 28))

    def test_one_vote_per_round_and_it_is_final(self):
        cast_vote(self.user, "one-fish", TODAY)
        for phrase in ("two-fish", "one-fish"):
            with self.assertRaisesMessage(VoteError, "Votes are final"):
                cast_vote(self.user, phrase, date(2026, 12, 13))
        self.assertEqual(my_vote(self.user, ROUND).phrase, "one-fish")
        self.assertEqual(Vote.objects.count(), 1)

    def test_codes_from_other_weeks_are_not_on_the_ballot(self):
        make_code("m-this-week", made=date(2026, 12, 8))
        make_code("m-long-ago", made=date(2026, 11, 20))
        for phrase in ("this-week", "long-ago", "green-eggs"):
            with self.assertRaisesMessage(VoteError, "Only codes made 30 Nov – 6 Dec are in this round"):
                cast_vote(self.user, phrase, TODAY)

    def test_next_week_opens_a_new_round(self):
        cast_vote(self.user, "one-fish", TODAY)
        make_code("m-snow-fish", made=date(2026, 12, 10))
        cast_vote(self.user, "snow-fish", date(2026, 12, 15))
        self.assertEqual(
            sorted(Vote.objects.values_list("round_start", "phrase")),
            [(ROUND, "one-fish"), (NEXT_ROUND, "snow-fish")],
        )

    def test_leaderboard_counts_one_round_and_ties_share_a_rank(self):
        voters = [make_user(f"v{index}") for index in range(5)]
        for voter, phrase in zip(voters, ("one-fish", "one-fish", "two-fish", "red-fish", "blue-fish")):
            cast_vote(voter, phrase, TODAY)
        make_code("m-snow-fish", made=date(2026, 12, 10))
        cast_vote(voters[0], "snow-fish", date(2026, 12, 15))
        ranks = [(row["phrase"], row["rank"]) for row in leaderboard(ROUND)]
        self.assertEqual(ranks, [("one-fish", 1), ("blue-fish", 2), ("red-fish", 2), ("two-fish", 2)])
        self.assertEqual([row["phrase"] for row in leaderboard(NEXT_ROUND)], ["snow-fish"])
