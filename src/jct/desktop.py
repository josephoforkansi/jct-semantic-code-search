"""JCT desktop Command Center built with PySide6.

The desktop shell calls the existing JCT indexing, semantic-search, and Ollama
fallback modules directly. The terminal CLI remains available unchanged.
"""
from __future__ import annotations

import contextlib
import gzip
import html
import io
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from jct.demo import index_folder, index_zip
from jct.search import search

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"

STYLESHEET = r"""
* { font-family: 'Segoe UI', 'Inter', sans-serif; }
QMainWindow, QWidget#root { background: #041219; color: #e8f6f3; }
QWidget { color: #e8f6f3; }
QFrame#topbar { background: rgba(4, 22, 29, 245); border-bottom: 1px solid #12584f; }
QFrame#sidebar, QFrame#rightbar { background: #061a21; border: 1px solid #105b50; border-radius: 18px; }
QFrame#searchbox { background: #071e26; border: 2px solid #25d9b0; border-radius: 28px; }
QFrame#feature { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0a292c,stop:1 #061a21); border: 1px solid #125d50; border-radius: 18px; }
QFrame#feature:hover { border: 1px solid #20e89d; background: #0b302d; }
QLabel#brand { color: #22e3b0; font-size: 27px; font-weight: 800; letter-spacing: 1px; }
QLabel#subtitle { color: #a8c5c4; font-size: 10px; letter-spacing: 2px; }
QLabel#section { color: #36e4b8; font-size: 12px; font-weight: 800; letter-spacing: 1px; }
QLabel#hero { color: #f2fbf9; font-size: 34px; font-weight: 800; }
QLabel#heroAccent { color: #25e5a9; font-size: 34px; font-weight: 800; }
QLabel#muted { color: #91aaa9; }
QPushButton { background: transparent; border: 0; border-radius: 10px; padding: 9px 12px; color: #e5f4f1; text-align: left; font-size: 13px; }
QPushButton:hover { background: #0b3734; color: #4af3bd; }
QPushButton#navActive { background: #073b32; border: 1px solid #17d98e; color: #42f5b4; font-weight: 700; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #17e6a0,stop:1 #16bd8c); color: #032019; border-radius: 20px; padding: 11px 22px; font-weight: 800; }
QPushButton#primary:hover { background: #6affc8; }
QPushButton#mode { background: #071e25; border: 1px solid #124a46; border-radius: 18px; padding: 10px 14px; }
QPushButton#mode:checked { background: #064b3b; border: 1px solid #1be5a0; color: #59ffbf; }
QPushButton#iconButton { font-size: 18px; color: #48e9bd; padding: 6px; }
QLineEdit { background: transparent; border: 0; color: #f0faf7; font-size: 15px; padding: 8px; selection-background-color: #0c8e69; }
QLineEdit:focus { border: 0; }
QTextEdit { background: #061820; border: 1px solid #15594e; border-radius: 12px; color: #dcefeb; padding: 10px; selection-background-color: #087b5b; }
QComboBox { background: #0a252b; border: 1px solid #15594e; border-radius: 9px; padding: 8px; color: #dff5ef; }
QProgressBar { background: #122d34; border: 0; border-radius: 5px; height: 8px; text-align: center; }
QProgressBar::chunk { background: #20e6a0; border-radius: 5px; }
QScrollArea { border: 0; background: transparent; }
QFrame#result { background: #071d25; border: 1px solid #12473f; border-radius: 12px; }
"""


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable[[], Any]):
        super().__init__()
        self.fn = fn
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            self.signals.finished.emit(self.fn())
        except Exception as exc:  # surfaced in the UI
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")


