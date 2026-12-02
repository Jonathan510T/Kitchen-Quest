"""Signed-in challenge hub and recipe results dialog."""

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal, QSettings
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLineEdit, QDialog, QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget)

if __package__:
    from .player_tools import daily_recipe, favorite_recipes, rank_roadmap, new_achievements
    from .recipe_tools import browse_recipes, chef_stats, achievements
    from .api_client import ApiError
    from .async_requests import RequestRunner
else:
    from player_tools import daily_recipe, favorite_recipes, rank_roadmap, new_achievements
    from recipe_tools import browse_recipes, chef_stats, achievements
    from api_client import ApiError
    from async_requests import RequestRunner

from gameplay.engine import LEVEL_THRESHOLDS
from gameplay.models import AttemptResult, RecipeChallenge
from gameplay.recipes import get_challenge_by_id, get_default_challenges

# Kitchen theme palette
BEIGE = "#f6ecd6"
BEIGE_DARK = "#ead9b8"
CREAM = "#fffaf0"
BROWN = "#3e2a1e"
BROWN_SOFT = "#7a6352"
RED = "#c8362b"
GREEN = "#2e7d32"
GOLD = "#d48806"

class ResultsDialog(QDialog):
    """Displays challenge results, star ratings, accuracy score, and XP rewards."""

    def __init__(self, result: AttemptResult, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dish Evaluation")
        self.resize(520, 560)
        self.setStyleSheet(f"""
            QDialog {{ background: {BEIGE}; }}
            QLabel {{ color: {BROWN}; }}
            QFrame#card {{ background: {CREAM}; border: 2px solid {BEIGE_DARK}; border-radius: 12px; }}
            QPushButton#primary {{
                background: {RED}; color: white; font-weight: bold; border-radius: 8px; padding: 10px 20px; font-size: 14px;
            }}
            QPushButton#primary:hover {{ background: #b02d23; }}
        """)

        layout = QVBoxLayout(self)
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)

        # Star Rating Header
        stars_str = "⭐" * result.stars + "☆" * (3 - result.stars)
        stars_lbl = QLabel(stars_str)
        stars_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stars_lbl.setStyleSheet("font-size: 40px; margin-top: 10px;")
        card_layout.addWidget(stars_lbl)

        # Title
        title_text = "Culinary Triumph!" if result.passed else "Needs More Practice"
        title_lbl = QLabel(title_text)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet(f"font-size: 22px; font-weight: bold; color: {RED if not result.passed else GREEN};")
        card_layout.addWidget(title_lbl)

        # Score & XP
        score_box = QHBoxLayout()
        acc_lbl = QLabel(f"Accuracy: <b>{result.accuracy_score}%</b>")
        acc_lbl.setStyleSheet("font-size: 16px;")
        xp_lbl = QLabel(f"XP Earned: <b>+{result.xp_earned} XP</b>")
        xp_lbl.setStyleSheet(f"font-size: 16px; color: {GOLD}; font-weight: bold;")
        score_box.addWidget(acc_lbl)
        score_box.addWidget(xp_lbl)
        card_layout.addLayout(score_box)

        # Leveled up banner
        if result.leveled_up:
            lvl_banner = QLabel(f"🎉 LEVEL UP! You are now a <b>{result.rank_title}</b> (Level {result.new_level})!")
            lvl_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lvl_banner.setStyleSheet(f"background: #fff8e1; border: 1px solid {GOLD}; border-radius: 6px; padding: 8px; font-size: 14px;")
            card_layout.addWidget(lvl_banner)

        # Category Scores
        cat_group = QGroupBox("Performance Breakdown")
        cat_group.setStyleSheet(f"QGroupBox {{ font-weight: bold; color: {BROWN}; margin-top: 10px; }}")
        cat_layout = QVBoxLayout(cat_group)
        for cat, score in result.category_scores.items():
            row = QHBoxLayout()
            row.addWidget(QLabel(cat))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(score))
            bar.setFixedHeight(14)
            bar.setTextVisible(False)
            bar.setStyleSheet(f"""
                QProgressBar {{ background: {BEIGE_DARK}; border-radius: 4px; }}
                QProgressBar::chunk {{ background: {GREEN if score >= 80 else (GOLD if score >= 60 else RED)}; border-radius: 4px; }}
            """)
            row.addWidget(bar)
            val_lbl = QLabel(f"{int(score)}%")
            val_lbl.setFixedWidth(40)
            row.addWidget(val_lbl)
            cat_layout.addLayout(row)
        card_layout.addWidget(cat_group)

        # Chef Feedback
        fb_group = QGroupBox("Head Chef's Notes")
        fb_group.setStyleSheet(f"QGroupBox {{ font-weight: bold; color: {BROWN}; margin-top: 10px; }}")
        fb_layout = QVBoxLayout(fb_group)
        for note in result.feedback[:4]:
            n_lbl = QLabel(f"• {note}")
            n_lbl.setWordWrap(True)
            n_lbl.setStyleSheet(f"color: {BROWN_SOFT}; font-size: 13px;")
            fb_layout.addWidget(n_lbl)
        card_layout.addWidget(fb_group)

        layout.addWidget(card)

        btn_box = QHBoxLayout()
        ok_btn = QPushButton("Continue", self)
        ok_btn.setObjectName("primary")
        ok_btn.clicked.connect(self.accept)
        btn_box.addStretch()
        btn_box.addWidget(ok_btn)
        btn_box.addStretch()
        layout.addLayout(btn_box)


