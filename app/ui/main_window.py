# app/ui/main_window.py  -- Updated with Translation tab
# Now has 7 tabs: Home | AI Tutor | Admin | Textbooks | Dictionary | Notes | Translation

import sys
import os
from PyQt6.QtWidgets import QMainWindow, QTabWidget, QStatusBar, QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from app.ui.chat_widget import ChatWidget
from app.ui.admin_widget import AdminWidget
from app.ui.student_widget import StudentWidget
from app.ui.textbook_widget import TextbookWidget
from app.ui.dictionary_widget import DictionaryWidget
from app.ui.notes_widget import NotesWidget
from app.ui.translation_widget import TranslationWidget  # NEW


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('VIDYA AI  --  Offline Tutor')
        self.setMinimumSize(1100, 750)

        # Load stylesheet
        style_path = os.path.join(os.path.dirname(__file__), 'styles.qss')
        if os.path.exists(style_path):
            with open(style_path, 'r') as f:
                self.setStyleSheet(f.read())

        # Create all widgets
        self.student_tab = StudentWidget()
        self.chat_tab = ChatWidget()
        self.admin_tab = AdminWidget()
        self.textbook_tab = TextbookWidget()
        self.dictionary_tab = DictionaryWidget()
        self.notes_tab = NotesWidget()
        self.translation_tab = TranslationWidget()  # NEW

        # Create tab bar
        self.tabs = QTabWidget()
        self.tabs.addTab(self.student_tab,    '🏠 Home')
        self.tabs.addTab(self.chat_tab,       '💬 AI Tutor')
        self.tabs.addTab(self.admin_tab,      '⚙ Admin')
        self.tabs.addTab(self.textbook_tab,   '📚 Textbooks')
        self.tabs.addTab(self.dictionary_tab, '📖 Dictionary')
        self.tabs.addTab(self.notes_tab,      '📝 My Notes')
        self.tabs.addTab(self.translation_tab, '🌐 Translate')  # NEW

        # Give StudentWidget a reference so nav buttons work
        self.student_tab.set_tab_widget(self.tabs)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage('VIDYA AI ready  |  Fully Offline  |  No Internet Required')

        self.setCentralWidget(self.tabs)