def ansi_to_html(frame: str) -> str:
    """Convert the existing true-colour ANSI startup frame to HTML spans."""
    out: list[str] = []
    fg = "#d7eee8"
    bg = "#05111a"
    pattern = re.compile(r"\x1b\[(?:(\d+);)?(?:(38|48);2;(\d+);(\d+);(\d+))m|\x1b\[0m")
    pos = 0
    for match in pattern.finditer(frame):
        segment = html.escape(frame[pos:match.start()])
        if segment:
            out.append(f"<span style='color:{fg};background-color:{bg}'>{segment}</span>")
        token = match.group(0)
        if token == "\x1b[0m":
            fg, bg = "#d7eee8", "#05111a"
        else:
            mode, kind, r, g, b = match.groups()
            color = f"#{int(r):02x}{int(g):02x}{int(b):02x}"
            if kind == "38":
                fg = color
            elif kind == "48":
                bg = color
        pos = match.end()
    tail = html.escape(frame[pos:])
    if tail:
        out.append(f"<span style='color:{fg};background-color:{bg}'>{tail}</span>")
    # Frames use half-block characters; preserve whitespace and ANSI colours.
    return ("<pre style='margin:0; line-height:1.0; font-family:Consolas,monospace; "
            "font-size:7px; color:#d7eee8; background:#05111a'>" +
            "".join(out).replace("\n", "<br>") + "</pre>")


