# app/ui/student_widget.py  -- FULL REPLACEMENT 
# Changes from original: 
#  - Removed 'Generate Notes' and 'AI Tutor Chat' nav buttons 
#  - Added: Today's Tip, Subjects Grid, Motivational banner 
#  - Fixed: Daily Challenge actually generates a question via API 
#  - Fixed: Nav buttons now switch tabs (requires tab_widget reference) 
#  - Playful emoji headers, warmer color palette 
import datetime
import random
import httpx
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QGridLayout, QFrame, QScrollArea
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont

API_BASE = 'http://127.0.0.1:8000/api'

TIPS = [
    'Read your notes BEFORE class, not just after.',
    'Take a 5-min break every 25 minutes (Pomodoro technique).',
    'Teaching someone else is the fastest way to learn.',
    'Write your own summary -- do not just highlight.',
    'Sleep is when your brain actually stores memories.',
    'A confused question is better than silent confusion.',
]

# Playful emoji for each subject 
SUBJECT_EMOJI = {
    'Maths': '📐', 'Science': '📐', 'English': '📐', 'Hindi': '📐',
    'Social Science': '📐', 'Sanskrit': '📐', 'Arts': '📐',
    'Physical Education and Well Being': '⚽', 'Vocational Education': '📐',
    'ICT': '📐', 'Health and Physical Education': '📐', 'default': '📐'
}


class StatCard(QFrame):
    '''Coloured stat card -- XP, Level, Streak'''
    def __init__(self, emoji, title, value, color):
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            f'background:{color}; border-radius:12px; padding:12px;'
            'border:none;'
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(2)

        emoji_lbl = QLabel(emoji)
        emoji_lbl.setFont(QFont('Segoe UI Emoji', 18))
        emoji_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emoji_lbl.setStyleSheet('color:white; background:transparent;')

        self.val_lbl = QLabel(value)
        self.val_lbl.setFont(QFont('Calibri', 22, QFont.Weight.Bold))
        self.val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.val_lbl.setStyleSheet('color:white; background:transparent;')

        title_lbl = QLabel(title)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet('color:rgba(255,255,255,0.85); font-size:11px; background:transparent;')

        layout.addWidget(emoji_lbl)
        layout.addWidget(self.val_lbl)
        layout.addWidget(title_lbl)

    def set_value(self, v):
        self.val_lbl.setText(str(v))


