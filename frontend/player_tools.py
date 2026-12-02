from datetime import date


def daily_recipe(recipes, day=None):
    available = sorted((r for r in recipes if r.get('id') is not None and r.get('unlocked', True)), key=lambda r: str(r['id']))
    if not available:
        return None
    return available[(day or date.today()).toordinal() % len(available)]


def favorite_recipes(recipes, favorites):
    return [r for r in recipes if str(r.get('id')) in favorites]


def rank_roadmap(total_xp, thresholds):
    return [(level, title, xp, total_xp >= xp) for level, xp, title in thresholds]


def new_achievements(previous, current):
    if previous is None:
        return []
    return [name for name, earned in current if earned and name not in previous]