class CobraSplash(QWidget):
    done = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(760, 560)
        self.setStyleSheet("background:#05111a; color:#b8eadc;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        title = QLabel("J C T   /   PYTHON")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:#67e7be;font-size:22px;font-weight:800;letter-spacing:5px;")
        subtitle = QLabel("SEMANTIC PYTHON CODE INTELLIGENCE")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color:#c6ded7;font-size:11px;letter-spacing:3px;")
        self.frame = QLabel()
        self.frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.frame.setTextFormat(Qt.TextFormat.RichText)
        self.status = QLabel("AWAKENING JCT COMMAND CENTER")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("color:#23e5a5;font-size:12px;font-weight:700;letter-spacing:3px;")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addStretch(1)
        layout.addWidget(self.frame, 5)
        layout.addStretch(1)
        layout.addWidget(self.status)
        self.frames: list[str] = []
        try:
            with gzip.open(ASSETS / "cobra_startup_frames.json.gz", "rt", encoding="utf-8") as stream:
                self.frames = json.load(stream)
        except (OSError, json.JSONDecodeError):
            self.frames = []
        self.index = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def start(self) -> None:
        self.show()
        self.timer.start(100)
        if not self.frames:
            QTimer.singleShot(10000, self.finish)

    def advance(self) -> None:
        if self.index < len(self.frames):
            self.frame.setText(ansi_to_html(self.frames[self.index]))
            self.index += 1
        else:
            self.finish()

    def finish(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
        self.close()
        self.done.emit()


class JCTWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JCT — Python Code Intelligence")
        self.resize(1500, 900)
        self.setMinimumSize(1120, 720)
        self.setStyleSheet(STYLESHEET)
        self.pool = QThreadPool.globalInstance()
        self.source_path: Path | None = None
        self.chunks: list[dict[str, Any]] = []
        self.embeddings: Any = None
        self.recent: list[str] = []
        self.activity: list[str] = []
        self._build()
        self.monitor = QTimer(self)
        self.monitor.timeout.connect(self.refresh_system)
        self.monitor.start(1800)
        self.refresh_system()

    def _build(self) -> None:
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(12, 8, 12, 8)
        outer.setSpacing(9)
        outer.addWidget(self._topbar())

        body = QHBoxLayout()
        body.setSpacing(14)
        self.sidebar = self._sidebar()
        self.center = self._center()
        self.rightbar = self._rightbar()
        body.addWidget(self.sidebar, 21)
        body.addWidget(self.center, 66)
        body.addWidget(self.rightbar, 23)
        outer.addLayout(body, 1)
        outer.addWidget(self._footer())

    def _topbar(self) -> QFrame:
        bar = QFrame(objectName="topbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 8, 18, 8)
        logo = QLabel("◉")
        logo.setStyleSheet("color:#23e6a4;font-size:32px;font-weight:900;")
        brandbox = QVBoxLayout()
        brand = QLabel("JCT  /  PYTHON", objectName="brand")
        sub = QLabel("SEMANTIC PYTHON CODE INTELLIGENCE", objectName="subtitle")
        brandbox.addWidget(brand)
        brandbox.addWidget(sub)
        row.addWidget(logo)
        row.addLayout(brandbox)
        row.addSpacing(26)
        for label, key in [("⌕  Search", "search"), ("▱  Projects", "projects"), ("♙  AI Assistant", "ai"), ("∿  System", "system"), ("⚙  Settings", "settings")]:
            btn = QPushButton(label)
            btn.setObjectName("navActive" if key == "search" else "")
            btn.clicked.connect(lambda _=False, k=key: self.navigate(k))
            row.addWidget(btn)
        row.addStretch(1)
        live = QLabel("● LIVE")
        live.setStyleSheet("color:#32ef9d;font-weight:800;font-size:13px;")
        row.addWidget(live)
        return bar

    def _sidebar(self) -> QFrame:
        panel = QFrame(objectName="sidebar")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(7)
        layout.addWidget(QLabel("▦  WORKSPACE", objectName="section"))
        self.project_label = QLabel("No project loaded", objectName="muted")
        layout.addWidget(self.project_label)
        open_btn = QPushButton("▱  Open Project     ▾")
        open_btn.setObjectName("primary")
        open_btn.clicked.connect(self.choose_project)
        layout.addWidget(open_btn)
        layout.addSpacing(8)
        layout.addWidget(self._rule())
        layout.addWidget(QLabel("ϟ  QUICK ACTIONS", objectName="section"))
        for label, action in [("✧  New Search", self.focus_search), ("▤  Index Project", self.index_current), ("▱  Load ZIP Archive", self.choose_zip), ("♙  AI Code Generate", self.ai_fallback)]:
            b = QPushButton(label)
            b.clicked.connect(action)
            layout.addWidget(b)
        layout.addSpacing(6)
        layout.addWidget(self._rule())
        layout.addWidget(QLabel("◷  RECENT SEARCHES", objectName="section"))
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(3)
        layout.addLayout(self.recent_box)
        layout.addStretch(1)
        help_btn = QPushButton("?  Help & Tips")
        help_btn.clicked.connect(lambda: QMessageBox.information(self, "JCT Help", "Choose a Python project or ZIP archive, index it, then search by behavior or intent."))
        layout.addWidget(help_btn)
        return panel

    def _center(self) -> QWidget:
        area = QWidget()
        layout = QVBoxLayout(area)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)
        self.hero_image = QLabel()
        self.hero_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix = QPixmap(str(ASSETS / "cobra_hero.png"))
        if not pix.isNull():
            self.hero_image.setPixmap(pix.scaled(420, 185, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            self.hero_image.setText("JCT / PYTHON")
        layout.addWidget(self.hero_image)
        headline = QHBoxLayout()
        headline.addStretch(1)
        a = QLabel("What are you ")
        a.setObjectName("hero")
        b = QLabel("looking for?")
        b.setObjectName("heroAccent")
        headline.addWidget(a)
        headline.addWidget(b)
        headline.addStretch(1)
        layout.addLayout(headline)
        desc = QLabel("Find Python code by behavior, functionality, or intent — not just syntax.")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setObjectName("muted")
        desc.setStyleSheet("font-size:14px;")
        layout.addWidget(desc)

        search_frame = QFrame(objectName="searchbox")
        sr = QHBoxLayout(search_frame)
        sr.setContentsMargins(18, 5, 8, 5)
        icon = QLabel("⌕")
        icon.setStyleSheet("color:#2cebb3;font-size:27px;")
        self.query = QLineEdit()
        self.query.setPlaceholderText('e.g., “read a file safely with error handling”')
        self.query.returnPressed.connect(self.run_search)
        search_btn = QPushButton("Search  ➜")
        search_btn.setObjectName("primary")
        search_btn.clicked.connect(self.run_search)
        sr.addWidget(icon)
        sr.addWidget(self.query, 1)
        sr.addWidget(search_btn)
        layout.addWidget(search_frame)

        modes = QHBoxLayout()
        for label in ["◈  Semantic Search", "</>  AST-aware", "✧  AI Fallback"]:
            b = QPushButton(label)
            b.setObjectName("mode")
            b.setCheckable(True)
            b.setChecked(label.startswith("◈"))
            modes.addWidget(b)
        layout.addLayout(modes)

        features = QHBoxLayout()
        features.setSpacing(12)
        for icon_text, title, desc_text, callback in [
            ("▱", "Projects", "Browse and search your Python codebase", self.choose_project),
            ("♙", "AI Assistant", "Get help or generate code with Ollama", self.ai_fallback),
            ("▥", "System Monitor", "Live CPU, memory and runtime status", lambda: self.navigate("system")),
            ("▤", "Help & Tips", "Learn search strategies and workflows", lambda: QMessageBox.information(self, "Search tips", "Describe what code does, not only the names you expect it to use.")),
        ]:
            card = QFrame(objectName="feature")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            cv = QVBoxLayout(card)
            ic = QLabel(icon_text)
            ic.setStyleSheet("color:#27e9aa;font-size:30px;font-weight:800;")
            name = QLabel(title)
            name.setStyleSheet("font-size:15px;font-weight:800;")
            detail = QLabel(desc_text)
            detail.setWordWrap(True)
            detail.setObjectName("muted")
            go = QPushButton("Open  →")
            go.clicked.connect(callback)
            cv.addWidget(ic)
            cv.addWidget(name)
            cv.addWidget(detail, 1)
            cv.addWidget(go, alignment=Qt.AlignmentFlag.AlignRight)
            features.addWidget(card)
        layout.addLayout(features)

        self.results_title = QLabel("SEARCH RESULTS  ·  READY")
        self.results_title.setObjectName("section")
        layout.addWidget(self.results_title)
        self.results = QVBoxLayout()
        self.results.setSpacing(7)
        result_host = QWidget()
        result_host.setObjectName("resultHost")
        result_host.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        result_host.setStyleSheet("""
            QWidget#resultHost {
                background-color: #041219;
                border: none;
            }
        """)
        result_host.setLayout(self.results)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background-color: #041219;
                border: none;
            }
        """)
        scroll.viewport().setStyleSheet(
            "background-color: #041219; border: none;"
        )
        scroll.setWidget(result_host)
        layout.addWidget(scroll, 1)
        return area

    def _rightbar(self) -> QFrame:
        panel = QFrame(objectName="rightbar")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 18, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(QLabel("●  LIVE SYSTEM", objectName="section"))
        self.cpu_label = QLabel("CPU     --")
        self.cpu_bar = QProgressBar()
        self.cpu_bar.setRange(0, 100)
        self.mem_label = QLabel("MEMORY  --")
        self.mem_bar = QProgressBar()
        self.mem_bar.setRange(0, 100)
        self.ollama_label = QLabel("OLLAMA  Checking…")
        for w in (self.cpu_label, self.cpu_bar, self.mem_label, self.mem_bar, self.ollama_label):
            layout.addWidget(w)
        layout.addWidget(self._rule())
        layout.addWidget(QLabel("◷  ACTIVITY FEED", objectName="section"))
        self.activity_box = QVBoxLayout()
        self.activity_box.setSpacing(7)
        layout.addLayout(self.activity_box)
        layout.addStretch(1)
        return panel

    def _footer(self) -> QFrame:
        footer = QFrame(objectName="topbar")
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 7, 14, 7)
        self.footer_project = QLabel("▱  Project: None")
        self.footer_index = QLabel("◈  Index: Idle")
        self.footer_mode = QLabel("◉  Mode: Semantic Search")
        self.footer_health = QLabel("✓  All Systems Operational")
        self.footer_health.setStyleSheet("color:#32efa5;font-weight:800;")
        for widget in (self.footer_project, self.footer_index, self.footer_mode, self.footer_health):
            row.addWidget(widget)
            row.addStretch(1)
        return footer

    @staticmethod
    def _rule() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#17483f; background:#17483f; max-height:1px;")
        return line

    def add_activity(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.activity.insert(0, f"{stamp}  {message}")
        self.activity = self.activity[:7]
        self._clear_layout(self.activity_box)
        for item in self.activity:
            label = QLabel("✓  " + item)
            label.setWordWrap(True)
            label.setStyleSheet("color:#b8d4cd;font-size:11px;")
            self.activity_box.addWidget(label)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def refresh_system(self) -> None:
        try:
            import psutil
            cpu = round(psutil.cpu_percent(interval=None))
            mem = psutil.virtual_memory()
            self.cpu_label.setText(f"CPU     {cpu}%")
            self.cpu_bar.setValue(cpu)
            self.mem_label.setText(f"MEMORY  {mem.used / (1024**3):.1f} / {mem.total / (1024**3):.1f} GB ({mem.percent}%)")
            self.mem_bar.setValue(int(mem.percent))
        except ImportError:
            self.cpu_label.setText("CPU     Monitoring package unavailable")
            self.mem_label.setText("MEMORY  Monitoring package unavailable")
        try:
            req = urllib.request.Request("http://127.0.0.1:11435/api/version")
            with urllib.request.urlopen(req, timeout=0.25) as response:
                online = response.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            online = False
        self.ollama_label.setText("OLLAMA  ● Online" if online else "OLLAMA  ◉ On demand / offline")
        self.ollama_label.setStyleSheet("color:#40eaa9;" if online else "color:#e5d477;")

    def choose_project(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose Python project")
        if path:
            self.set_source(Path(path))

    def choose_zip(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose ZIP archive", "", "ZIP archives (*.zip)")
        if path:
            self.set_source(Path(path))

    def set_source(self, path: Path) -> None:
        self.source_path = path
        self.project_label.setText(path.name)
        self.footer_project.setText(f"▱  Project: {path.name}")
        self.add_activity(f"Source selected: {path.name}")
        self.index_current()

    def index_current(self) -> None:
        if not self.source_path:
            self.choose_project()
            if not self.source_path:
                return
        path = self.source_path
        self.footer_index.setText("◈  Index: Indexing…")
        self.add_activity(f"Indexing {path.name}")
        def work():
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                if path.is_file() and path.suffix.lower() == ".zip":
                    chunks, embeddings = index_zip(path)
                else:
                    chunks, embeddings = index_folder(path)
            return chunks, embeddings, sink.getvalue()
        worker = Worker(work)
        worker.signals.finished.connect(self.index_finished)
        worker.signals.failed.connect(self.show_error)
        self.pool.start(worker)

    def index_finished(self, payload: Any) -> None:
        self.chunks, self.embeddings, log = payload
        self.footer_index.setText(f"◈  Index: {len(self.chunks)} chunks ready")
        self.add_activity(f"Indexed {len(self.chunks)} code chunks")
        self.results_title.setText(f"INDEX COMPLETE  ·  {len(self.chunks)} CODE CHUNKS")
        if not self.chunks:
            self.show_info("No Python code chunks were found in this source.")

    def focus_search(self) -> None:
        self.query.setFocus()
        self.query.selectAll()

    def run_search(self) -> None:
        query = self.query.text().strip()
        if not query:
            self.query.setFocus()
            return
        if not self.chunks:
            self.show_info("Choose and index a Python project or ZIP archive before searching.")
            return
        self.recent.insert(0, query)
        self.recent = self.recent[:5]
        self.refresh_recent()
        self.results_title.setText("SEARCHING  ·  SEMANTIC RETRIEVAL")
        self.footer_index.setText("◈  Index: Searching…")
        self.add_activity(f"Searching: {query[:48]}")
        def work():
            return search(query, self.chunks, self.embeddings, top_k=8, min_score=0.25)
        worker = Worker(work)
        worker.signals.finished.connect(self.search_finished)
        worker.signals.failed.connect(self.show_error)
        self.pool.start(worker)

    def search_finished(self, results: list[dict[str, Any]]) -> None:
        self._clear_layout(self.results)
        self.results_title.setText(f"SEARCH RESULTS  ·  {len(results)} MATCHES")
        self.footer_index.setText(f"◈  Index: {len(self.chunks)} chunks ready")
        if not results:
            self.results.addWidget(QLabel("No matching code found. Try a different description or use AI Assistant."))
            return
        for rank, item in enumerate(results, 1):
            card = QFrame(objectName="result")
            row = QVBoxLayout(card)
            head = QHBoxLayout()
            name = QLabel(f"{rank:02d}   {item.get('name') or item.get('type') or 'Code chunk'}")
            name.setStyleSheet("color:#43eab6;font-size:14px;font-weight:800;")
            score = QLabel(f"{float(item.get('score', 0)):.3f}")
            score.setStyleSheet("color:#d8df8a;font-weight:800;")
            head.addWidget(name)
            head.addStretch(1)
            head.addWidget(score)
            location = QLabel(f"{item.get('file', 'unknown')}  ·  line {item.get('start_line', '?')}")
            location.setObjectName("muted")
            snippet = QTextEdit()
            snippet.setReadOnly(True)
            snippet.setMaximumHeight(105)
            snippet.setPlainText(item.get("text", "")[:1800])
            row.addLayout(head)
            row.addWidget(location)
            row.addWidget(snippet)
            self.results.addWidget(card)
        self.add_activity(f"Search completed: {len(results)} results")

    def ai_fallback(self) -> None:
        query = self.query.text().strip()
        if not query:
            self.show_info("Enter a question in the search field first.")
            self.query.setFocus()
            return
        self.results_title.setText("AI ASSISTANT  ·  GENERATING LOCALLY")
        self.add_activity("Starting local Ollama fallback")
        def work():
            from jct.llm_runtime import generate_fallback
            return generate_fallback(query)
        worker = Worker(work)
        worker.signals.finished.connect(self.show_ai_result)
        worker.signals.failed.connect(self.show_error)
        self.pool.start(worker)

    def show_ai_result(self, answer: str) -> None:
        self._clear_layout(self.results)
        self.results_title.setText("AI ASSISTANT  ·  AI-GENERATED, UNVERIFIED")
        box = QTextEdit()
        box.setReadOnly(True)
        box.setPlainText(answer)
        box.setMinimumHeight(220)
        self.results.addWidget(box)
        self.add_activity("AI fallback response received")

    def refresh_recent(self) -> None:
        # Rebuild recent-search links in the sidebar's recent section.
        self._clear_layout(self.recent_box)
        for query in self.recent:
            button = QPushButton("◷  " + query[:34])
            button.setToolTip(query)
            button.clicked.connect(lambda _=False, text=query: self.query.setText(text))
            self.recent_box.addWidget(button)

    def navigate(self, target: str) -> None:
        if target == "projects":
            self.choose_project()
        elif target == "ai":
            self.ai_fallback()
        elif target == "system":
            self.refresh_system()
            self.add_activity("System monitor refreshed")
        elif target == "settings":
            QMessageBox.information(self, "JCT Settings", "Search defaults: top 8 results, minimum similarity 0.25. More controls will be added in the next iteration.")
        else:
            self.focus_search()

    def show_error(self, message: str) -> None:
        self.add_activity("Operation failed")
        dialog = QMessageBox(self)
        dialog.setWindowTitle("JCT operation failed")
        dialog.setIcon(QMessageBox.Icon.Critical)
        dialog.setText(message)
        dialog.setStyleSheet("""
            QMessageBox {
                background-color: #071a20;
                color: #e8f6f3;
            }
            QLabel {
                color: #e8f6f3;
                min-width: 300px;
            }
        """)
        dialog.exec()

    def show_info(self, message: str) -> None:
        dialog = QMessageBox(self)
        dialog.setWindowTitle("JCT")
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setText(message)
        dialog.setStyleSheet("""
            QMessageBox {
                background-color: #071a20;
                color: #e8f6f3;
            }
            QLabel {
                color: #e8f6f3;
                min-width: 300px;
            }
            QPushButton {
                background-color: #17c995;
                color: #032019;
                padding: 8px 20px;
                border-radius: 8px;
            }
        """)
        dialog.exec()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("JCT Python Code Intelligence")
    app.setStyle("Fusion")
    splash = CobraSplash()
    window = JCTWindow()
    def open_window() -> None:
        window.show()
        window.raise_()
        window.activateWindow()
    splash.done.connect(open_window)
    splash.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
