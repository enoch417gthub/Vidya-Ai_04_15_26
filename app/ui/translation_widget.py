# app/ui/translation_widget.py
# Translation tab - translates exported .docx files to Indian languages
# Uses deep-translator (requires internet) or IndicTrans2 (offline if models downloaded)

import os
import threading
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QListWidget, QListWidgetItem, QTextEdit,
    QGroupBox, QProgressBar, QMessageBox, QFileDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from docx import Document as WordDoc
from docx.shared import Pt

# Paths
EXPORTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'exports'))
os.makedirs(EXPORTS_DIR, exist_ok=True)

# Supported languages
LANGUAGES = {
    'hi': 'Hindi (हिन्दी)',
    'bn': 'Bengali (বাংলা)',
    'te': 'Telugu (తెలుగు)',
    'ta': 'Tamil (தமிழ்)',
    'mr': 'Marathi (मराठी)',
    'gu': 'Gujarati (ગુજરાતી)',
    'kn': 'Kannada (ಕನ್ನಡ)',
    'ml': 'Malayalam (മലയാളം)',
    'pa': 'Punjabi (ਪੰਜਾਬੀ)',
    'or': 'Odia (ଓଡ଼ିଆ)',
    'as': 'Assamese (অসমীয়া)',
    'ur': 'Urdu (اردو)',
}


