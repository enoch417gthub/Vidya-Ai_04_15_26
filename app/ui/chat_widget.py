# app/ui/chat_widget.py
# ============================================================
# The main AI chat interface widget
# Sends questions to the FastAPI backend, displays streamed answers
# ============================================================
import os
import httpx
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit,
    QPushButton, QComboBox, QLabel, QSplitter, QMessageBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QTextCursor
from docx import Document as WordDoc
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

API_BASE = 'http://127.0.0.1:8000/api'
KNOWLEDGE_BASE = os.path.join(os.path.dirname(__file__), '..', '..', 'knowledge_base')


class AskWorker(QThread):
    '''
    Background thread for API calls — keeps UI responsive.
    Never make network/blocking calls on the main Qt thread.
    '''
    answer_ready = pyqtSignal(dict)  # Emitted when full answer arrives
    error_occurred = pyqtSignal(str)  # Emitted on error

    def __init__(self, question, grade, subject, part=None):
        super().__init__()
        self.question = question
        self.grade = grade
        self.subject = subject
        self.part = part

    def run(self):
        '''Runs in background thread — calls the FastAPI /chat/ask endpoint'''
        try:
            with httpx.Client(timeout=300.0) as client:
                response = client.post(
                    f'{API_BASE}/chat/ask',
                    json={
                        'question': self.question,
                        'grade': self.grade,
                        'subject': self.subject,
                        'part': self.part
                    }
                )
                data = response.json()
                self.answer_ready.emit(data)
        except Exception as e:
            self.error_occurred.emit(str(e))


class ChatWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._thinking_pos = None
        self._model_loaded = False
        self._build_ui()

    def _get_grades(self) -> list:
        '''Scan knowledge_base/ and return folder names (grade_01 etc.)'''
        kb = os.path.abspath(KNOWLEDGE_BASE)
        if not os.path.isdir(kb):
            return ['grade_10']
        return sorted([d for d in os.listdir(kb) if os.path.isdir(os.path.join(kb, d))])

    def _get_subjects(self, grade: str) -> list:
        '''Return all subject folders under knowledge_base/<grade>/'''
        path = os.path.abspath(os.path.join(KNOWLEDGE_BASE, grade))
        if not os.path.isdir(path):
            return []
        subjects = []
        for entry in sorted(os.listdir(path)):
            if os.path.isdir(os.path.join(path, entry)):
                subjects.append(entry)
        return subjects

    def _on_grade_changed(self, grade: str):
        '''When grade changes, repopulate the subject dropdown'''
        self.subject_combo.blockSignals(True)
        self.subject_combo.clear()
        subjects = self._get_subjects(grade)
        if subjects:
            self.subject_combo.addItems(subjects)
        else:
            self.subject_combo.addItem('(no subjects indexed yet)')
        self.subject_combo.blockSignals(False)
        self.part_label.hide()
        self.part_combo.hide()

    def _on_subject_changed(self, subject: str):
        '''When subject changes, check for sub-folders (parts) and show/hide part dropdown'''
        grade = self.grade_combo.currentText()
        path = os.path.abspath(os.path.join(KNOWLEDGE_BASE, grade, subject))

        sub_parts = []
        if os.path.isdir(path):
            sub_parts = [d for d in os.listdir(path)
                        if os.path.isdir(os.path.join(path, d))]

        if sub_parts:
            self.part_combo.blockSignals(True)
            self.part_combo.clear()
            self.part_combo.addItems(sorted(sub_parts))
            self.part_label.show()
            self.part_combo.show()
            self.part_combo.blockSignals(False)
        else:
            self.part_label.hide()
            self.part_combo.hide()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # --- Top bar: grade + subject + part selectors ---
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel('Grade:'))
        self.grade_combo = QComboBox()
        self.grade_combo.addItems(self._get_grades())
        self.grade_combo.currentTextChanged.connect(self._on_grade_changed)
        top_bar.addWidget(self.grade_combo)

        top_bar.addWidget(QLabel('Subject:'))
        self.subject_combo = QComboBox()
        self.subject_combo.currentTextChanged.connect(self._on_subject_changed)
        top_bar.addWidget(self.subject_combo)

        self.part_label = QLabel('Part:')
        self.part_combo = QComboBox()
        self.part_label.hide()
        self.part_combo.hide()
        top_bar.addWidget(self.part_label)
        top_bar.addWidget(self.part_combo)

        self._on_grade_changed(self.grade_combo.currentText())

        top_bar.addStretch()
        layout.addLayout(top_bar)

        # --- Main splitter: chat + citations panel ---
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setFont(QFont('Segoe UI', 11))
        splitter.addWidget(self.chat_display)

        self.citations_panel = QTextEdit()
        self.citations_panel.setReadOnly(True)
        self.citations_panel.setMaximumWidth(280)
        self.citations_panel.setPlaceholderText('Source citations will appear here...')
        splitter.addWidget(self.citations_panel)
        splitter.setSizes([700, 280])
        layout.addWidget(splitter)

        # --- Bottom bar: input + buttons ---
        bottom = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText('Ask your question here...')
        self.input_field.returnPressed.connect(self.send_question)
        bottom.addWidget(self.input_field)

        self.save_chat_btn = QPushButton('Save Chat to Word')
        self.save_chat_btn.clicked.connect(self._save_chat_to_word)
        bottom.addWidget(self.save_chat_btn)

        self.clear_chat_btn = QPushButton('Clear Chat')
        self.clear_chat_btn.clicked.connect(self._clear_chat)
        bottom.addWidget(self.clear_chat_btn)

        self.send_btn = QPushButton('Ask AI')
        self.send_btn.clicked.connect(self.send_question)
        self.send_btn.setFixedWidth(100)
        bottom.addWidget(self.send_btn)

        layout.addLayout(bottom)

    def _add_thinking_message(self):
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.chat_display.setTextCursor(cursor)
        self.chat_display.append('<i style="color:#888">VIDYA AI is thinking...</i>')
        self._thinking_pos = self.chat_display.document().characterCount() - 1

    def _remove_thinking_message(self):
        if self._thinking_pos is not None:
            cursor = self.chat_display.textCursor()
            cursor.setPosition(self._thinking_pos - 1)
            cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            self._thinking_pos = None

    def _clear_chat(self):
        self.chat_display.clear()
        self.citations_panel.clear()
        self._thinking_pos = None

    def _save_chat_to_word(self):
        doc = WordDoc()

        grade = self.grade_combo.currentText()
        subject = self.subject_combo.currentText()
        part = self.part_combo.currentText() if self.part_combo.isVisible() else ''
        title_text = f'VIDYA AI Chat Summary - {subject}'
        if part:
            title_text += f' - {part.replace("_", " ")}'
        title = doc.add_heading(title_text, level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        sub = doc.add_heading(f'{grade} | {datetime.now().strftime("%d %b %Y, %H:%M")}', level=1)
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_paragraph()

        full_text = self.chat_display.toPlainText()
        lines = full_text.split('\n')

        current_role = None
        current_text = []

        for line in lines:
            if line.startswith('You:'):
                if current_role and current_text:
                    self._add_message_to_doc(doc, current_role, '\n'.join(current_text))
                current_role = 'You'
                current_text = [line[4:].strip()]
            elif line.startswith('VIDYA AI:'):
                if current_role and current_text:
                    self._add_message_to_doc(doc, current_role, '\n'.join(current_text))
                current_role = 'VIDYA AI'
                current_text = [line[10:].strip()]
            elif line.strip() and current_role:
                current_text.append(line.strip())
            elif line.strip() == '' and current_role and current_text:
                current_text.append('')

        if current_role and current_text:
            self._add_message_to_doc(doc, current_role, '\n'.join(current_text))

        doc.add_paragraph()
        footer = doc.add_paragraph('-- Generated offline by VIDYA AI --')
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.runs[0].font.size = Pt(9)
        footer.runs[0].font.color.rgb = RGBColor(0x71, 0x8E, 0xA4)

        exports_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'exports')
        os.makedirs(exports_dir, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'chat_{grade}_{subject}_{timestamp}.docx'
        filepath = os.path.join(exports_dir, filename)

        doc.save(filepath)
        QMessageBox.information(self, 'Chat Saved', f'Chat saved to:\n{filepath}')

    def _add_message_to_doc(self, doc, role: str, text: str):
        p = doc.add_paragraph()
        if role == 'You':
            run = p.add_run('You: ')
            run.bold = True
            run.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)
            run.font.size = Pt(12)
            p.add_run(text)
        else:
            run = p.add_run('VIDYA AI: ')
            run.bold = True
            run.font.color.rgb = RGBColor(0x1A, 0x7A, 0x40)
            run.font.size = Pt(12)
            p.add_run(text)
        p.paragraph_format.space_after = Pt(12)
        doc.add_paragraph('_' * 60)

    def send_question(self):
        question = self.input_field.text().strip()
        if not question:
            return

        grade = self.grade_combo.currentText()
        subject = self.subject_combo.currentText()
        part = self.part_combo.currentText() if self.part_combo.isVisible() else None

        self.chat_display.append(f'<b style="color:#1B3A5C">You:</b> {question}<br>')
        self.input_field.clear()
        self.send_btn.setEnabled(False)
        self.save_chat_btn.setEnabled(False)
        self._add_thinking_message()

        self.worker = AskWorker(question, grade, subject, part)
        self.worker.answer_ready.connect(self._on_answer)
        self.worker.error_occurred.connect(self._on_error)
        self.worker.start()

    def _on_answer(self, data: dict):
        '''Called when AI answer arrives — update chat display'''
        self._remove_thinking_message()

        answer = data.get('answer', 'No answer received.')

        print(f"DEBUG: Received answer: {answer[:100]}..." if len(answer) > 100 else f"DEBUG: Received answer: {answer}")

        if not answer or answer == 'No answer received.':
            answer = "I couldn't generate a proper response. Please check if the knowledge base has content for this subject."

        self.chat_display.append(f'<b style="color:#1A7A40">VIDYA AI:</b><br>{answer}<br><hr>')

        sources = data.get('sources', [])
        if sources:
            citation_html = '<b>📚 Sources Used:</b><br>'
            for s in sources[:5]:
                citation_html += f'<br><b>{s["source"]}</b> (p.{s["page"]})<br>'
                citation_html += f'<small><i>{s["excerpt"][:100]}...</i></small><br>'
            self.citations_panel.setHtml(citation_html)
        else:
            self.citations_panel.setHtml('<i>No source citations available.</i>')

        self.send_btn.setEnabled(True)
        self.save_chat_btn.setEnabled(True)
        self._model_loaded = True

    def _on_error(self, error_msg: str):
        self._remove_thinking_message()
        error_display = f'<span style="color:red">❌ Error: {error_msg}</span><br><br><span style="color:gray">Please check that the backend is running and documents are uploaded.</span>'
        self.chat_display.append(error_display)
        self.send_btn.setEnabled(True)
        self.save_chat_btn.setEnabled(True)