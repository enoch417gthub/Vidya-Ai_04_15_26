# app/ui/textbook_widget.py
# Textbook Viewer: browse grade -> subject -> part -> PDF -> view pages
# FIXED: PDF now fills the entire available width

import os
import fitz  # PyMuPDF
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QScrollArea, QListWidget, QListWidgetItem,
    QSplitter, QFrame, QSlider, QDialog, QVBoxLayout as QVBoxLayoutDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer
from PyQt6.QtGui import QPixmap, QImage, QFont, QKeySequence

# Reuse the same knowledge_base path logic
KB_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'knowledge_base'))


class PDFRenderWorker(QThread):
    '''Renders PDF pages to QPixmap in background -- prevents UI freeze'''
    page_ready = pyqtSignal(int, QPixmap)  # (page_num, pixmap)
    done = pyqtSignal(int)                 # total pages

    def __init__(self, pdf_path: str, target_width: int = 800, dpi: int = 130):
        super().__init__()
        self.pdf_path = pdf_path
        self.target_width = target_width
        self.dpi = dpi

    def run(self):
        try:
            doc = fitz.open(self.pdf_path)
            total = len(doc)
            for i, page in enumerate(doc):
                # Calculate scale factor to match target width
                page_rect = page.rect
                original_width = page_rect.width
                scale = self.target_width / original_width
                mat = fitz.Matrix(scale, scale)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                qimg = QImage(pix.samples, pix.width, pix.height,
                              pix.stride, QImage.Format.Format_RGB888)
                self.page_ready.emit(i, QPixmap.fromImage(qimg))
            self.done.emit(total)
            doc.close()
        except Exception as e:
            print(f"PDF render error: {e}")
            self.done.emit(0)


