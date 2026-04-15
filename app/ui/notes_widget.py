# app/ui/notes_widget.py
# Personal notes widget with save/load/delete and PDF export (fixed font size)

import os
import json
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QSplitter, QMessageBox, QFileDialog
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from docx import Document as WordDoc
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

# Simple JSON-file based note storage (no backend needed)
NOTES_FILE = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', 'database', 'notes.json'
))


def load_all_notes() -> dict:
    '''Load notes from JSON file -- {title: {content, created, updated}}'''
    if os.path.exists(NOTES_FILE):
        with open(NOTES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_all_notes(notes: dict):
    os.makedirs(os.path.dirname(NOTES_FILE), exist_ok=True)
    with open(NOTES_FILE, 'w', encoding='utf-8') as f:
        json.dump(notes, f, indent=2, ensure_ascii=False)


class NotesWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._notes = load_all_notes()
        self._current_title = None
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # Splitter: note list on left, editor on right
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # -- Left: note list --
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel('📝 My Notes:'))
        self.note_list = QListWidget()
        self.note_list.itemClicked.connect(self._load_note)
        ll.addWidget(self.note_list)
        new_btn = QPushButton('+ New Note')
        new_btn.clicked.connect(self._new_note)
        ll.addWidget(new_btn)
        splitter.addWidget(left)

        # -- Right: editor --
        right = QWidget()
        rl = QVBoxLayout(right)

        title_row = QHBoxLayout()
        title_row.addWidget(QLabel('Title:'))
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText('Note title...')
        title_row.addWidget(self.title_input)
        rl.addLayout(title_row)

        self.editor = QTextEdit()
        self.editor.setFont(QFont('Calibri', 12))
        self.editor.setPlaceholderText('Write your notes here...')
        rl.addWidget(self.editor)

        btn_row = QHBoxLayout()
        save_btn = QPushButton('💾 Save')
        pdf_btn = QPushButton('📄 Export as PDF')
        txt_btn = QPushButton('📥 Download .txt')
        delete_btn = QPushButton('🗑 Delete Note')
        delete_btn.setStyleSheet('color:#E74C3C;')

        save_btn.clicked.connect(self._save_note)
        pdf_btn.clicked.connect(self._export_pdf)
        txt_btn.clicked.connect(self._download_txt)
        delete_btn.clicked.connect(self._delete_note)

        for b in [save_btn, pdf_btn, txt_btn, delete_btn]:
            btn_row.addWidget(b)
        rl.addLayout(btn_row)

        self.status_lbl = QLabel('')
        self.status_lbl.setStyleSheet('color:#7F8C8D; font-size:11px;')
        rl.addWidget(self.status_lbl)

        splitter.addWidget(right)
        splitter.setSizes([200, 800])
        layout.addWidget(splitter)

    def _refresh_list(self):
        self.note_list.clear()
        for title in sorted(self._notes.keys()):
            self.note_list.addItem(QListWidgetItem('📝 ' + title))

    def _new_note(self):
        self._current_title = None
        self.title_input.clear()
        self.editor.clear()
        self.title_input.setFocus()

    def _load_note(self, item: QListWidgetItem):
        title = item.text().lstrip('📝 ')
        self._current_title = title
        note = self._notes.get(title, {})
        self.title_input.setText(title)
        self.editor.setPlainText(note.get('content', ''))

    def _save_note(self):
        title = self.title_input.text().strip()
        content = self.editor.toPlainText()
        if not title:
            QMessageBox.warning(self, 'No Title', 'Please enter a title.')
            return
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        if title not in self._notes:
            self._notes[title] = {'content': content, 'created': now, 'updated': now}
        else:
            self._notes[title]['content'] = content
            self._notes[title]['updated'] = now
        save_all_notes(self._notes)
        self._current_title = title
        self._refresh_list()
        self.status_lbl.setText(f'✅ Saved: {title}')

    def _export_pdf(self):
        '''Export the current note as a properly formatted PDF using reportlab'''
        title = self.title_input.text().strip()
        content = self.editor.toPlainText()

        if not title and not content:
            QMessageBox.warning(self, 'Empty Note', 'Nothing to export.')
            return

        if not title:
            title = 'Untitled Note'

        # Ask user where to save the PDF
        default_filename = f"{title.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        filepath, _ = QFileDialog.getSaveFileName(
            self, 'Save PDF as', default_filename, 'PDF Files (*.pdf)'
        )
        if not filepath:
            return

        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
            from reportlab.lib.enums import TA_CENTER, TA_LEFT
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.lib.fonts import addMapping

            # Register a Unicode-friendly font (use Calibri if available, fallback to Helvetica)
            try:
                pdfmetrics.registerFont(TTFont('Calibri', 'calibri.ttf'))
                font_name = 'Calibri'
            except:
                font_name = 'Helvetica'

            # Create PDF document
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                   leftMargin=0.8*inch, rightMargin=0.8*inch,
                                   topMargin=0.8*inch, bottomMargin=0.8*inch)

            styles = getSampleStyleSheet()

            # Custom title style (large, bold, centered)
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontName=font_name,
                fontSize=22,
                textColor='#1B3A5C',
                alignment=TA_CENTER,
                spaceAfter=20,
                spaceBefore=10
            )

            # Custom heading style for date
            date_style = ParagraphStyle(
                'DateStyle',
                parent=styles['Normal'],
                fontName=font_name,
                fontSize=10,
                textColor='#7F8C8D',
                alignment=TA_CENTER,
                spaceAfter=20
            )

            # Custom body style (large readable text - 14pt)
            body_style = ParagraphStyle(
                'CustomBody',
                parent=styles['Normal'],
                fontName=font_name,
                fontSize=14,
                leading=20,  # Line spacing
                alignment=TA_LEFT,
                spaceAfter=12
            )

            story = []

            # Add title
            story.append(Paragraph(title, title_style))

            # Add date
            now_str = datetime.now().strftime('%d %b %Y, %H:%M')
            story.append(Paragraph(f'Generated on {now_str} by VIDYA AI', date_style))

            story.append(Spacer(1, 0.2*inch))

            # Add content (split by paragraphs)
            paragraphs = content.split('\n')
            for para in paragraphs:
                if para.strip():
                    # Escape HTML special characters for reportlab
                    safe_para = para.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                    story.append(Paragraph(safe_para, body_style))
                else:
                    story.append(Spacer(1, 0.1*inch))

            # Build PDF
            doc.build(story)

            self.status_lbl.setText(f'✅ PDF saved: {os.path.basename(filepath)}')
            QMessageBox.information(self, 'Export Complete', f'PDF saved to:\n{filepath}')

        except ImportError:
            # Fallback: Save as DOCX instead (reportlab not installed)
            QMessageBox.warning(
                self, 'ReportLab Not Installed',
                'reportlab library is not installed. Saving as DOCX instead.\n'
                'Run: pip install reportlab\n\n'
                'Saving as DOCX...'
            )
            self._export_docx_fallback(title, content, filepath.replace('.pdf', '.docx'))

        except Exception as e:
            QMessageBox.critical(self, 'Export Error', f'Failed to create PDF:\n{str(e)}')

    def _export_docx_fallback(self, title: str, content: str, filepath: str):
        '''Fallback: Export as DOCX if PDF fails'''
        doc = WordDoc()

        # Title
        title_para = doc.add_heading(title, level=0)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Date
        date_para = doc.add_paragraph()
        date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        date_run = date_para.add_run(f'Generated on {datetime.now().strftime("%d %b %Y, %H:%M")} by VIDYA AI')
        date_run.font.size = Pt(10)
        date_run.font.color.rgb = RGBColor(0x7F, 0x8C, 0x8D)

        doc.add_paragraph()

        # Content (large readable font - 16pt)
        paragraphs = content.split('\n')
        for para in paragraphs:
            if para.strip():
                p = doc.add_paragraph(para.strip())
                for run in p.runs:
                    run.font.size = Pt(16)
            else:
                doc.add_paragraph()

        # Footer
        doc.add_paragraph()
        footer = doc.add_paragraph('-- Generated offline by VIDYA AI --')
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in footer.runs:
            run.font.size = Pt(9)

        doc.save(filepath)
        self.status_lbl.setText(f'✅ DOCX saved: {os.path.basename(filepath)}')
        QMessageBox.information(self, 'Export Complete', f'DOCX saved to:\n{filepath}')

    def _download_txt(self):
        title = self.title_input.text().strip() or 'note'
        content = self.editor.toPlainText()
        default_filename = f"{title.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        path, _ = QFileDialog.getSaveFileName(self, 'Save Text', default_filename, 'Text Files (*.txt)')
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(f"Title: {title}\n")
                f.write(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
                f.write(f"{'='*50}\n\n")
                f.write(content)
            self.status_lbl.setText(f'✅ Saved: {path}')

    def _delete_note(self):
        title = self._current_title or self.title_input.text().strip()
        if not title or title not in self._notes:
            return
        reply = QMessageBox.question(self, 'Delete', f'Delete note: "{title}"?',
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            del self._notes[title]
            save_all_notes(self._notes)
            self._refresh_list()
            self._new_note()
            self.status_lbl.setText(f'🗑 Deleted: {title}')