class KitchenHubWidget(QWidget):
    """The game hub displaying user level, XP progress, and available cooking challenges."""

    challenge_selected = Signal(object)  # Emits RecipeChallenge
    signout_requested = Signal()

    def __init__(self, username: str, user_id: int, api_client=None, token: str | None = None, parent=None):
        super().__init__(parent)
        self.username = username
        self.user_id = user_id
        self.api_client = api_client
        self.token = token
        self.preferences = QSettings("KitchenQuest", "PlayerPreferences")
        self.favorite_key = f"players/{user_id}/favorites"
        self.favorites = {str(value) for value in self.preferences.value(self.favorite_key, [], type=list)}
        self._earned_achievements = None
        self._total_xp = 0
        self._daily = None
        self.tasks = RequestRunner(self)
        self.tasks.busy_changed.connect(self._busy_changed)
        self.tasks.settled.connect(self._finish_close)
        self._closing = False
        self._setup_ui()
        QTimer.singleShot(0, self.refresh_progress)

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(16)

        # PROFILE / XP HEADER
        header_card = QFrame()
        header_card.setObjectName("card")
        header_card.setStyleSheet(f"""
            QFrame#card {{ background: {CREAM}; border: 2px solid {BEIGE_DARK}; border-radius: 12px; padding: 12px; }}
        """)
        h_layout = QHBoxLayout(header_card)

        avatar_lbl = QLabel("👨‍🍳")
        avatar_lbl.setStyleSheet("font-size: 44px;")
        h_layout.addWidget(avatar_lbl)

        info_box = QVBoxLayout()
        self.name_lbl = QLabel(f"Chef <b>{self.username}</b>")
        self.name_lbl.setStyleSheet(f"font-size: 20px; color: {BROWN};")
        info_box.addWidget(self.name_lbl)

        self.rank_lbl = QLabel("Level 1: Prep Cook")
        self.rank_lbl.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {RED};")
        info_box.addWidget(self.rank_lbl)

        # XP Bar
        self.xp_bar = QProgressBar()
        self.xp_bar.setRange(0, 100)
        self.xp_bar.setValue(0)
        self.xp_bar.setStyleSheet(f"""
            QProgressBar {{ background: {BEIGE_DARK}; border-radius: 6px; height: 14px; text-align: center; }}
            QProgressBar::chunk {{ background: {GOLD}; border-radius: 6px; }}
        """)
        info_box.addWidget(self.xp_bar)
        self.xp_text_lbl = QLabel("0 / 100 XP")
        self.xp_text_lbl.setStyleSheet(f"font-size: 11px; color: {BROWN_SOFT};")
        info_box.addWidget(self.xp_text_lbl)
        h_layout.addLayout(info_box)

        rank_btn = QPushButton("Chef ranks")
        rank_btn.clicked.connect(self._show_ranks)
        h_layout.addWidget(rank_btn)
        h_layout.addStretch()

        self.stars_count_lbl = QLabel("⭐ Total Stars: 0")
        self.stars_count_lbl.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {GOLD};")
        h_layout.addWidget(self.stars_count_lbl)

        signout_btn = QPushButton("Sign out")
        signout_btn.setStyleSheet(f"background: {BEIGE_DARK}; color: {BROWN}; font-weight: bold; padding: 8px 16px; border-radius: 6px;")
        signout_btn.clicked.connect(self.signout_requested.emit)
        h_layout.addWidget(signout_btn)

        main_layout.addWidget(header_card)

        # Shown only when saved progress cannot be loaded from the server
        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #b3261e; font-size: 13px; font-weight: bold;")
        self.status_lbl.hide()
        main_layout.addWidget(self.status_lbl)
        self.reload_btn = QPushButton("Refresh lessons")
        self.reload_btn.clicked.connect(self.refresh_progress)
        main_layout.addWidget(self.reload_btn)
        self.skills_lbl = QLabel()
        self.skills_lbl.setWordWrap(True)
        main_layout.addWidget(self.skills_lbl)

        # RECIPES / CHALLENGES TITLE
        ch_title = QLabel("🍳 Cooking Challenges & Lessons")
        ch_title.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {BROWN};")
        main_layout.addWidget(ch_title)

        self._recipes = []
        self.dashboard_lbl = QLabel("Recipe progress unavailable")
        self.dashboard_lbl.setWordWrap(True)
        self.dashboard_lbl.setStyleSheet(f"color: {BROWN}; background: {CREAM}; padding: 8px; border-radius: 6px;")
        main_layout.addWidget(self.dashboard_lbl)
        self.achievement_lbl = QLabel("Achievements unavailable")
        self.achievement_lbl.setWordWrap(True)
        main_layout.addWidget(self.achievement_lbl)
        self.achievement_notice = QLabel()
        self.achievement_notice.setWordWrap(True)
        self.achievement_notice.setStyleSheet(f"background: {CREAM}; color: {GREEN}; font-weight: bold; padding: 8px;")
        self.achievement_notice.hide()
        main_layout.addWidget(self.achievement_notice)
        daily_row = QHBoxLayout()
        self.daily_label = QLabel("Daily challenge unavailable")
        self.daily_label.setWordWrap(True)
        daily_row.addWidget(self.daily_label, 1)
        self.daily_button = QPushButton("Cook daily recipe")
        self.daily_button.setEnabled(False)
        self.daily_button.clicked.connect(self._start_daily)
        daily_row.addWidget(self.daily_button)
        main_layout.addLayout(daily_row)
        controls = QHBoxLayout()
        self.recipe_search = QLineEdit()
        self.recipe_search.setPlaceholderText("Search recipes...")
        self.recipe_search.setAccessibleName("Search recipes")
        self.recipe_search.setClearButtonEnabled(True)
        controls.addWidget(self.recipe_search, 2)
        self.difficulty_filter = QComboBox()
        self.difficulty_filter.addItems(["All difficulties", "Beginner", "Intermediate", "Advanced"])
        self.difficulty_filter.setAccessibleName("Difficulty filter")
        controls.addWidget(self.difficulty_filter)
        self.recipe_sort = QComboBox()
        self.recipe_sort.addItems(["Default", "Name", "Difficulty", "Shortest time", "Highest XP"])
        self.recipe_sort.setAccessibleName("Recipe sort order")
        controls.addWidget(self.recipe_sort)
        self.favorites_only = QCheckBox("Favorites only")
        controls.addWidget(self.favorites_only)
        main_layout.addLayout(controls)
        self.recipe_count = QLabel()
        main_layout.addWidget(self.recipe_count)

        # SCROLLABLE CHALLENGE CARDS
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }}")
        cards_widget = QWidget()
        self.cards_layout = QVBoxLayout(cards_widget)
        self.cards_layout.setSpacing(12)
        scroll.setWidget(cards_widget)

        main_layout.addWidget(scroll, stretch=1)
        self.recipe_search.textChanged.connect(self._render_recipes)
        self.difficulty_filter.currentIndexChanged.connect(self._render_recipes)
        self.recipe_sort.currentIndexChanged.connect(self._render_recipes)
        self.favorites_only.toggled.connect(self._render_recipes)

    def refresh_progress(self):
        """Fetch updated progress and challenges from API client or local service."""
        if self._closing:
            return
        if self.api_client:
            self.tasks.start(
                lambda: (self.api_client.get_progress(self.token), self.api_client.get_challenges(self.token)),
                lambda data: self._apply_progress(*data), self._load_failed,
            )
        else:
            challenges = [c.to_dict() for c in get_default_challenges()]
            progress = {"current_level": 1, "rank_title": "Prep Cook", "total_xp": 0, "current_level_base_xp": 0, "next_level_xp": 100, "total_stars": 0}
            self._apply_progress(progress, challenges)

    def _busy_changed(self, busy):
        self.reload_btn.setEnabled(not busy)
        self.recipe_search.setEnabled(not busy)
        self.difficulty_filter.setEnabled(not busy)
        self.recipe_sort.setEnabled(not busy)
        self.favorites_only.setEnabled(not busy)
        self.daily_button.setEnabled(not busy and self._daily is not None)
        for index in range(self.cards_layout.count()):
            self.cards_layout.itemAt(index).widget().setEnabled(not busy)
        if busy:
            self.status_lbl.setText("Loading your kitchen...")
            self.status_lbl.show()

    def _load_failed(self, message):
        self.status_lbl.setText(f"Could not load your saved progress: {message}")
        self.status_lbl.show()

    def _apply_progress(self, progress, challenges):
        self.status_lbl.hide()
        self.skills_lbl.setText("Unlocked skills: " + ", ".join(s.replace("_", " ").title() for s in progress.get("unlocked_skills", [])))

        # Update header
        lvl = progress.get("current_level", 1)
        title = progress.get("rank_title", "Prep Cook")
        total_xp = progress.get("total_xp", 0)
        base_xp = progress.get("current_level_base_xp", 0)
        next_xp = progress.get("next_level_xp", 100)
        stars = progress.get("total_stars", 0)

        self.rank_lbl.setText(f"Level {lvl}: <b>{title}</b>")
        self.stars_count_lbl.setText(f"⭐ Total Stars: {stars}")

        range_xp = max(1, next_xp - base_xp)
        cur_xp_in_lvl = max(0, total_xp - base_xp)
        pct = min(100, int((cur_xp_in_lvl / range_xp) * 100))
        self.xp_bar.setValue(pct)
        self.xp_text_lbl.setText(f"{total_xp} / {next_xp} XP to next level")

        self._total_xp = total_xp
        self._recipes = list(challenges)
        self._daily = daily_recipe(self._recipes)
        self.daily_button.setEnabled(self._daily is not None and not self.tasks.busy)
        self.daily_label.setText(f"Daily challenge: {self._daily.get('title', 'Recipe')}" if self._daily else "Daily challenge unavailable")
        stats = chef_stats(self._recipes)
        self.dashboard_lbl.setText(f"Recipes with stars: {stats['starred']}/{stats['total']}   |   Three-star recipes: {stats['mastered']}   |   Recipe stars: {stats['stars']}")
        current = achievements(stats)
        self.achievement_lbl.setText("Achievements: " + "  ·  ".join(
            f"{'✓' if earned else '○'} {name}" for name, earned in current))
        unlocked = new_achievements(self._earned_achievements, current)
        self._earned_achievements = {name for name, earned in current if earned}
        if unlocked:
            self.achievement_notice.setText("Achievement unlocked: " + ", ".join(unlocked))
            self.achievement_notice.show()
            QTimer.singleShot(8000, self.achievement_notice.hide)
        self._render_recipes()

    def _render_recipes(self, *_args):
        challenges = browse_recipes(self._recipes, self.recipe_search.text(),
                                    self.difficulty_filter.currentText(), self.recipe_sort.currentText())
        if self.favorites_only.isChecked():
            challenges = favorite_recipes(challenges, self.favorites)
        self.recipe_count.setText(f"Showing {len(challenges)} of {len(self._recipes)} recipes")
        # Rebuild challenge cards
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not challenges:
            empty = QLabel("No recipes match. Try changing your filters or adding favorites.")
            empty.setWordWrap(True)
            self.cards_layout.addWidget(empty)
        for c_dict in challenges:
            card = self._create_challenge_card(c_dict)
            self.cards_layout.addWidget(card)

    def _create_challenge_card(self, c_dict: dict[str, Any]) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{ background: {CREAM}; border: 2px solid {BEIGE_DARK}; border-radius: 10px; padding: 14px; }}
            QFrame:hover {{ border: 2px solid {GOLD}; }}
        """)
        layout = QHBoxLayout(card)

        info = QVBoxLayout()
        title_row = QHBoxLayout()
        t_lbl = QLabel(c_dict.get("title", ""))
        t_lbl.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {BROWN};")
        title_row.addWidget(t_lbl)

        diff = c_dict.get("difficulty", "Beginner")
        diff_colors = {"Beginner": GREEN, "Intermediate": GOLD, "Advanced": RED}
        diff_lbl = QLabel(diff)
        diff_lbl.setStyleSheet(f"""
            background: {diff_colors.get(diff, GREEN)}; color: white; border-radius: 4px;
            padding: 2px 8px; font-size: 11px; font-weight: bold;
        """)
        title_row.addWidget(diff_lbl)
        title_row.addStretch()
        info.addLayout(title_row)

        desc_lbl = QLabel(c_dict.get("description", ""))
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(f"color: {BROWN_SOFT}; font-size: 13px;")
        info.addWidget(desc_lbl)

        meta_lbl = QLabel(f"⏱️ Limit: {c_dict.get('time_limit_seconds', 90)}s | 🏆 Base XP: {c_dict.get('base_xp', 100)} XP")
        meta_lbl.setStyleSheet(f"color: {BROWN_SOFT}; font-size: 12px; margin-top: 4px;")
        info.addWidget(meta_lbl)

        layout.addLayout(info, stretch=3)

        # Stars & Cook button
        right_box = QVBoxLayout()
        stars = c_dict.get("best_stars", 0)
        stars_lbl = QLabel("⭐" * stars + "☆" * (3 - stars) if stars > 0 else "Unplayed")
        stars_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stars_lbl.setStyleSheet(f"font-size: 18px; color: {GOLD}; font-weight: bold;")
        right_box.addWidget(stars_lbl)

        cook_btn = QPushButton("Cook Recipe 🍳")
        cook_btn.setEnabled(c_dict.get("unlocked", True))
        if not c_dict.get("unlocked", True):
            cook_btn.setText(f"Unlock at level {c_dict['required_level']}")
        cook_btn.setStyleSheet(f"""
            background: {RED}; color: white; font-weight: bold; padding: 10px 18px;
            border-radius: 6px; font-size: 14px;
        """)
        ch_id = c_dict.get("id")
        cook_btn.clicked.connect(lambda _, cid=ch_id: self._start_challenge(cid))
        right_box.addWidget(cook_btn)
        preview_btn = QPushButton("Recipe preview")
        preview_btn.clicked.connect(lambda _, data=c_dict: self._preview_recipe(data))
        right_box.addWidget(preview_btn)
        favorite_btn = QPushButton("Remove favorite" if str(ch_id) in self.favorites else "Add favorite")
        favorite_btn.clicked.connect(lambda _, cid=ch_id: self._toggle_favorite(cid))
        right_box.addWidget(favorite_btn)

        layout.addLayout(right_box, stretch=1)
        return card

    def _toggle_favorite(self, recipe_id):
        key = str(recipe_id)
        if key in self.favorites:
            self.favorites.remove(key)
        else:
            self.favorites.add(key)
        self.preferences.setValue(self.favorite_key, sorted(self.favorites))
        self.preferences.sync()
        self._render_recipes()

    def _start_daily(self):
        if self._daily and not self.tasks.busy and not self._closing:
            self._start_challenge(self._daily['id'])

    def _show_ranks(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Chef rank roadmap")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(f"Your total XP: {self._total_xp}"))
        ranks = rank_roadmap(self._total_xp, LEVEL_THRESHOLDS)
        for level, title, xp, reached in ranks:
            label = QLabel(f"Level {level}: {title} — {xp} XP {'(Reached)' if reached else ''}")
            label.setStyleSheet(f"color: {GREEN if reached else BROWN}; padding: 6px;")
            layout.addWidget(label)
        next_rank = next((r for r in ranks if not r[3]), None)
        if next_rank:
            layout.addWidget(QLabel(f"{next_rank[2] - self._total_xp} XP until {next_rank[1]}"))
        else:
            layout.addWidget(QLabel("Maximum chef rank reached!"))
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    def _preview_recipe(self, data):
        dialog = QDialog(self)
        dialog.setWindowTitle("Recipe preview")
        dialog.resize(520, 480)
        layout = QVBoxLayout(dialog)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        body = QVBoxLayout(content)
        lines = [data.get("title", "Recipe"),
                 f"Servings: {data.get('servings', 1)}", "Ingredients:"]
        lines.extend(f"• {i.get('quantity', '')} {i.get('unit', '')} {i.get('name', '')}" for i in data.get('ingredients', []))
        lines.append("\nInstructions:")
        lines.extend(f"{i.get('step_number', n)}. {i.get('title', '')}: {i.get('instruction', '')}" for n, i in enumerate(data.get('steps', []), 1))
        if data.get('chef_tip'):
            lines.append("\nChef tip: " + data['chef_tip'])
        label = QLabel("\n".join(lines))
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        body.addWidget(label)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        close_btn = QPushButton("Close preview")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)
        dialog.exec()

    def _start_challenge(self, challenge_id: int):
        if self.api_client:
            self.tasks.start(lambda: self.api_client.get_challenge(challenge_id, self.token),
                             self._challenge_loaded, self._load_failed)
        else:
            c = get_challenge_by_id(challenge_id)
            if c:
                self.challenge_selected.emit(c)

    def _challenge_loaded(self, data):
        if self._closing:
            return
        if not data.get("unlocked", True):
            self._load_failed(f"Reach level {data['required_level']} to unlock this recipe.")
            return
        try:
            challenge = RecipeChallenge.from_dict(data)
        except (KeyError, ValueError, TypeError):
            self._load_failed("This challenge has invalid data and cannot be started.")
            return
        self.status_lbl.hide()
        self.challenge_selected.emit(challenge)

    def closeEvent(self, event):
        if self.tasks.busy:
            self._closing = True
            event.ignore()
        else:
            super().closeEvent(event)

    def _finish_close(self):
        if self._closing:
            self.close()
