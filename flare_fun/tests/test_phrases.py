from datetime import date, datetime, time

from django.test import TestCase
from django.utils import timezone

from lab.models import SharedLink

from ..phrases import creators, display_phrase, normalize_phrase, phrase_in, phrase_of, phrases
from ._support import NEXT_ROUND, ROUND, make_code, make_user


class PhraseTests(TestCase):
    def test_prefix_is_stripped_and_words_shown_with_spaces(self):
        self.assertEqual(phrase_of("m-wobbly-pickle"), "wobbly-pickle")
        self.assertEqual(phrase_of("r-very-sleepy-otter"), "very-sleepy-otter")
        self.assertEqual(display_phrase("wobbly-pickle"), "wobbly pickle")
        self.assertEqual(normalize_phrase("  Wobbly   PICKLE "), "wobbly-pickle")
        self.assertEqual(normalize_phrase("wobbly-pickle"), "wobbly-pickle")

    def test_only_codes_made_that_week_count_and_m_r_twins_are_one_phrase(self):
        make_code("m-wobbly-pickle")
        make_code("r-wobbly-pickle")
        make_code("r-very-sleepy-otter")
        make_code("m-too-early", made=date(2026, 11, 29))
        make_code("m-too-late", made=date(2026, 12, 7))
        self.assertEqual(
            sorted(row["phrase"] for row in phrases(ROUND, NEXT_ROUND)),
            ["very-sleepy-otter", "wobbly-pickle"],
        )

    def test_week_edges(self):
        make_code("m-first-minute", made=ROUND)
        link = make_code("m-last-second")
        last = timezone.make_aware(datetime.combine(date(2026, 12, 6), time(23, 59, 59)))
        SharedLink.objects.filter(pk=link.pk).update(created_at=last)
        self.assertTrue(phrase_in("first-minute", ROUND, NEXT_ROUND))
        self.assertTrue(phrase_in("last-second", ROUND, NEXT_ROUND))

    def test_phrase_membership(self):
        make_code("r-wobbly-pickle")
        self.assertTrue(phrase_in("wobbly-pickle", ROUND, NEXT_ROUND))
        self.assertFalse(phrase_in("wobbly", ROUND, NEXT_ROUND))
        self.assertFalse(phrase_in("made-up", ROUND, NEXT_ROUND))
        self.assertFalse(phrase_in("", ROUND, NEXT_ROUND))

    def test_creators_of_a_phrase_that_week(self):
        ann, bob, cat = make_user("ann"), make_user("bob"), make_user("cat")
        make_code("m-wobbly-pickle", made=date(2026, 11, 30), by=bob)
        make_code("r-wobbly-pickle", made=date(2026, 12, 4), by=ann)
        make_code("m-sleepy-otter", by=bob)
        make_code("r-sleepy-otter", by=bob)
        make_code("m-orphan-code", by=None)
        make_code("r-orphan-code", made=date(2026, 12, 8), by=cat)  # next round
        found = creators(["wobbly-pickle", "sleepy-otter", "orphan-code"], ROUND, NEXT_ROUND)
        self.assertEqual(found["wobbly-pickle"], [bob, ann])  # earliest first
        self.assertEqual(found["sleepy-otter"], [bob])
        self.assertEqual(found["orphan-code"], [None])
