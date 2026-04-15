# app/ui/dictionary_widget.py  -- NEW FILE 

import nltk
from nltk.corpus import wordnet
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QFrame
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont


class LookupWorker(QThread):
    result_ready = pyqtSignal(str)  # HTML string to display

    def __init__(self, word: str):
        super().__init__()
        self.word = word.strip().lower()

    def run(self):
        synsets = wordnet.synsets(self.word)
        if not synsets:
            self.result_ready.emit(f'<p><b>No results found for "{self.word}"</b></p>')
            return

        html = f'<h2 style="color:#1B3A5C">{self.word}</h2>'

        seen_defs = set()
        for i, syn in enumerate(synsets[:5]):  # Top 5 meanings
            pos_map = {'n': 'Noun', 'v': 'Verb', 'a': 'Adjective', 'r': 'Adverb', 's': 'Adjective Satellite'}
            pos = pos_map.get(syn.pos(), syn.pos())
            definition = syn.definition()
            if definition in seen_defs:
                continue
            seen_defs.add(definition)

            html += f'<p><span style="color:#2471A3;font-weight:bold">[{pos}]</span> {definition}</p>'

            # Examples
            examples = syn.examples()[:2]
            if examples:
                html += '<ul>'
                for ex in examples:
                    html += f'<li><i>"{ex}"</i></li>'
                html += '</ul>'

            # Synonyms from this synset
            syns = [l.name().replace('_', ' ') for l in syn.lemmas() if l.name().lower() != self.word][:4]
            if syns:
                html += f'<p><b>Synonyms:</b> {", ".join(syns)}</p>'

            # Antonyms
            ants = [l.antonyms()[0].name().replace('_', ' ')
                    for l in syn.lemmas() if l.antonyms()][:3]
            if ants:
                html += f'<p><b>Antonyms:</b> {", ".join(ants)}</p>'

            html += '<hr>'

        self.result_ready.emit(html)


class DictionaryWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._ensure_nltk_data()
        self._build_ui()

    def _ensure_nltk_data(self):
        '''Download NLTK wordnet data if not already present (runs once)'''
        try:
            wordnet.synsets('test')  # Will raise if not downloaded
        except LookupError:
            nltk.download('wordnet', quiet=True)
            nltk.download('omw-1.4', quiet=True)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Banner
        banner = QLabel('📐  Dictionary  --  Offline, All Words')
        banner.setFont(QFont('Calibri', 18, QFont.Weight.Bold))
        banner.setStyleSheet('color:#1B3A5C;')
        layout.addWidget(banner)

        # Search bar
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText('Type any English word...')
        self.search_input.setFont(QFont('Calibri', 13))
        self.search_input.returnPressed.connect(self._lookup)
        self.search_btn = QPushButton('Look Up')
        self.search_btn.setFixedWidth(110)
        self.search_btn.clicked.connect(self._lookup)
        search_row.addWidget(self.search_input)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        # Result display
        self.result_area = QTextEdit()
        self.result_area.setReadOnly(True)
        self.result_area.setFont(QFont('Calibri', 12))
        self.result_area.setPlaceholderText('Results will appear here...')
        layout.addWidget(self.result_area)

    def _lookup(self):
        word = self.search_input.text().strip()
        if not word:
            return
        self.search_btn.setEnabled(False)
        self.result_area.setHtml('<i>Looking up...</i>')
        self.worker = LookupWorker(word)
        self.worker.result_ready.connect(self._show_result)
        self.worker.start()

    def _show_result(self, html: str):
        self.result_area.setHtml(html)
        self.search_btn.setEnabled(True)