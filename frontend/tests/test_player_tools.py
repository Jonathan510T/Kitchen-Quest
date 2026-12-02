import unittest
from datetime import date, timedelta
from frontend.player_tools import daily_recipe, favorite_recipes, rank_roadmap, new_achievements


class PlayerToolsTests(unittest.TestCase):
    def setUp(self):
        self.recipes = [{'id': 1}, {'id': 2}, {'id': 3}]

    def test_daily_recipe(self):
        today = date(2026, 12, 1)
        first = daily_recipe(self.recipes, today)
        self.assertEqual(first, daily_recipe(self.recipes[::-1], today))
        self.assertNotEqual(first, daily_recipe(self.recipes, today + timedelta(days=1)))
        self.assertIsNone(daily_recipe([], today))
        self.assertIsNone(daily_recipe([{'id': 4, 'unlocked': False}], today))
        self.assertEqual(daily_recipe([{'id': 4, 'unlocked': False}, self.recipes[0]], today), self.recipes[0])

    def test_favorites(self):
        self.assertEqual(favorite_recipes(self.recipes, {'2'}), [self.recipes[1]])
        self.assertEqual(favorite_recipes(self.recipes, set()), [])

    def test_rank_roadmap(self):
        ranks = [(1, 0, 'Prep Cook'), (2, 100, 'Commis Chef')]
        self.assertEqual(rank_roadmap(99, ranks), [(1, 'Prep Cook', 0, True), (2, 'Commis Chef', 100, False)])
        self.assertTrue(rank_roadmap(100, ranks)[1][3])

    def test_new_achievements(self):
        current = [('First Star', True), ('Perfect Plate', True), ('Explorer', False)]
        self.assertEqual(new_achievements(None, current), [])
        self.assertEqual(new_achievements({'First Star'}, current), ['Perfect Plate'])
        self.assertEqual(new_achievements({'First Star', 'Perfect Plate'}, current), [])