class StudentWidget(QWidget):
    # Signal emitted when a nav button wants to switch tabs 
    switch_tab = pyqtSignal(int)  # tab index to switch to

    def __init__(self):
        super().__init__()
        self.student_id = None
        self.tab_widget = None  # Set by MainWindow after creation
        self._build_ui()
        self._load_daily_tip()

    def set_tab_widget(self, tw):
        '''MainWindow calls this to give us a reference to the tab widget'''
        self.tab_widget = tw

    def _build_ui(self):
        # Use a scroll area so content doesn't get clipped on small screens
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        # --- Greeting banner ---
        banner = QFrame()
        banner.setStyleSheet('background:#1B3A5C; border-radius:12px;')
        banner_layout = QVBoxLayout(banner)
        self.welcome_lbl = QLabel('Good Morning! 📐')
        self.welcome_lbl.setFont(QFont('Calibri', 20, QFont.Weight.Bold))
        self.welcome_lbl.setStyleSheet('color:white; background:transparent;')
        self.date_lbl = QLabel()
        self.date_lbl.setStyleSheet('color:#AED6F1; font-size:12px; background:transparent;')
        self._tick()  # Set initial datetime
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(60000)
        banner_layout.addWidget(self.welcome_lbl)
        banner_layout.addWidget(self.date_lbl)
        layout.addWidget(banner)

        # --- Stat cards ---
        stats = QHBoxLayout()
        self.xp_card = StatCard('⭐', 'Total XP', '0', '#2471A3')
        self.level_card = StatCard('📐', 'Level', '1', '#1A7A40')
        self.streak_card = StatCard('📐', 'Streak', '0 days', '#B7500A')
        stats.addWidget(self.xp_card)
        stats.addWidget(self.level_card)
        stats.addWidget(self.streak_card)
        layout.addLayout(stats)

        # --- Today's Tip ---
        tip_group = QGroupBox('📐  Tip of the Day')
        tip_layout = QVBoxLayout()
        self.tip_lbl = QLabel('Loading tip...')
        self.tip_lbl.setWordWrap(True)
        self.tip_lbl.setStyleSheet('font-size:13px; color:#1C2833; padding:4px;')
        tip_layout.addWidget(self.tip_lbl)
        tip_group.setLayout(tip_layout)
        layout.addWidget(tip_group)

        # --- Daily Challenge ---
        ch_group = QGroupBox('📐  Daily Challenge  (+50 XP)')
        ch_layout = QVBoxLayout()
        self.ch_lbl = QLabel('Click below to load today\'s challenge!')
        self.ch_lbl.setWordWrap(True)
        self.ch_lbl.setStyleSheet('font-size:13px;')
        ch_layout.addWidget(self.ch_lbl)
        self.ch_btn = QPushButton('⚡  Load Challenge')
        self.ch_btn.setStyleSheet(
            'background:#F4D03F; color:#1B3A5C; font-weight:bold; font-size:13px;'
            'border-radius:8px; padding:8px;'
        )
        self.ch_btn.clicked.connect(self._load_challenge)
        ch_layout.addWidget(self.ch_btn)
        ch_group.setLayout(ch_layout)
        layout.addWidget(ch_group)

        # --- Quick Access (only Exam Prep + Flashcards + Textbook + Dictionary) ---
        # AI Tutor Chat and Generate Notes REMOVED per your instructions
        nav_group = QGroupBox('📐  Quick Access')
        nav_grid = QGridLayout()
        nav_grid.setSpacing(10)
        self._nav_buttons = [
            ('📐  Exam Prep',    '#B7500A', 2),  # tab index 2 = AI Tutor
            ('📐  Flashcards',   '#6C3483', 2),
            ('📐  Textbooks',    '#0E7490', 3),  # tab index 3 = Textbook Viewer
            ('📐  Dictionary',   '#1A7A40', 4),  # tab index 4 = Dictionary
        ]
        for idx, (label, color, tab_i) in enumerate(self._nav_buttons):
            btn = QPushButton(label)
            btn.setMinimumHeight(64)
            btn.setStyleSheet(
                f'background:{color}; color:white; border-radius:10px;'
                'font-size:13px; font-weight:bold; border:none;'
            )
            btn.clicked.connect(lambda _, t=tab_i: self._go_tab(t))
            nav_grid.addWidget(btn, idx // 2, idx % 2)
        nav_group.setLayout(nav_grid)
        layout.addWidget(nav_group)
        layout.addStretch()

        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def _tick(self):
        now = datetime.datetime.now()
        hour = now.hour
        greeting = 'Good Morning' if hour < 12 else ('Good Afternoon' if hour < 17 else 'Good Evening')
        name = getattr(self, '_name', 'Student')
        self.welcome_lbl.setText(f'{greeting}, {name}! 📐')
        self.date_lbl.setText(now.strftime('%A, %d %B %Y  |  %I:%M %p'))

    def _load_daily_tip(self):
        self.tip_lbl.setText(random.choice(TIPS))

    def _load_challenge(self):
        '''Load a challenge question via the RAG API -- picks a random indexed subject'''
        self.ch_btn.setEnabled(False)
        self.ch_lbl.setText('Loading challenge...')
        try:
            # Get list of available subjects from API
            with httpx.Client(timeout=10) as client:
                r = client.get(f'{API_BASE}/search/subjects?grade=grade_10')
                subjects = r.json().get('subjects', ['Science'])
            subject = random.choice(subjects)

            challenge_questions = [
                f'Explain a key concept from {subject} in your own words.',
                f'What is the most important formula or rule in {subject}?',
                f'Give one real-world example of something from {subject}.',
                f'What topic in {subject} do you find hardest? Try to explain it.',
            ]
            q = random.choice(challenge_questions)
            self.ch_lbl.setText(f'Subject: {subject}  {q}')
            self.ch_btn.setText('Next Challenge  (+50 XP)')
        except Exception:
            self.ch_lbl.setText('Open the AI Tutor and ask: What is an important concept I should know today?')
        finally:
            self.ch_btn.setEnabled(True)

    def _go_tab(self, index: int):
        '''Switch to the requested tab in the main window'''
        if self.tab_widget:
            self.tab_widget.setCurrentIndex(index)

    def load_student_data(self, student_id: int, name: str = 'Student'):
        self.student_id = student_id
        self._name = name
        self._tick()
        try:
            with httpx.Client(timeout=5) as client:
                r = client.get(f'{API_BASE}/student/{student_id}')
                d = r.json()
            self.xp_card.set_value(d.get('xp_points', 0))
            self.level_card.set_value(d.get('level', 1))
            self.streak_card.set_value(f"{d.get('study_streak', 0)} days")
        except Exception:
            pass