class TranslationWorker(QThread):
    '''Background thread for translation - keeps UI responsive'''
    progress = pyqtSignal(str)      # Status message
    progress_percent = pyqtSignal(int)  # Progress percentage
    finished = pyqtSignal(str)      # Output file path
    error = pyqtSignal(str)         # Error message

    def __init__(self, input_path: str, target_lang: str):
        super().__init__()
        self.input_path = input_path
        self.target_lang = target_lang

    def run(self):
        try:
            self.progress.emit(f'Loading document: {os.path.basename(self.input_path)}...')

            # Load the Word document
            doc = WordDoc(self.input_path)
            paragraphs = []
            for para in doc.paragraphs:
                # Handle None values - convert to empty string
                para_text = para.text if para.text is not None else ''
                if para_text.strip():
                    paragraphs.append(para_text.strip())

            if not paragraphs:
                self.error.emit('No text found in the document.')
                return

            self.progress.emit(f'Translating {len(paragraphs)} paragraphs to {LANGUAGES.get(self.target_lang, self.target_lang)}...')

            # Try to use deep-translator (online)
            translated_paragraphs = []
            try:
                from deep_translator import GoogleTranslator
                translator = GoogleTranslator(source='en', target=self.target_lang)

                total = len(paragraphs)
                for i, para in enumerate(paragraphs):
                    if para and para.strip():
                        try:
                            translated = translator.translate(para)
                            if translated is None:
                                translated = para  # Fallback to original if translation fails
                            translated_paragraphs.append(translated)
                        except Exception as e:
                            self.progress.emit(f'Translation error for paragraph {i+1}: {str(e)[:50]}')
                            translated_paragraphs.append(para)  # Keep original on error
                    else:
                        translated_paragraphs.append('')
                    self.progress_percent.emit(int((i + 1) / total * 100))

            except ImportError:
                self.error.emit('deep-translator not installed.\nRun: pip install deep-translator')
                return
            except Exception as e:
                self.error.emit(f'Translation failed: {str(e)}\n\nCheck your internet connection.')
                return

            # Create output document
            self.progress.emit('Creating translated document...')

            output_filename = os.path.basename(self.input_path).replace('.docx', f'_{self.target_lang}.docx')
            output_path = os.path.join(EXPORTS_DIR, output_filename)

            new_doc = WordDoc()
            for original, translated in zip(paragraphs, translated_paragraphs):
                # Handle None values
                text_to_add = translated if translated is not None else (original if original else '')
                if text_to_add.strip():
                    p = new_doc.add_paragraph(text_to_add.strip())
                    for run in p.runs:
                        run.font.size = Pt(12)
                new_doc.add_paragraph()  # Spacer

            # Add footer with translation info
            footer = new_doc.add_paragraph()
            footer_run = footer.add_run(f'Translated from English to {LANGUAGES.get(self.target_lang, self.target_lang)} by VIDYA AI on {datetime.now().strftime("%d %b %Y, %H:%M")}')
            footer_run.font.size = Pt(9)

            new_doc.save(output_path)

            self.finished.emit(output_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error.emit(f'Unexpected error: {str(e)}')


class TranslationWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._build_ui()
        self._refresh_file_list()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        # Header
        header = QLabel('🌐 Document Translation')
        header.setFont(QFont('Calibri', 20, QFont.Weight.Bold))
        header.setStyleSheet('color: #1B3A5C;')
        layout.addWidget(header)

        # Description
        desc = QLabel('Translate exported Word documents (.docx) from English to Indian languages.')
        desc.setWordWrap(True)
        desc.setStyleSheet('color: #5D6D7E; font-size: 12px;')
        layout.addWidget(desc)

        # Main content area (split: file list on left, controls on right)
        content = QHBoxLayout()

        # Left panel - File list
        left_panel = QGroupBox('📄 Documents to Translate')
        left_layout = QVBoxLayout(left_panel)

        self.file_list = QListWidget()
        self.file_list.setMinimumWidth(300)
        self.file_list.itemClicked.connect(self._on_file_selected)
        left_layout.addWidget(self.file_list)

        refresh_btn = QPushButton('🔄 Refresh List')
        refresh_btn.clicked.connect(self._refresh_file_list)
        left_layout.addWidget(refresh_btn)

        content.addWidget(left_panel, 1)

        # Right panel - Translation controls
        right_panel = QGroupBox('⚙ Translation Settings')
        right_layout = QVBoxLayout(right_panel)

        # Language selector
        lang_layout = QHBoxLayout()
        lang_layout.addWidget(QLabel('Target Language:'))
        self.lang_combo = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang_combo.addItem(f'{name}', code)
        lang_layout.addWidget(self.lang_combo)
        lang_layout.addStretch()
        right_layout.addLayout(lang_layout)

        # Selected file display
        right_layout.addWidget(QLabel('Selected File:'))
        self.selected_file_label = QLabel('No file selected')
        self.selected_file_label.setWordWrap(True)
        self.selected_file_label.setStyleSheet('color: #2471A3; font-weight: bold; padding: 8px; background: #EBF5FB; border-radius: 6px;')
        right_layout.addWidget(self.selected_file_label)

        # Preview area
        right_layout.addWidget(QLabel('Preview (first 500 chars):'))
        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMaximumHeight(200)
        self.preview_text.setPlaceholderText('Select a document to see preview...')
        right_layout.addWidget(self.preview_text)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        right_layout.addWidget(self.progress_bar)

        # Status label
        self.status_label = QLabel('')
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet('color: #7F8C8D; font-size: 11px;')
        right_layout.addWidget(self.status_label)

        # Translate button
        self.translate_btn = QPushButton('🌐 Translate Document')
        self.translate_btn.setEnabled(False)
        self.translate_btn.setStyleSheet('background: #1A7A40; font-size: 14px; padding: 10px;')
        self.translate_btn.clicked.connect(self._translate_document)
        right_layout.addWidget(self.translate_btn)

        right_layout.addStretch()
        content.addWidget(right_panel, 1)

        layout.addLayout(content)

        # Info note
        info = QLabel('ℹ Note: Translation requires an active internet connection. The translated file will be saved in the exports/ folder.')
        info.setWordWrap(True)
        info.setStyleSheet('color: #7F8C8D; font-size: 11px; background: #F9E79F; padding: 8px; border-radius: 6px;')
        layout.addWidget(info)

        self.current_file_path = None

    def _refresh_file_list(self):
        """Scan the exports folder for .docx files"""
        self.file_list.clear()
        if not os.path.exists(EXPORTS_DIR):
            return

        docx_files = [f for f in os.listdir(EXPORTS_DIR) if f.endswith('.docx') and not any(lang in f for lang in LANGUAGES.keys())]
        # Sort by modification time (newest first)
        docx_files.sort(key=lambda f: os.path.getmtime(os.path.join(EXPORTS_DIR, f)), reverse=True)

        for filename in docx_files:
            item = QListWidgetItem('📄 ' + filename)
            item.setData(Qt.ItemDataRole.UserRole, os.path.join(EXPORTS_DIR, filename))
            self.file_list.addItem(item)

        if not docx_files:
            self.file_list.addItem(QListWidgetItem('No .docx files found in exports/ folder'))

    def _on_file_selected(self, item: QListWidgetItem):
        """Handle file selection"""
        self.current_file_path = item.data(Qt.ItemDataRole.UserRole)
        if not self.current_file_path or not os.path.exists(self.current_file_path):
            return

        filename = os.path.basename(self.current_file_path)
        self.selected_file_label.setText(filename)

        # Show preview
        try:
            doc = WordDoc(self.current_file_path)
            preview_text = []
            for para in doc.paragraphs[:5]:  # First 5 paragraphs
                para_text = para.text if para.text is not None else ''
                if para_text.strip():
                    preview_text.append(para_text.strip()[:200])
            preview = '\n\n'.join(preview_text)
            if len(preview) > 500:
                preview = preview[:500] + '...'
            self.preview_text.setPlainText(preview or '(No text preview available)')
        except Exception as e:
            self.preview_text.setPlainText(f'Error reading document: {e}')

        self.translate_btn.setEnabled(True)

    def _translate_document(self):
        """Start translation in background thread"""
        if not self.current_file_path:
            return

        target_lang = self.lang_combo.currentData()
        target_lang_name = self.lang_combo.currentText()

        # Confirm with user
        reply = QMessageBox.question(
            self, 'Confirm Translation',
            f'Translate "{os.path.basename(self.current_file_path)}"\n'
            f'From English to {target_lang_name}?\n\n'
            f'This may take a few moments depending on document size.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        # Disable UI during translation
        self.translate_btn.setEnabled(False)
        self.file_list.setEnabled(False)
        self.lang_combo.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText('Translating...')

        # Start worker thread
        self.worker = TranslationWorker(self.current_file_path, target_lang)
        self.worker.progress.connect(self._on_translation_progress)
        self.worker.progress_percent.connect(self.progress_bar.setValue)
        self.worker.finished.connect(self._on_translation_finished)
        self.worker.error.connect(self._on_translation_error)
        self.worker.start()

    def _on_translation_progress(self, message: str):
        self.status_label.setText(message)

    def _on_translation_finished(self, output_path: str):
        self.progress_bar.setVisible(False)
        self.translate_btn.setEnabled(True)
        self.file_list.setEnabled(True)
        self.lang_combo.setEnabled(True)
        self.status_label.setText(f'✅ Translation complete! Saved to: {os.path.basename(output_path)}')

        QMessageBox.information(
            self, 'Translation Complete',
            f'Translated document saved to:\n{output_path}'
        )

        self._refresh_file_list()  # Refresh to show the new translated file

    def _on_translation_error(self, error_msg: str):
        self.progress_bar.setVisible(False)
        self.translate_btn.setEnabled(True)
        self.file_list.setEnabled(True)
        self.lang_combo.setEnabled(True)
        self.status_label.setText(f'❌ Translation failed')

        QMessageBox.critical(self, 'Translation Error', error_msg)