class FullScreenPDFDialog(QDialog):
    '''Full-screen dialog for PDF viewing with zoom and navigation'''
    def __init__(self, pdf_path: str, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.current_page = 0
        self.total_pages = 0
        self.zoom = 1.0
        self.pixmaps = []
        self._build_ui()
        self._load_pdf()

    def _build_ui(self):
        self.setWindowTitle(f"PDF Viewer - {os.path.basename(self.pdf_path)}")
        self.setWindowState(Qt.WindowState.WindowMaximized)

        layout = QVBoxLayoutDialog(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(8, 8, 8, 8)

        # Zoom controls
        self.zoom_label = QLabel("Zoom:")
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(150)
        self.zoom_slider.valueChanged.connect(self._on_zoom_changed)

        self.zoom_value_label = QLabel("100%")
        self.zoom_value_label.setFixedWidth(45)

        toolbar.addWidget(self.zoom_label)
        toolbar.addWidget(self.zoom_slider)
        toolbar.addWidget(self.zoom_value_label)
        toolbar.addStretch()

        # Page navigation
        self.page_label = QLabel("Page: -- / --")
        toolbar.addWidget(self.page_label)

        self.prev_btn = QPushButton("◀ Previous")
        self.prev_btn.clicked.connect(self._prev_page)
        self.next_btn = QPushButton("Next ▶")
        self.next_btn.clicked.connect(self._next_page)
        toolbar.addWidget(self.prev_btn)
        toolbar.addWidget(self.next_btn)

        # Close button
        close_btn = QPushButton("Close (Esc)")
        close_btn.clicked.connect(self.close)
        toolbar.addWidget(close_btn)

        layout.addLayout(toolbar)

        # Scroll area for PDF pages
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("background: #2C2C2C; border: none;")
        self.page_container = QWidget()
        self.page_layout = QVBoxLayoutDialog(self.page_container)
        self.page_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.page_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll.setWidget(self.page_container)
        layout.addWidget(self.scroll)

        self.setStyleSheet("""
            QDialog { background: #2C2C2C; }
            QPushButton { padding: 6px 12px; background: #3A86FF; }
            QPushButton:hover { background: #1A5276; }
            QLabel { color: white; }
            QScrollArea { border: none; }
        """)

    def _load_pdf(self):
        # Get target width from scroll area
        target_width = self.scroll.viewport().width() - 40
        if target_width < 400:
            target_width = 800
        self.worker = PDFRenderWorker(self.pdf_path, target_width=target_width)
        self.worker.page_ready.connect(self._add_page)
        self.worker.done.connect(self._on_load_done)
        self.worker.start()

    def _add_page(self, page_num: int, pixmap: QPixmap):
        self.pixmaps.append(pixmap)
        self.total_pages += 1
        self._display_current_page()

    def _on_load_done(self, total: int):
        self.total_pages = total
        self._update_page_label()

    def _display_current_page(self):
        # Clear container
        while self.page_layout.count():
            child = self.page_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if self.current_page < len(self.pixmaps):
            pixmap = self.pixmaps[self.current_page]
            # Scale with zoom
            scaled = pixmap.scaledToWidth(int(pixmap.width() * self.zoom),
                                          Qt.TransformationMode.SmoothTransformation)
            lbl = QLabel()
            lbl.setPixmap(scaled)
            lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            lbl.setStyleSheet("margin: 10px; background: white;")
            self.page_layout.addWidget(lbl)
        self._update_page_label()

    def _on_zoom_changed(self, value: int):
        self.zoom = value / 100.0
        self.zoom_value_label.setText(f"{value}%")
        self._display_current_page()

    def _prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self._display_current_page()

    def _next_page(self):
        if self.current_page < self.total_pages - 1:
            self.current_page += 1
            self._display_current_page()

    def _update_page_label(self):
        if self.total_pages > 0:
            self.page_label.setText(f"Page: {self.current_page + 1} / {self.total_pages}")
        self.prev_btn.setEnabled(self.current_page > 0)
        self.next_btn.setEnabled(self.current_page < self.total_pages - 1)

    def resizeEvent(self, event):
        """Re-render when window is resized"""
        super().resizeEvent(event)
        if hasattr(self, 'worker') and self.worker.isRunning():
            return
        # Reload PDF with new width
        if hasattr(self, 'pdf_path') and self.pdf_path:
            target_width = self.scroll.viewport().width() - 40
            if target_width > 400:
                self.worker = PDFRenderWorker(self.pdf_path, target_width=target_width)
                self.worker.page_ready.connect(self._add_page)
                self.worker.done.connect(self._on_load_done)
                self.worker.start()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() == Qt.Key.Key_Left:
            self._prev_page()
        elif event.key() == Qt.Key.Key_Right:
            self._next_page()
        else:
            super().keyPressEvent(event)


class TextbookWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.sidebar_visible = True
        self.current_pdf_path = None
        self.current_pixmaps = []
        self.zoom = 1.0
        self._build_ui()
        self._resize_timer = QTimer()
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._on_resize_finished)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # --- Top selector bar ---
        top = QHBoxLayout()
        top.setContentsMargins(8, 8, 8, 8)

        # Toggle sidebar button
        self.toggle_btn = QPushButton("◀ Hide Files")
        self.toggle_btn.setFixedWidth(100)
        self.toggle_btn.clicked.connect(self._toggle_sidebar)
        top.addWidget(self.toggle_btn)

        top.addWidget(QLabel("Grade:"))
        self.grade_cb = QComboBox()
        self.grade_cb.addItems(self._list_dir(KB_ROOT))
        self.grade_cb.currentTextChanged.connect(self._on_grade)
        top.addWidget(self.grade_cb)

        top.addWidget(QLabel("Subject:"))
        self.subj_cb = QComboBox()
        self.subj_cb.currentTextChanged.connect(self._on_subject)
        top.addWidget(self.subj_cb)

        self.part_lbl = QLabel("Part:")
        self.part_cb = QComboBox()
        self.part_cb.currentTextChanged.connect(self._on_part)
        self.part_lbl.hide()
        self.part_cb.hide()
        top.addWidget(self.part_lbl)
        top.addWidget(self.part_cb)

        top.addStretch()
        layout.addLayout(top)

        # --- Main splitter: file list on left, PDF pages on right ---
        self.splitter = QSplitter(Qt.Orientation.Horizontal)

        # File list panel (left)
        self.file_panel = QWidget()
        file_layout = QVBoxLayout(self.file_panel)
        file_layout.setContentsMargins(4, 4, 4, 4)
        file_layout.addWidget(QLabel("📄 PDF Files:"))
        self.file_list = QListWidget()
        self.file_list.setMaximumWidth(280)
        self.file_list.setMinimumWidth(200)
        self.file_list.itemClicked.connect(self._on_file_selected)
        file_layout.addWidget(self.file_list)
        self.splitter.addWidget(self.file_panel)

        # Right panel: PDF viewer + zoom controls
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # Zoom toolbar
        zoom_toolbar = QHBoxLayout()
        zoom_toolbar.setContentsMargins(8, 8, 8, 8)
        zoom_toolbar.addWidget(QLabel("Zoom:"))

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(150)
        self.zoom_slider.valueChanged.connect(self._on_zoom_changed)
        zoom_toolbar.addWidget(self.zoom_slider)

        self.zoom_label = QLabel("100%")
        zoom_toolbar.addWidget(self.zoom_label)

        zoom_toolbar.addStretch()

        # Page counter
        self.page_counter = QLabel("Page: -- / --")
        zoom_toolbar.addWidget(self.page_counter)

        # Full screen button
        self.fullscreen_btn = QPushButton("⛶ Full Screen")
        self.fullscreen_btn.clicked.connect(self._open_fullscreen)
        zoom_toolbar.addWidget(self.fullscreen_btn)

        right_layout.addLayout(zoom_toolbar)

        # PDF page viewer - this should take ALL remaining space
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("background: #2C2C2C; border: none;")

        # Container for PDF pages
        self.page_container = QWidget()
        self.page_layout = QVBoxLayout(self.page_container)
        self.page_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.page_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll.setWidget(self.page_container)

        right_layout.addWidget(self.scroll, 1)  # Give it stretch factor 1 to fill space

        self.splitter.addWidget(right_panel)
        self.splitter.setSizes([240, 1000])
        layout.addWidget(self.splitter, 1)  # Give splitter stretch factor

        # Status label
        self.status_lbl = QLabel('Select a grade and subject to browse textbooks.')
        self.status_lbl.setStyleSheet('color:#7F8C8D; font-size:11px; padding: 4px 8px;')
        layout.addWidget(self.status_lbl)

        # Initialise first grade
        if self.grade_cb.count():
            self._on_grade(self.grade_cb.currentText())

    def _toggle_sidebar(self):
        """Collapse or expand the file list panel"""
        if self.sidebar_visible:
            self.file_panel.setVisible(False)
            self.toggle_btn.setText("▶ Show Files")
            self.sidebar_visible = False
        else:
            self.file_panel.setVisible(True)
            self.toggle_btn.setText("◀ Hide Files")
            self.sidebar_visible = True
        # Delay resize to allow UI to update
        QTimer.singleShot(100, self._reload_current_pdf)

    def _list_dir(self, path: str) -> list:
        if not os.path.isdir(path):
            return []
        return sorted([d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))])

    def _list_pdfs(self, path: str) -> list:
        if not os.path.isdir(path):
            return []
        return sorted([f for f in os.listdir(path) if f.lower().endswith('.pdf')])

    def _on_grade(self, grade: str):
        path = os.path.join(KB_ROOT, grade)
        subjects = self._list_dir(path)
        self.subj_cb.blockSignals(True)
        self.subj_cb.clear()
        self.subj_cb.addItems(subjects)
        self.subj_cb.blockSignals(False)
        if subjects:
            self._on_subject(subjects[0])

    def _on_subject(self, subject: str):
        grade = self.grade_cb.currentText()
        path = os.path.join(KB_ROOT, grade, subject)
        sub_parts = self._list_dir(path)
        if sub_parts:
            self.part_cb.blockSignals(True)
            self.part_cb.clear()
            self.part_cb.addItems(sub_parts)
            self.part_cb.blockSignals(False)
            self.part_lbl.show()
            self.part_cb.show()
            self._load_files(os.path.join(path, sub_parts[0]))
        else:
            self.part_lbl.hide()
            self.part_cb.hide()
            self._load_files(path)

    def _on_part(self, part: str):
        g = self.grade_cb.currentText()
        s = self.subj_cb.currentText()
        self._load_files(os.path.join(KB_ROOT, g, s, part))

    def _load_files(self, folder: str):
        self.file_list.clear()
        self.current_folder = folder
        pdfs = self._list_pdfs(folder)
        for pdf in pdfs:
            display_name = pdf.replace('.pdf', '')
            if len(display_name) > 35:
                display_name = display_name[:32] + '...'
            item = QListWidgetItem('📖 ' + display_name)
            item.setData(Qt.ItemDataRole.UserRole, os.path.join(folder, pdf))
            self.file_list.addItem(item)
        if not pdfs:
            self.status_lbl.setText('No PDFs in this folder yet. Upload via Admin tab.')
        else:
            self.status_lbl.setText(f'{len(pdfs)} PDF(s) found. Click one to open.')

    def _on_file_selected(self, item: QListWidgetItem):
        pdf_path = item.data(Qt.ItemDataRole.UserRole)
        self.current_pdf_path = pdf_path
        self._load_pdf(pdf_path)

    def _load_pdf(self, pdf_path: str):
        self.status_lbl.setText(f'Loading: {os.path.basename(pdf_path)}...')

        # Clear previous pages
        while self.page_layout.count():
            child = self.page_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        self.current_pixmaps = []

        # Get target width from scroll area viewport
        target_width = self.scroll.viewport().width() - 40
        if target_width < 400:
            target_width = 800

        self.worker = PDFRenderWorker(pdf_path, target_width=target_width)
        self.worker.page_ready.connect(self._add_page)
        self.worker.done.connect(lambda n: self.status_lbl.setText(f'Loaded {n} pages. Use zoom slider.'))
        self.worker.start()

    def _reload_current_pdf(self):
        """Reload the current PDF after layout change (sidebar toggle, window resize)"""
        if self.current_pdf_path and os.path.exists(self.current_pdf_path):
            self._load_pdf(self.current_pdf_path)

    def _add_page(self, page_num: int, pixmap: QPixmap):
        self.current_pixmaps.append(pixmap)
        self._display_page(page_num)

    def _display_page(self, page_num: int):
        if page_num < len(self.current_pixmaps):
            pixmap = self.current_pixmaps[page_num]
            # Scale with zoom
            scaled = pixmap.scaledToWidth(int(pixmap.width() * self.zoom),
                                          Qt.TransformationMode.SmoothTransformation)
            lbl = QLabel()
            lbl.setPixmap(scaled)
            lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            lbl.setStyleSheet("margin: 10px; background: white;")
            self.page_layout.addWidget(lbl)
            self.page_counter.setText(f"Page: {page_num + 1} / {len(self.current_pixmaps)}")

    def _on_zoom_changed(self, value: int):
        self.zoom = value / 100.0
        self.zoom_label.setText(f"{value}%")
        # Re-render all pages at new zoom
        if self.current_pixmaps:
            # Clear and re-add all pages
            while self.page_layout.count():
                child = self.page_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            for i in range(len(self.current_pixmaps)):
                self._display_page(i)

    def _open_fullscreen(self):
        if self.current_pdf_path and os.path.exists(self.current_pdf_path):
            dialog = FullScreenPDFDialog(self.current_pdf_path, self)
            dialog.exec()

    def resizeEvent(self, event):
        """Handle window resize to reload PDF with new width"""
        super().resizeEvent(event)
        if hasattr(self, '_resize_timer'):
            self._resize_timer.start(500)  # Wait 500ms after resize finishes

    def _on_resize_finished(self):
        """Called after window resize is complete"""
        if self.current_pdf_path and os.path.exists(self.current_pdf_path):
            self._load_pdf(self.current_pdf_path)