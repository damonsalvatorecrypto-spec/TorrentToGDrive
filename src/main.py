
import sys
import os
import time
import subprocess
import shutil
import json
import logging
import threading
from pathlib import Path

import libtorrent as lt

from PySide2.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QListWidget, QTableWidget,
    QTableWidgetItem, QPushButton, QLineEdit,
    QSplitter, QTabWidget, QTextEdit,
    QFileDialog, QMessageBox, QHeaderView,
    QProgressBar, QInputDialog, QCheckBox, QDialog,
    QGroupBox, QDialogButtonBox, QLabel, QSystemTrayIcon, QMenu, QAction, QStyle, QRadioButton
)

from PySide2.QtCore import Qt, QTimer
from PySide2.QtGui import QIcon, QDesktopServices
from PySide2.QtCore import QUrl
from updater import UpdateCheckThread, APP_VERSION


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

# Distribution paths: assets and Rclone are bundled beside the executable
# (or inside PyInstaller's _MEIPASS directory). User configuration/cache stay
# in writable per-user folders, never under Program Files.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DRIVE_PATH = Path(r"R:\Torrent")
APP_ICON_PATH = RESOURCE_DIR / "T2G_icon.ico"
RCLONE_EXE = str(RESOURCE_DIR / "third_party" / "rclone" / "rclone.exe")
APP_DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "TorrentToGDrive"
RCLONE_CACHE = str(APP_DATA_DIR / "rclone-cache")
RCLONE_CONFIG = Path(os.environ.get("APPDATA", str(Path.home()))) / "rclone" / "rclone.conf"

# Application diagnostics remain outside the installation folder.
APP_LOG_FILE = APP_DATA_DIR / "app.log"
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(APP_LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("TorrentToGDrive")


# --------------------------------------------------
# MAIN APPLICATION
# --------------------------------------------------

class TorrentApp(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Torrent to GDrive")
        if APP_ICON_PATH.is_file():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.resize(1200, 750)
        self.setMinimumSize(850, 550)

        # Torrent session
        self.session = lt.session()
        self.session.listen_on(6881, 6891)

        self.torrents = []
        self.torrent_hashes = set()
        self.restore_attempted = False
        self.is_restoring = False
        app_data = os.environ.get("APPDATA", str(Path.home()))
        self.registry_dir = Path(app_data) / "TorrentToGDrive"
        self.registry_file = self.registry_dir / "torrents.json"
        self.settings_file = self.registry_dir / "settings.json"
        self.app_settings = self.load_app_settings()

        # Rclone process
        self.rclone_process = None
        self.rclone_attempts = 0
        # Only torrents that were actively using the Rclone destination when
        # the mount disappeared are resumed after the mount is restored.
        self._resume_after_rclone = set()
        self._rclone_active_torrents = set()

        self.allow_exit = False
        self.setup_style()
        self.create_interface()
        self.setup_system_tray()

        # Connect buttons
        self.add_button.clicked.connect(self.add_torrent)
        self.start_button.clicked.connect(self.start_selected)
        self.pause_button.clicked.connect(self.pause_selected)
        self.remove_button.clicked.connect(self.remove_selected)

        self.rclone_button.clicked.connect(
            lambda: self.check_rclone_status(True)
        )

        # Refresh download information every second
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.update_downloads)
        self.update_timer.start(1000)

        # Keep checking the mount for the entire lifetime of the app.
        # This timer must NOT stop when Rclone connects: it also detects
        # unexpected disconnections while the application remains open.
        self.rclone_timer = QTimer(self)
        self.rclone_timer.timeout.connect(self.check_rclone_status)
        self.rclone_timer.start(3000)

        QTimer.singleShot(500, self.check_rclone_status)
        self._update_thread = None
        QTimer.singleShot(2500, self.check_for_updates)
        if self.app_settings.get("launch_minimized", False):
            QTimer.singleShot(0, self.hide)

    def check_for_updates(self):
        """Check public GitHub Releases without blocking the GUI."""
        if self._update_thread is not None and self._update_thread.isRunning():
            return
        self._update_thread = UpdateCheckThread(self)
        self._update_thread.update_available.connect(self.show_update_notice)
        self._update_thread.check_failed.connect(
            lambda message: logger.info("Update check skipped: %s", message)
        )
        self._update_thread.start()

    def show_update_notice(self, release):
        version = release.get("version", "new version")
        notes = release.get("body", "") or "No release notes were provided."
        answer = QMessageBox.question(
            self, "T2G update available",
            "Torrent to GDrive {} is available.\n\nCurrent version: {}\n\n{}\n\n"
            "Open the official GitHub release page?".format(version, APP_VERSION, notes[:1800]),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if answer == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl(release.get("html_url", "https://github.com/damonsalvatorecrypto-spec/TorrentToGDrive/releases")))

    # --------------------------------------------------
    # DARK THEME
    # --------------------------------------------------

    def setup_style(self):
        """Apply the selected application theme."""
        selected_theme = self.app_settings.get("theme", "default")
        if selected_theme in ("opaque_glass_1", "opaque_glass"):
            self.setup_opaque_glass_theme1_style()
            return
        if selected_theme == "opaque_glass_2":
            self.setup_opaque_glass_theme2_style()
            return

        # Original default theme is intentionally preserved.
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #17191f;
                color: #e5e7eb;
                font-family: Segoe UI;
                font-size: 10pt;
            }

            QListWidget {
                background-color: #202228;
                border: none;
                padding: 8px;
                outline: none;
            }

            QListWidget::item {
                padding: 13px 10px;
                border-radius: 5px;
            }

            QListWidget::item:selected {
                background-color: #34445b;
                color: white;
            }

            QTableWidget {
                background-color: #17191f;
                alternate-background-color: #1d2027;
                gridline-color: #30343d;
                border: none;
                selection-background-color: #34445b;
                selection-color: white;
            }

            QHeaderView::section {
                background-color: #24272e;
                color: #d1d5db;
                padding: 10px;
                border: none;
                border-right: 1px solid #353943;
            }

            QPushButton {
                background-color: #292d35;
                color: #e5e7eb;
                border: 1px solid #3b404b;
                padding: 8px 13px;
                border-radius: 4px;
            }

            QPushButton:hover {
                background-color: #3a414e;
            }

            QLineEdit {
                background-color: #292d35;
                border: 1px solid #3b404b;
                padding: 8px;
                border-radius: 5px;
                color: white;
            }

            QTabWidget::pane {
                border: 1px solid #30343d;
            }

            QTabBar::tab {
                background-color: #252830;
                padding: 9px 18px;
                margin-right: 3px;
            }

            QTabBar::tab:selected {
                background-color: #39465a;
            }

            QTextEdit {
                background-color: #202228;
                border: none;
                padding: 5px;
            }

            QProgressBar {
                background-color: #30343d;
                color: white;
                border: none;
                border-radius: 3px;
                text-align: center;
            }

            QProgressBar::chunk {
                background-color: #22c55e;
                border-radius: 3px;
            }

            QStatusBar {
                background-color: #202228;
                color: #b9c0ca;
            }
        """)

    def setup_opaque_glass_theme1_style(self):
        """Apply a lighter, more transparent glass variant of Theme 2.

        Qt stylesheet RGBA fills provide translucent layered panels. Windows 8.1
        may not provide true Acrylic/backdrop blur, so this uses alpha-blended
        glass surfaces over a dark blue-grey base while keeping text readable.
        """
        self.setStyleSheet("""
            QMainWindow {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #101C29, stop:0.48 #1B3043, stop:1 #0D1925);
                color: #E2ECF5;
                font-family: Segoe UI;
                font-size: 10pt;
            }
            QWidget {
                color: #E2ECF5;
                font-family: Segoe UI;
                font-size: 10pt;
                background-color: transparent;
            }
            QSplitter::handle {
                background-color: rgba(168, 189, 206, 105);
                width: 2px;
                height: 2px;
            }
            QListWidget {
                background-color: rgba(38, 63, 84, 125);
                color: #E2ECF5;
                border: 1px solid rgba(192, 209, 222, 155);
                border-radius: 15px;
                padding: 10px;
                outline: none;
            }
            QListWidget::item {
                background-color: rgba(41, 68, 90, 92);
                color: #E2ECF5;
                padding: 13px 12px;
                margin: 3px 1px;
                border: 1px solid rgba(120, 145, 165, 105);
                border-radius: 9px;
            }
            QListWidget::item:hover {
                background-color: rgba(69, 100, 125, 145);
                border: 1px solid rgba(208, 221, 231, 190);
            }
            QListWidget::item:selected {
                background-color: rgba(69, 100, 125, 180);
                border: 1px solid rgba(220, 232, 241, 210);
            }
            QTableWidget {
                background-color: rgba(29, 52, 72, 118);
                alternate-background-color: rgba(32, 56, 77, 95);
                color: #E2ECF5;
                gridline-color: rgba(120, 145, 165, 95);
                border: 1px solid rgba(192, 209, 222, 150);
                border-radius: 15px;
                selection-background-color: rgba(69, 100, 125, 190);
                selection-color: #FFFFFF;
                outline: none;
            }
            QTableWidget::item { padding: 7px; border: none; }
            QTableWidget::item:selected {
                background-color: rgba(69, 100, 125, 205);
                color: #FFFFFF;
            }
            QHeaderView::section {
                background-color: rgba(52, 79, 102, 175);
                color: #E2ECF5;
                padding: 11px 8px;
                border: none;
                border-right: 1px solid rgba(192, 209, 222, 135);
                border-bottom: 1px solid rgba(192, 209, 222, 135);
                font-weight: bold;
            }
            QPushButton {
                background-color: rgba(41, 68, 90, 155);
                color: #EAF2F8;
                border: 1px solid rgba(192, 209, 222, 175);
                padding: 9px 15px;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: rgba(69, 100, 125, 190);
                border: 1px solid rgba(220, 232, 241, 220);
            }
            QPushButton:pressed {
                background-color: rgba(21, 40, 58, 220);
                border: 2px solid rgba(168, 189, 206, 220);
            }
            QLineEdit {
                background-color: rgba(32, 56, 77, 155);
                color: #F0F5FA;
                border: 1px solid rgba(192, 209, 222, 170);
                padding: 9px 11px;
                border-radius: 10px;
                selection-background-color: rgba(120, 145, 165, 190);
                selection-color: #102030;
            }
            QLineEdit:focus {
                border: 2px solid rgba(220, 232, 241, 225);
                background-color: rgba(38, 63, 84, 185);
            }
            QTabWidget::pane {
                background-color: rgba(38, 63, 84, 105);
                border: 1px solid rgba(192, 209, 222, 155);
                border-radius: 13px;
                top: -1px;
            }
            QTabBar::tab {
                background-color: rgba(32, 56, 77, 145);
                color: #D8E5EF;
                padding: 10px 19px;
                margin-right: 4px;
                border: 1px solid rgba(120, 145, 165, 150);
                border-top-left-radius: 9px;
                border-top-right-radius: 9px;
            }
            QTabBar::tab:hover {
                background-color: rgba(59, 88, 112, 190);
                color: #FFFFFF;
            }
            QTabBar::tab:selected {
                background-color: rgba(59, 88, 112, 205);
                color: #FFFFFF;
                border: 1px solid rgba(220, 232, 241, 205);
                border-bottom: 2px solid rgba(59, 88, 112, 205);
            }
            QTextEdit {
                background-color: rgba(32, 56, 77, 135);
                color: #E2ECF5;
                border: 1px solid rgba(120, 145, 165, 155);
                border-radius: 11px;
                padding: 8px;
                selection-background-color: rgba(120, 145, 165, 190);
                selection-color: #102030;
            }
            QProgressBar {
                background-color: rgba(20, 38, 56, 185);
                color: #F0F5FA;
                border: 1px solid rgba(192, 209, 222, 175);
                border-radius: 7px;
                text-align: center;
                min-height: 17px;
            }
            QProgressBar::chunk {
                background-color: rgba(110, 141, 165, 225);
                border-radius: 5px;
            }
            QStatusBar {
                background-color: rgba(20, 38, 56, 185);
                color: #D8E5EF;
                border-top: 1px solid rgba(120, 145, 165, 150);
            }
            QGroupBox {
                background-color: rgba(38, 63, 84, 125);
                color: #E2ECF5;
                border: 1px solid rgba(192, 209, 222, 165);
                border-radius: 13px;
                margin-top: 12px;
                padding: 12px 8px 8px 8px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                color: #FFFFFF;
                background-color: rgba(38, 63, 84, 205);
            }
            QCheckBox, QRadioButton, QLabel {
                color: #E2ECF5;
                background-color: transparent;
            }
            QCheckBox::indicator, QRadioButton::indicator {
                width: 15px;
                height: 15px;
                border: 1px solid rgba(220, 232, 241, 190);
                border-radius: 4px;
                background-color: rgba(32, 56, 77, 175);
            }
            QCheckBox::indicator:checked, QRadioButton::indicator:checked {
                background-color: rgba(120, 145, 165, 225);
                border: 2px solid #DCE8F1;
            }
            QMenu {
                background-color: rgba(32, 56, 77, 240);
                color: #E2ECF5;
                border: 1px solid #A8BDCE;
                border-radius: 9px;
                padding: 5px;
            }
            QMenu::item { padding: 8px 24px; border-radius: 6px; }
            QMenu::item:selected {
                background-color: rgba(69, 100, 125, 230);
                color: #FFFFFF;
            }
            QScrollBar:vertical, QScrollBar:horizontal {
                background-color: rgba(20, 38, 56, 170);
                border: none;
                width: 10px;
                height: 10px;
                margin: 0;
            }
            QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
                background-color: rgba(120, 145, 165, 205);
                border-radius: 5px;
                min-height: 24px;
                min-width: 24px;
            }
            QScrollBar::add-line, QScrollBar::sub-line {
                background: transparent;
                border: none;
            }
        """)

    def setup_opaque_glass_theme2_style(self):
        """Reference-driven cool blue frosted-glass appearance.

        Uses opaque layered surfaces and fine cool highlights so it remains
        predictable on the older Qt/Windows 8.1 rendering stack.
        """
        self.setStyleSheet("""
            QMainWindow {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #101C29, stop:0.48 #1B3043, stop:1 #0D1925);
                color: #E2ECF5;
                font-family: Segoe UI;
                font-size: 10pt;
            }
            QWidget {
                color: #E2ECF5;
                font-family: Segoe UI;
                font-size: 10pt;
                background-color: transparent;
            }
            QSplitter::handle { background-color: #526D82; width: 2px; height: 2px; }
            QListWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #263F54, stop:1 #182B3D);
                color: #E2ECF5; border: 1px solid #7891A5;
                border-radius: 15px; padding: 10px; outline: none;
            }
            QListWidget::item {
                background-color: #29445A; color: #E2ECF5;
                padding: 13px 12px; margin: 3px 1px;
                border: 1px solid #526D82; border-radius: 9px;
            }
            QListWidget::item:hover { background-color: #3B5A72; border: 1px solid #A8BDCE; }
            QListWidget::item:selected { background-color: #45647D; border: 1px solid #C0D1DE; }
            QTableWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1D3448, stop:1 #142638);
                alternate-background-color: #20384D; color: #E2ECF5;
                gridline-color: #526D82; border: 1px solid #7891A5;
                border-radius: 15px; selection-background-color: #45647D;
                selection-color: #FFFFFF; outline: none;
            }
            QTableWidget::item { padding: 7px; border: none; }
            QTableWidget::item:selected { background-color: #45647D; color: #FFFFFF; }
            QHeaderView::section {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #344F66, stop:1 #223A50);
                color: #E2ECF5; padding: 11px 8px;
                border: none; border-right: 1px solid #7891A5;
                border-bottom: 1px solid #7891A5; font-weight: bold;
            }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #3B5870, stop:0.5 #29445A, stop:1 #1B3043);
                color: #EAF2F8; border: 1px solid #8199AC;
                padding: 9px 15px; border-radius: 10px;
            }
            QPushButton:hover { background-color: #45647D; border: 1px solid #D0DDE7; }
            QPushButton:pressed { background-color: #15283A; border: 2px solid #A8BDCE; }
            QLineEdit {
                background-color: #20384D; color: #F0F5FA;
                border: 1px solid #8199AC; padding: 9px 11px;
                border-radius: 10px; selection-background-color: #7891A5;
                selection-color: #102030;
            }
            QLineEdit:focus { border: 2px solid #C0D1DE; background-color: #263F54; }
            QTabWidget::pane {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #263F54, stop:1 #172A3C);
                border: 1px solid #8199AC; border-radius: 13px; top: -1px;
            }
            QTabBar::tab {
                background-color: #20384D; color: #D8E5EF;
                padding: 10px 19px; margin-right: 4px;
                border: 1px solid #7891A5;
                border-top-left-radius: 9px; border-top-right-radius: 9px;
            }
            QTabBar::tab:hover { background-color: #3B5870; color: #FFFFFF; }
            QTabBar::tab:selected {
                background-color: #3B5870; color: #FFFFFF;
                border: 1px solid #C0D1DE; border-bottom: 2px solid #3B5870;
            }
            QTextEdit {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #20384D, stop:1 #172A3C);
                color: #E2ECF5; border: 1px solid #7891A5;
                border-radius: 11px; padding: 8px;
                selection-background-color: #7891A5; selection-color: #102030;
            }
            QProgressBar {
                background-color: #142638; color: #F0F5FA;
                border: 1px solid #8199AC; border-radius: 7px;
                text-align: center; min-height: 17px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #496A83, stop:0.55 #6E8DA5, stop:1 #A8BDCE);
                border-radius: 5px;
            }
            QStatusBar { background-color: #142638; color: #D8E5EF; border-top: 1px solid #7891A5; }
            QGroupBox {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #263F54, stop:1 #192D40);
                color: #E2ECF5; border: 1px solid #8199AC;
                border-radius: 13px; margin-top: 12px; padding: 12px 8px 8px 8px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #FFFFFF; background-color: #263F54; }
            QCheckBox, QRadioButton, QLabel { color: #E2ECF5; background-color: transparent; }
            QCheckBox::indicator, QRadioButton::indicator {
                width: 15px; height: 15px; border: 1px solid #A8BDCE;
                border-radius: 4px; background-color: #20384D;
            }
            QCheckBox::indicator:checked, QRadioButton::indicator:checked {
                background-color: #7891A5; border: 2px solid #DCE8F1;
            }
            QMenu { background-color: #20384D; color: #E2ECF5; border: 1px solid #A8BDCE; border-radius: 9px; padding: 5px; }
            QMenu::item { padding: 8px 24px; border-radius: 6px; }
            QMenu::item:selected { background-color: #45647D; color: #FFFFFF; }
            QScrollBar:vertical, QScrollBar:horizontal { background-color: #142638; border: none; width: 10px; height: 10px; margin: 0; }
            QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background-color: #7891A5; border-radius: 5px; min-height: 24px; min-width: 24px; }
            QScrollBar::add-line, QScrollBar::sub-line { background: #142638; border: none; }
        """)

    # --------------------------------------------------
    # INTERFACE
    # --------------------------------------------------

    def create_interface(self):

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # TOP TOOLBAR

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(12, 10, 12, 10)

        self.add_button = QPushButton("+ Add Torrent")
        self.remove_button = QPushButton("Remove")
        self.start_button = QPushButton("Start")
        self.pause_button = QPushButton("Pause")

        self.rclone_button = QPushButton("● Rclone: Checking")
        self.settings_button = QPushButton("⚙ Settings")
        self.settings_button.setToolTip("Application settings")
        self.settings_button.clicked.connect(self.open_settings)

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search torrents...")
        self.search_box.setMaximumWidth(200)

        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.remove_button)
        toolbar.addWidget(self.start_button)
        toolbar.addWidget(self.pause_button)
        toolbar.addWidget(self.rclone_button)
        toolbar.addWidget(self.settings_button)

        toolbar.addStretch()
        toolbar.addWidget(self.search_box)

        main_layout.addLayout(toolbar)

        # MAIN SPLITTER

        splitter = QSplitter(Qt.Horizontal)

        # LEFT SIDEBAR

        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(205)

        self.categories = [
            "Downloading",
            "Completed",
            "Error",
            "Seeding"
        ]

        for category in self.categories:
            self.sidebar.addItem(category + "  (0)")

        self.sidebar.setCurrentRow(0)

        splitter.addWidget(self.sidebar)

        # RIGHT PANEL

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(5, 5, 5, 5)

        # TORRENT TABLE

        self.torrent_table = QTableWidget(0, 9)

        self.torrent_table.setHorizontalHeaderLabels([
            "#", "Name", "Size", "Done",
            "Status", "Seeds", "Peers",
            "Down Speed", "ETA"
        ])

        self.torrent_table.setAlternatingRowColors(True)

        self.torrent_table.setSelectionBehavior(
            QTableWidget.SelectRows
        )

        self.torrent_table.setSelectionMode(
            QTableWidget.SingleSelection
        )

        self.torrent_table.setEditTriggers(
            QTableWidget.NoEditTriggers
        )

        self.torrent_table.verticalHeader().setVisible(False)

        self.torrent_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Interactive
        )

        self.torrent_table.horizontalHeader().setStretchLastSection(
            True
        )

        self.torrent_table.setColumnWidth(0, 35)
        self.torrent_table.setColumnWidth(1, 210)
        self.torrent_table.setColumnWidth(2, 90)
        self.torrent_table.setColumnWidth(3, 110)
        self.torrent_table.setColumnWidth(4, 105)
        self.torrent_table.setColumnWidth(5, 65)
        self.torrent_table.setColumnWidth(6, 65)
        self.torrent_table.setColumnWidth(7, 100)

        right_layout.addWidget(self.torrent_table)

        # BOTTOM INFORMATION PANEL

        self.info_tabs = QTabWidget()

        self.general_info = QTextEdit()
        self.general_info.setReadOnly(True)
        self.general_info.setPlainText(
            "Select a torrent to view its information."
        )

        self.files_info = QTextEdit()
        self.files_info.setReadOnly(True)

        self.peers_info = QTextEdit()
        self.peers_info.setReadOnly(True)

        self.trackers_info = QTextEdit()
        self.trackers_info.setReadOnly(True)

        self.info_tabs.addTab(self.general_info, "General")
        self.info_tabs.addTab(self.files_info, "Files")
        self.info_tabs.addTab(self.peers_info, "Peers")
        self.info_tabs.addTab(self.trackers_info, "Trackers")

        self.info_tabs.setMaximumHeight(175)

        right_layout.addWidget(self.info_tabs)

        splitter.addWidget(right_panel)
        splitter.setSizes([205, 995])

        main_layout.addWidget(splitter)

        self.torrent_table.itemSelectionChanged.connect(
            self.show_torrent_information
        )

        self.statusBar().showMessage(
            "Torrent engine: Running | Rclone: Checking"
        )

    # --------------------------------------------------
    # SYSTEM TRAY
    # --------------------------------------------------

    def setup_system_tray(self):
        """Create the notification-area icon and its context menu."""
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setToolTip("Torrent to GDrive")
        if APP_ICON_PATH.is_file():
            self.tray_icon.setIcon(QIcon(str(APP_ICON_PATH)))
        else:
            self.tray_icon.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))

        tray_menu = QMenu(self)
        self.show_action = QAction("Open Torrent to GDrive", self)
        self.show_action.triggered.connect(self.restore_from_tray)
        tray_menu.addAction(self.show_action)
        tray_menu.addSeparator()
        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self.exit_application)
        tray_menu.addAction(self.exit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)

        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()
        else:
            self.tray_icon.hide()
            QTimer.singleShot(1000, lambda: QMessageBox.warning(
                self, "System Tray Unavailable",
                "Windows did not report an available system tray. "
                "The application will continue to work, but it cannot be hidden to the tray."
            ))

    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self.restore_from_tray()

    def restore_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def exit_application(self):
        self.allow_exit = True
        self.close()

    def closeEvent(self, event):
        if not self.allow_exit and self.app_settings.get("minimize_to_tray", True):
            if QSystemTrayIcon.isSystemTrayAvailable() and self.tray_icon.isVisible():
                self.hide()
                event.ignore()
                if self.app_settings.get("show_tray_notifications", True):
                    self.tray_icon.showMessage(
                        "Torrent to GDrive",
                        "The application is still running in the system tray.",
                        QSystemTrayIcon.Information,
                        2500
                    )
                return

        self.save_torrent_registry()
        logger.info("Application is exiting. Rclone is intentionally left running.")
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        event.accept()

    # --------------------------------------------------
    # RCLONE CONNECTION
    # --------------------------------------------------

    def set_rclone_indicator(self, connected, message):

        self.rclone_button.setText(message)

        selected_theme = self.app_settings.get("theme", "default")
        if selected_theme in ("opaque_glass_1", "opaque_glass", "opaque_glass_2"):
            if connected:
                background = "#29445A"
            else:
                background = "#20384D"
            text_color = "#E2ECF5" if selected_theme in ("opaque_glass_1", "opaque_glass_2") else "#637484"
            border_color = "#A8BDCE"
            self.rclone_button.setStyleSheet("""
                QPushButton {
                    background-color: %s;
                    color: %s;
                    border: 1px solid %s;
                    padding: 8px 13px;
                    border-radius: 7px;
                    font-weight: bold;
                }
            """ % (background, text_color, border_color))
            return

        if connected:
            self.rclone_button.setStyleSheet("""
                QPushButton {
                    background-color: #14532d;
                    color: #86efac;
                    border: 1px solid #22c55e;
                    padding: 8px 13px;
                    border-radius: 4px;
                    font-weight: bold;
                }
            """)
        else:
            self.rclone_button.setStyleSheet("""
                QPushButton {
                    background-color: #54252b;
                    color: #fca5a5;
                    border: 1px solid #ef4444;
                    padding: 8px 13px;
                    border-radius: 4px;
                }
            """)

    def start_rclone(self):
        """Start the configured Rclone mount without owning its app-exit shutdown."""
        if not os.path.isfile(RCLONE_EXE):
            logger.error("Bundled Rclone executable was not found: %s", RCLONE_EXE)
            self.set_rclone_indicator(False, "● Rclone: Not found")
            QMessageBox.critical(
                self,
                "Rclone Error",
                "Cannot find rclone.exe at:\\n\\n" + RCLONE_EXE
            )
            return False

        if not RCLONE_CONFIG.is_file():
            self.set_rclone_indicator(False, "● Rclone: Setup needed")
            QMessageBox.warning(
                self, "Rclone setup required",
                "T2G includes Rclone, but your personal Rclone configuration was not found.\n\n"
                "Create a Google Drive remote named 'gdrive' using Rclone, then restart T2G.\n"
                "Your rclone.conf is not included in the installer and will never be overwritten.\n\n"
                "Expected location:\n" + str(RCLONE_CONFIG)
            )
            return False

        try:
            remote_check = subprocess.run(
                [RCLONE_EXE, "listremotes", "--config", str(RCLONE_CONFIG)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
                universal_newlines=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if remote_check.returncode != 0 or "gdrive:" not in remote_check.stdout.splitlines():
                self.set_rclone_indicator(False, "● Rclone: Remote needed")
                QMessageBox.warning(
                    self, "Google Drive remote not found",
                    "T2G requires an Rclone remote named 'gdrive'.\n"
                    "Please create/configure that remote, then restart T2G.\n\n"
                    "T2G will not modify your Rclone configuration."
                )
                return False
        except Exception as error:
            logger.exception("Could not validate the Rclone configuration.")
            self.set_rclone_indicator(False, "● Rclone: Setup error")
            QMessageBox.warning(self, "Rclone configuration error", str(error))
            return False

        # Avoid launching a second copy if this app's Rclone process is alive.
        if self.rclone_process is not None and self.rclone_process.poll() is None:
            logger.info(
                "Rclone process PID %s is already running; waiting for its mount.",
                self.rclone_process.pid
            )
            self.rclone_timer.start(3000)
            return True

        try:
            os.makedirs(RCLONE_CACHE, exist_ok=True)
            command = [
                RCLONE_EXE,
                "mount",
                "gdrive:",
                "R:",
                "--vfs-cache-mode",
                "full",
                "--cache-dir",
                RCLONE_CACHE,
                "--config",
                str(RCLONE_CONFIG)
            ]

            self.rclone_process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            logger.info("Started Rclone mount process (PID %s).", self.rclone_process.pid)
            self.rclone_attempts = 0
            self.rclone_timer.start(3000)
            self.set_rclone_indicator(False, "● Rclone: Connecting...")
            return True

        except Exception as error:
            logger.exception("Could not start Rclone.")
            self.rclone_process = None
            self.set_rclone_indicator(False, "● Rclone: Error")
            QMessageBox.critical(self, "Rclone Error", str(error))
            return False

    def _uses_rclone_destination(self, torrent):
        """Return True when a torrent writes to the R: mount."""
        path = str(torrent.get("save_path", "")).replace("/", "\\").lower()
        return path.startswith("r:\\")

    def _pause_rclone_torrents_for_recovery(self):
        """Pause active R:-destination torrents and remember them for recovery."""
        for torrent in self.torrents:
            torrent_hash = torrent.get("hash")
            if not self._uses_rclone_destination(torrent):
                continue
            state = torrent.get("status", "")
            if (torrent_hash not in self._rclone_active_torrents and
                    state not in ("Downloading", "Seeding", "Checking")):
                continue
            try:
                torrent["handle"].pause()
                self._resume_after_rclone.add(torrent_hash)
                torrent["status"] = "Paused"
                logger.warning(
                    "Paused torrent '%s' while Rclone was unavailable; it will resume after reconnection.",
                    torrent.get("name", "Unknown")
                )
            except Exception:
                logger.exception(
                    "Could not pause torrent '%s' during Rclone recovery.",
                    torrent.get("name", "Unknown")
                )

    def _resume_rclone_torrents_after_recovery(self):
        """Resume only torrents that were active before the R: mount vanished."""
        if not self._resume_after_rclone:
            return

        resumed = 0
        remaining = set(self._resume_after_rclone)
        for torrent in self.torrents:
            torrent_hash = torrent.get("hash")
            if torrent_hash not in self._resume_after_rclone:
                continue
            if not self._uses_rclone_destination(torrent):
                remaining.discard(torrent_hash)
                continue
            try:
                if not os.path.isdir(torrent.get("save_path", "")):
                    continue
                torrent["handle"].resume()
                torrent["status"] = "Downloading"
                remaining.discard(torrent_hash)
                resumed += 1
                logger.info(
                    "Resumed torrent '%s' after Rclone reconnection.",
                    torrent.get("name", "Unknown")
                )
            except Exception:
                logger.exception(
                    "Could not resume torrent '%s' after Rclone reconnection.",
                    torrent.get("name", "Unknown")
                )

        self._resume_after_rclone = remaining
        if resumed:
            self.statusBar().showMessage(
                "Google Drive reconnected. Resumed {} torrent(s).".format(resumed), 8000
            )
            self.update_downloads()

    def check_rclone_status(self, manual=False):
        r"""Check R:\\Torrent continuously and recover a missing Rclone mount."""
        mount_available = DRIVE_PATH.exists() and DRIVE_PATH.is_dir()

        if mount_available:
            if not getattr(self, "_rclone_mount_was_connected", False):
                logger.info("Rclone Google Drive mount is available at %s.", DRIVE_PATH)
            self._rclone_mount_was_connected = True
            self.rclone_attempts = 0
            self.set_rclone_indicator(True, "● Rclone Connected")
            self.statusBar().showMessage(
                "Torrent engine: Running | Google Drive: Connected"
            )

            # Restore saved torrents only after the drive is mounted.
            if not self.restore_attempted:
                self.restore_attempted = True
                self.restore_saved_torrents()

            # The mount is usable again. Resume only R:-destination torrents
            # that were active when the disconnection was detected; manually
            # paused torrents remain paused.
            self._resume_rclone_torrents_after_recovery()
            return

        if getattr(self, "_rclone_mount_was_connected", False):
            logger.warning("Rclone mount disappeared: %s", DRIVE_PATH)
            self._pause_rclone_torrents_for_recovery()
            self._rclone_mount_was_connected = False

        self.set_rclone_indicator(False, "● Rclone: Disconnected")

        if not self.app_settings.get("auto_start_rclone", True):
            self.set_rclone_indicator(False, "● Rclone: Not started")
            if manual:
                answer = QMessageBox.question(
                    self, "Start Rclone?",
                    "Automatic Rclone startup is disabled. Start Rclone now?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
                )
                if answer == QMessageBox.Yes:
                    self.start_rclone()
            return

        # If the process exited (for example, after taskkill), clear the stale
        # Popen handle and launch a replacement immediately.
        if self.rclone_process is None or self.rclone_process.poll() is not None:
            if self.rclone_process is not None:
                logger.warning(
                    "Previous Rclone process has exited (return code %s).",
                    self.rclone_process.returncode
                )
                self.rclone_process = None
            self.rclone_attempts = 0
            self.start_rclone()
            return

        # The process is alive but R:\\Torrent is still missing. Allow time
        # for a normal mount startup; if it remains unavailable for 60 seconds,
        # restart the owned process and retry. This also handles a stuck mount.
        self.rclone_attempts += 1
        self.set_rclone_indicator(False, "● Rclone: Connecting...")

        if self.rclone_attempts >= 20:
            logger.warning(
                "Rclone process PID %s is alive but the mount is unavailable; restarting it.",
                self.rclone_process.pid
            )
            try:
                self.rclone_process.terminate()
                try:
                    self.rclone_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.rclone_process.kill()
                    self.rclone_process.wait(timeout=5)
            except Exception:
                logger.exception("Could not stop the unresponsive Rclone process.")

            self.rclone_process = None
            self.rclone_attempts = 0
            self.start_rclone()

        if manual and not mount_available:
            self.statusBar().showMessage(
                "Google Drive is not mounted yet. Rclone recovery is being attempted."
            )

    # SOUND PLAYBACK
    # --------------------------------------------------

    def play_sound_file(self, filename):
        """Play a WAV file asynchronously from the application folder."""
        sound_path = Path(__file__).resolve().parent / filename
        if not sound_path.is_file():
            self.statusBar().showMessage(
                "Sound file not found: {}".format(filename), 5000
            )
            return

        try:
            # winsound is included with Python on Windows and supports
            # asynchronous WAV playback without an extra dependency.
            import winsound
            winsound.PlaySound(
                str(sound_path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
            )
        except Exception as error:
            self.statusBar().showMessage(
                "Could not play sound: {}".format(error), 5000
            )

    def play_startup_sound(self):
        if self.app_settings.get("play_startup_sound", False):
            self.play_sound_file(str(RESOURCE_DIR / "Jarvis_appopen.wav"))

    def play_download_complete_sound(self):
        if self.app_settings.get("play_download_complete_sound", False):
            self.play_sound_file(str(RESOURCE_DIR / "Jarvis_Download.wav"))

    # --------------------------------------------------
    # APPLICATION SETTINGS
    # --------------------------------------------------

    def load_app_settings(self):
        defaults = {
            "start_with_windows": False,
            "auto_start_rclone": True,
            "minimize_to_tray": True,
            "show_tray_notifications": True,
            "launch_minimized": False,
            "play_startup_sound": False,
            "play_download_complete_sound": False,
            "theme": "default"
        }
        try:
            if self.settings_file.exists():
                with open(str(self.settings_file), "r", encoding="utf-8") as source:
                    saved = json.load(source)
                if isinstance(saved, dict):
                    for key, default_value in defaults.items():
                        value = saved.get(key, default_value)
                        if isinstance(default_value, bool):
                            defaults[key] = bool(value)
                        elif key == "theme" and value in ("default", "opaque_glass", "opaque_glass_1", "opaque_glass_2"):
                            defaults[key] = value
        except Exception:
            pass
        return defaults

    def save_app_settings(self):
        try:
            self.registry_dir.mkdir(parents=True, exist_ok=True)
            temp_path = str(self.settings_file) + ".tmp"
            with open(temp_path, "w", encoding="utf-8") as output:
                json.dump(self.app_settings, output, indent=2)
            os.replace(temp_path, str(self.settings_file))
        except Exception as error:
            QMessageBox.warning(self, "Settings", "Could not save settings:\n{}".format(error))

    def set_windows_startup(self, enabled):
        if os.name != "nt":
            if enabled:
                raise RuntimeError("Windows startup can only be configured on Windows.")
            return
        import winreg
        run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "TorrentToGDrive"
        if enabled:
            script_path = os.path.abspath(sys.argv[0])
            python_exe = sys.executable
            pythonw = os.path.join(os.path.dirname(python_exe), "pythonw.exe")
            if os.path.isfile(pythonw):
                python_exe = pythonw
            command = '"{}" "{}"'.format(python_exe, script_path)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as key:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, command)
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                pass

    def open_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Torrent to GDrive Settings")
        dialog.setMinimumWidth(460)
        layout = QVBoxLayout(dialog)

        heading = QLabel("Application Settings")
        heading.setStyleSheet("font-size: 14pt; font-weight: bold; padding: 4px;")
        layout.addWidget(heading)

        startup_group = QGroupBox("Startup")
        startup_layout = QVBoxLayout(startup_group)
        start_windows = QCheckBox("Start Torrent to GDrive when Windows starts")
        start_windows.setChecked(self.app_settings.get("start_with_windows", False))
        start_windows.setToolTip("Off by default. Enable this to launch the application at Windows sign-in.")
        startup_layout.addWidget(start_windows)
        auto_rclone = QCheckBox("Start Rclone automatically when the application starts")
        auto_rclone.setChecked(self.app_settings.get("auto_start_rclone", True))
        auto_rclone.setToolTip("Recommended: keeps the Google Drive mount available automatically.")
        startup_layout.addWidget(auto_rclone)
        layout.addWidget(startup_group)

        tray_group = QGroupBox("System Tray")
        tray_layout = QVBoxLayout(tray_group)
        minimize_to_tray = QCheckBox("Minimise to system tray when clicking X")
        minimize_to_tray.setChecked(self.app_settings.get("minimize_to_tray", True))
        minimize_to_tray.setToolTip("Keeps downloads and seeding running when the main window is closed.")
        tray_layout.addWidget(minimize_to_tray)

        show_notifications = QCheckBox("Show system tray notifications")
        show_notifications.setChecked(self.app_settings.get("show_tray_notifications", True))
        tray_layout.addWidget(show_notifications)

        launch_minimized = QCheckBox("Launch minimised to system tray")
        launch_minimized.setChecked(self.app_settings.get("launch_minimized", False))
        launch_minimized.setToolTip("Starts the app hidden in the tray. Requires the system tray to be available.")
        tray_layout.addWidget(launch_minimized)
        layout.addWidget(tray_group)

        sounds_group = QGroupBox("Sounds")
        sounds_layout = QVBoxLayout(sounds_group)
        startup_sound = QCheckBox("Play sound when the application starts")
        startup_sound.setChecked(self.app_settings.get("play_startup_sound", False))
        startup_sound.setToolTip("Play Jarvis_appopen.wav when the application starts. Keep the WAV file beside main.py.")
        sounds_layout.addWidget(startup_sound)

        download_sound = QCheckBox("Play sound when a download completes")
        download_sound.setChecked(self.app_settings.get("play_download_complete_sound", False))
        download_sound.setToolTip("Play Jarvis_Download.wav when a torrent finishes downloading. Keep the WAV file beside main.py.")
        sounds_layout.addWidget(download_sound)
        layout.addWidget(sounds_group)

        theme_group = QGroupBox("Theme")
        theme_layout = QVBoxLayout(theme_group)
        default_theme = QRadioButton("Default theme")
        opaque_glass_theme1 = QRadioButton("Opaque Glass Theme 1 — Transparent glass")
        opaque_glass_theme2 = QRadioButton("Opaque Glass Theme 2 — Reference glass")
        selected_theme = self.app_settings.get("theme", "default")
        default_theme.setChecked(selected_theme == "default")
        opaque_glass_theme1.setChecked(selected_theme in ("opaque_glass", "opaque_glass_1"))
        opaque_glass_theme2.setChecked(selected_theme == "opaque_glass_2")
        default_theme.setToolTip("The original application appearance.")
        opaque_glass_theme1.setToolTip("A more transparent, alpha-layered version of Opaque Glass Theme 2.")
        opaque_glass_theme2.setToolTip("The original cool blue-grey glass appearance based on the supplied Windows reference image.")
        theme_layout.addWidget(default_theme)
        theme_layout.addWidget(opaque_glass_theme1)
        theme_layout.addWidget(opaque_glass_theme2)
        layout.addWidget(theme_group)

        note = QLabel(
            "Windows startup is off by default. Rclone auto-start and minimise-to-tray are on by default. "
            "The selected JARVIS sounds play when enabled. Choose between a more transparent glass style (Theme 1) and the original reference glass style (Theme 2)."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #637484; padding: 4px;")
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec_() != QDialog.Accepted:
            return

        new_startup = start_windows.isChecked()
        new_auto_rclone = auto_rclone.isChecked()
        new_minimize_to_tray = minimize_to_tray.isChecked()
        new_show_notifications = show_notifications.isChecked()
        new_launch_minimized = launch_minimized.isChecked()
        new_startup_sound = startup_sound.isChecked()
        new_download_sound = download_sound.isChecked()
        if opaque_glass_theme1.isChecked():
            new_theme = "opaque_glass_1"
        elif opaque_glass_theme2.isChecked():
            new_theme = "opaque_glass_2"
        else:
            new_theme = "default"
        try:
            if new_startup != self.app_settings.get("start_with_windows", False):
                self.set_windows_startup(new_startup)
        except Exception as error:
            QMessageBox.critical(self, "Windows Startup Setting", str(error))
            return

        rclone_was_enabled = self.app_settings.get("auto_start_rclone", True)
        self.app_settings["start_with_windows"] = new_startup
        self.app_settings["auto_start_rclone"] = new_auto_rclone
        self.app_settings["minimize_to_tray"] = new_minimize_to_tray
        self.app_settings["show_tray_notifications"] = new_show_notifications
        self.app_settings["launch_minimized"] = new_launch_minimized
        self.app_settings["play_startup_sound"] = new_startup_sound
        self.app_settings["play_download_complete_sound"] = new_download_sound
        old_theme = self.app_settings.get("theme", "default")
        self.app_settings["theme"] = new_theme
        self.save_app_settings()
        if new_theme != old_theme:
            self.setup_style()

        if new_auto_rclone and not rclone_was_enabled:
            self.rclone_attempts = 0
            self.check_rclone_status()
        elif not new_auto_rclone:
            self.rclone_timer.stop()
            self.set_rclone_indicator(False, "● Rclone: Auto-start Off")

    # --------------------------------------------------
    # SIZE AND ETA FORMATTING
    # --------------------------------------------------

    def format_size(self, size):

        units = ["B", "KB", "MB", "GB", "TB"]

        size = float(size)

        for unit in units:

            if size < 1024:
                return "{:.2f} {}".format(size, unit)

            size /= 1024

        return "{:.2f} TB".format(size)

    def format_eta(self, seconds):

        if seconds < 0 or seconds > 315360000:
            return "--"

        seconds = int(seconds)

        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60

        return "{:02d}:{:02d}:{:02d}".format(
            hours, minutes, secs
        )

    # --------------------------------------------------
    # ADD TORRENT AND START SESSION
    # --------------------------------------------------

    def choose_download_destination(self):
        """Ask where this torrent should be saved; Rclone is the default."""
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Download Location")
        dialog.setText("Choose where to save this torrent.")

        rclone_button = dialog.addButton(
            "Rclone Google Drive (R:\\Torrent)", QMessageBox.AcceptRole
        )
        local_button = dialog.addButton(
            "Choose local folder...", QMessageBox.ActionRole
        )
        dialog.addButton("Cancel", QMessageBox.RejectRole)
        dialog.setDefaultButton(rclone_button)
        dialog.exec_()

        selected = dialog.clickedButton()

        if selected is rclone_button:
            if not DRIVE_PATH.exists() or not DRIVE_PATH.is_dir():
                QMessageBox.warning(
                    self, "Google Drive Not Connected",
                    "Rclone drive R:\\ is not currently available. "
                    "Please wait for it to mount, or choose a local folder."
                )
                return None
            return str(DRIVE_PATH)

        if selected is local_button:
            folder = QFileDialog.getExistingDirectory(
                self, "Choose Download Folder", str(Path.home()),
                QFileDialog.ShowDirsOnly
            )
            if not folder:
                return None
            if not os.path.isdir(folder):
                QMessageBox.warning(
                    self, "Invalid Folder",
                    "The selected download folder is not available."
                )
                return None
            return os.path.abspath(folder)

        return None

    def add_torrent(self):

        download_path = self.choose_download_destination()
        if not download_path:
            return


            QMessageBox.warning(
                self,
                "Google Drive Not Connected",
                "Rclone is not connected.\\n"
                "Please wait for Google Drive to mount."
            )

            return

        # Let the user choose how to add the torrent.
        choice_dialog = QMessageBox(self)
        choice_dialog.setWindowTitle("Add Torrent")
        choice_dialog.setText("How would you like to add a torrent?")

        file_button = choice_dialog.addButton(
            "Torrent File", QMessageBox.AcceptRole
        )
        magnet_button = choice_dialog.addButton(
            "Magnet Link", QMessageBox.AcceptRole
        )
        choice_dialog.addButton("Cancel", QMessageBox.RejectRole)

        choice_dialog.exec_()
        selected_button = choice_dialog.clickedButton()

        if selected_button is file_button:

            torrent_path, _ = QFileDialog.getOpenFileName(
                self,
                "Select Torrent File",
                "",
                "Torrent Files (*.torrent)"
            )

            if not torrent_path:
                return

            try:
                torrent_info = lt.torrent_info(torrent_path)
                self.add_torrent_to_session(
                    torrent_info=torrent_info,
                    torrent_path=torrent_path,
                    download_path=download_path
                )

            except Exception as error:
                QMessageBox.critical(
                    self,
                    "Torrent Error",
                    str(error)
                )

        elif selected_button is magnet_button:

            magnet_uri, accepted = QInputDialog.getMultiLineText(
                self,
                "Add Magnet Link",
                "Paste the magnet link below:",
                ""
            )

            if not accepted:
                return

            magnet_uri = magnet_uri.strip()

            if not magnet_uri:
                return

            if not magnet_uri.lower().startswith("magnet:?"):
                QMessageBox.warning(
                    self,
                    "Invalid Magnet Link",
                    "Please paste a valid magnet link beginning with "
                    "'magnet:?'."
                )
                return

            try:
                # Parse the magnet URI and add it to the existing session.
                params = lt.parse_magnet_uri(magnet_uri)
                params.save_path = download_path

                handle = self.session.add_torrent(params)
                torrent_hash = str(handle.info_hash())

                # A duplicate magnet may return the existing session handle.
                # Check before pausing so an existing download is not affected.
                if torrent_hash in self.torrent_hashes:
                    QMessageBox.information(
                        self,
                        "Duplicate Torrent",
                        "This torrent has already been added."
                    )
                    return

                # Start immediately after the user accepts the magnet link.
                # Metadata will be fetched asynchronously from peers/trackers.
                handle.resume()

                # Magnet metadata arrives asynchronously from peers/trackers.
                torrent_name = handle.name() or "Fetching metadata..."
                torrent_data = {
                    "info": None,
                    "handle": handle,
                    "hash": torrent_hash,
                    "name": torrent_name,
                    "size": 0,
                    "files": 0,
                    "path": magnet_uri,
                    "source_type": "magnet",
                    "magnet_uri": magnet_uri,
                    "save_path": download_path,
                    "status": "Downloading"
                }

                self.register_torrent_row(torrent_data)
                self.update_downloads()

                QMessageBox.information(
                    self,
                    "Magnet Link Added",
                    "Magnet link added successfully!\\n\\n"
                    "The torrent has started and will fetch its metadata automatically."
                )

            except Exception as error:
                QMessageBox.critical(
                    self,
                    "Magnet Link Error",
                    str(error)
                )

    def add_torrent_to_session(self, torrent_info, torrent_path, download_path):

        torrent_hash = str(torrent_info.info_hash())

        if torrent_hash in self.torrent_hashes:

            QMessageBox.information(
                self,
                "Duplicate Torrent",
                "This torrent has already been added."
            )

            return

        params = {
            "ti": torrent_info,
            "save_path": download_path
        }

        handle = self.session.add_torrent(params)

        torrent_data = {
            "info": torrent_info,
            "handle": handle,
            "hash": torrent_hash,
            "name": torrent_info.name(),
            "size": torrent_info.total_size(),
            "files": len(torrent_info.files()),
            "path": torrent_path,
            "source_type": "file",
            "torrent_path": torrent_path,
            "save_path": download_path,
            "status": "Downloading"
        }

        self.register_torrent_row(torrent_data)
        handle.resume()
        self.update_downloads()

        QMessageBox.information(
            self,
            "Torrent Added",
            "Torrent added successfully and downloading has started!\\n\\n"
            "Name: {}\\n"
            "Files: {}\\n"
            "Size: {}".format(
                torrent_data["name"],
                torrent_data["files"],
                self.format_size(torrent_data["size"])
            )
        )

    def register_torrent_row(self, torrent_data):

        self.torrents.append(torrent_data)
        self.torrent_hashes.add(torrent_data["hash"])

        row = self.torrent_table.rowCount()
        self.torrent_table.insertRow(row)

        values = [
            str(row + 1),
            torrent_data["name"],
            self.format_size(torrent_data["size"]),
            "0%",
            "Paused",
            "0",
            "0",
            "0 KB/s",
            "--"
        ]

        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignCenter)
            self.torrent_table.setItem(row, column, item)

        progress_bar = QProgressBar()
        progress_bar.setRange(0, 1000)
        progress_bar.setValue(0)
        progress_bar.setFormat("0%")

        self.torrent_table.setCellWidget(row, 3, progress_bar)

        self.torrent_table.selectRow(row)
        self.update_sidebar_counts()
        self.save_torrent_registry()

    # --------------------------------------------------
    # TORRENT PERSISTENCE
    # --------------------------------------------------

    def save_torrent_registry(self):
        """Save torrent source details so the list can be rebuilt after restart."""
        if self.is_restoring:
            return
        records = []
        for torrent in self.torrents:
            source_type = torrent.get("source_type")
            if source_type == "magnet" and torrent.get("magnet_uri"):
                records.append({
                    "type": "magnet",
                    "uri": torrent["magnet_uri"],
                    "hash": torrent.get("hash", ""),
                    "save_path": torrent.get("save_path", str(DRIVE_PATH))
                })
            elif source_type == "file" and torrent.get("torrent_path"):
                records.append({
                    "type": "file",
                    "path": torrent["torrent_path"],
                    "hash": torrent.get("hash", ""),
                    "save_path": torrent.get("save_path", str(DRIVE_PATH))
                })

        try:
            self.registry_dir.mkdir(parents=True, exist_ok=True)
            temporary_file = str(self.registry_file) + ".tmp"
            with open(temporary_file, "w", encoding="utf-8") as output:
                json.dump(records, output, indent=2)
            os.replace(temporary_file, str(self.registry_file))
        except Exception as error:
            self.statusBar().showMessage(
                "Warning: could not save torrent list: {}".format(error)
            )

    def restore_saved_torrents(self):
        """Re-add saved torrents after the Rclone destination becomes available."""
        if not self.registry_file.exists():
            return

        try:
            with open(str(self.registry_file), "r", encoding="utf-8") as source:
                records = json.load(source)
        except Exception as error:
            QMessageBox.warning(
                self, "Torrent Recovery",
                "The saved torrent list could not be read:\n{}".format(error)
            )
            return

        restored = 0
        errors = []
        self.is_restoring = True
        for record in records:
            try:
                download_path = record.get("save_path") or str(DRIVE_PATH)
                if not os.path.isdir(download_path):
                    errors.append("Download folder is unavailable: {}".format(download_path))
                    continue

                if record.get("type") == "magnet":
                    uri = record.get("uri", "")
                    if not uri:
                        continue
                    params = lt.parse_magnet_uri(uri)
                    params.save_path = download_path
                    handle = self.session.add_torrent(params)
                    info = None
                    torrent_hash = str(handle.info_hash())
                    name = handle.name() or "Fetching metadata..."
                    size = 0
                    file_count = 0
                    torrent_data = {
                        "info": info, "handle": handle, "hash": torrent_hash,
                        "name": name, "size": size, "files": file_count,
                        "path": uri, "source_type": "magnet",
                        "magnet_uri": uri, "save_path": download_path, "status": "Paused"
                    }
                elif record.get("type") == "file":
                    torrent_path = record.get("path", "")
                    if not torrent_path or not os.path.isfile(torrent_path):
                        errors.append("Torrent file not found: {}".format(torrent_path))
                        continue
                    info = lt.torrent_info(torrent_path)
                    torrent_hash = str(info.info_hash())
                    params = {"ti": info, "save_path": download_path}
                    handle = self.session.add_torrent(params)
                    torrent_data = {
                        "info": info, "handle": handle, "hash": torrent_hash,
                        "name": info.name(), "size": info.total_size(),
                        "files": len(info.files()), "path": torrent_path,
                        "source_type": "file", "torrent_path": torrent_path,
                        "save_path": download_path, "status": "Paused"
                    }
                else:
                    continue

                if torrent_hash in self.torrent_hashes:
                    continue

                self.register_torrent_row(torrent_data)
                # Resume so libtorrent can check existing pieces and continue
                # incomplete downloads or seed completed ones.
                handle.resume()
                torrent_data["status"] = "Downloading"
                restored += 1
            except Exception as error:
                errors.append(str(error))

        self.is_restoring = False
        self.save_torrent_registry()
        self.update_downloads()
        if restored:
            self.statusBar().showMessage(
                "Restored {} saved torrent(s). Checking existing files...".format(restored)
            )
        if errors:
            QMessageBox.warning(
                self, "Some Torrents Could Not Be Restored",
                "The application restored what it could.\n\n" + "\n".join(errors[:8])
            )

    # --------------------------------------------------
    # START SELECTED TORRENT
    # --------------------------------------------------

    def start_selected(self):

        row = self.torrent_table.currentRow()

        if row < 0:
            QMessageBox.information(
                self,
                "Select Torrent",
                "Please select a torrent first."
            )
            return

        try:

            torrent = self.torrents[row]
            download_path = torrent.get("save_path", str(DRIVE_PATH))
            if not os.path.isdir(download_path):
                QMessageBox.warning(
                    self,
                    "Download Folder Unavailable",
                    "The download folder is not currently available:\\n{}".format(download_path)
                )
                return

            torrent["handle"].resume()

            torrent["status"] = "Downloading"

            self.update_downloads()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Start Error",
                str(error)
            )

    # --------------------------------------------------
    # PAUSE SELECTED TORRENT
    # --------------------------------------------------

    def pause_selected(self):

        row = self.torrent_table.currentRow()

        if row < 0:
            return

        try:

            torrent = self.torrents[row]

            torrent["handle"].pause()
            self._rclone_active_torrents.discard(torrent.get("hash"))
            self._resume_after_rclone.discard(torrent.get("hash"))

            torrent["status"] = "Paused"

            self.update_downloads()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Pause Error",
                str(error)
            )

    # --------------------------------------------------
    # REMOVE SELECTED TORRENT
    # --------------------------------------------------

    def remove_selected(self):

        row = self.torrent_table.currentRow()

        if row < 0:
            return

        torrent = self.torrents[row]

        # The checkbox is deliberately unchecked by default so ordinary
        # removal never deletes downloaded files accidentally.
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Remove Torrent")
        dialog.setText("Remove this torrent from the application?")
        dialog.setInformativeText(
            "Downloaded data will be preserved unless you select the option below."
        )
        delete_data_checkbox = QCheckBox("Delete downloaded data from this torrent folder")
        delete_data_checkbox.setChecked(False)
        dialog.setCheckBox(delete_data_checkbox)
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)

        if dialog.exec_() != QMessageBox.Yes:
            return

        delete_data = delete_data_checkbox.isChecked()

        # Deleting data for a magnet without metadata is unsafe because its
        # complete file list and paths are not yet known.
        torrent_info = torrent.get("info")
        if delete_data and torrent_info is None:
            try:
                status = torrent["handle"].status()
                if status.has_metadata:
                    torrent_info = torrent["handle"].get_torrent_info()
            except Exception:
                torrent_info = None

            if torrent_info is None:
                QMessageBox.warning(
                    self,
                    "Cannot Delete Data",
                    "Torrent metadata is not available yet, so the downloaded "
                    "data cannot be identified safely. Uncheck 'Delete downloaded "
                    "data' to remove only the torrent, or wait for metadata and try again."
                )
                return

        try:
            if delete_data:
                # Use lexical Windows path handling. Path.resolve() may query
                # the filesystem and fail on some WinFSP/Rclone virtual drives.
                save_root = os.path.abspath(torrent.get("save_path", str(DRIVE_PATH)))
                files = torrent_info.files()
                paths_to_delete = []

                for file_index in range(len(files)):
                    relative_path = files.file_path(file_index)
                    relative_path = relative_path.replace("/", os.sep).replace("\\", os.sep)

                    # Reject absolute paths and traversal before joining.
                    if os.path.isabs(relative_path):
                        raise RuntimeError(
                            "A torrent file path is absolute. No downloaded data was deleted."
                        )

                    file_path = os.path.abspath(os.path.join(save_root, relative_path))
                    try:
                        common_root = os.path.commonpath([save_root, file_path])
                    except ValueError:
                        raise RuntimeError(
                            "A torrent file path points outside the selected download folder. "
                            "No downloaded data was deleted."
                        )

                    if os.path.normcase(common_root) != os.path.normcase(save_root):
                        raise RuntimeError(
                            "A torrent file path points outside the selected download folder. "
                            "No downloaded data was deleted."
                        )
                    paths_to_delete.append(file_path)

                self.session.remove_torrent(torrent["handle"])

                # Delete only this torrent's files, not the whole folder or
                # the separate rclone cache directory.
                for file_path in paths_to_delete:
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.remove(file_path)

                # Remove empty subdirectories belonging to this torrent only.
                directories = {os.path.dirname(path) for path in paths_to_delete}
                for directory in sorted(directories, key=len, reverse=True):
                    current = directory
                    while os.path.normcase(current) != os.path.normcase(save_root):
                        try:
                            if os.path.normcase(os.path.commonpath([save_root, current])) != os.path.normcase(save_root):
                                break
                            os.rmdir(current)
                        except (OSError, ValueError):
                            break
                        current = os.path.dirname(current)
            else:
                self.session.remove_torrent(torrent["handle"])

            self.torrent_hashes.discard(torrent["hash"])
            self._rclone_active_torrents.discard(torrent.get("hash"))
            self._resume_after_rclone.discard(torrent.get("hash"))
            self.torrents.pop(row)
            self.torrent_table.removeRow(row)
            self.save_torrent_registry()

            # Refresh serial numbers
            for index in range(len(self.torrents)):
                self.torrent_table.item(index, 0).setText(str(index + 1))

            self.update_sidebar_counts()
            self.general_info.clear()
            self.files_info.clear()
            self.peers_info.clear()
            self.trackers_info.clear()

            if delete_data:
                QMessageBox.information(
                    self,
                    "Torrent Removed",
                    "Torrent removed and its downloaded files were deleted from its download folder."
                )

        except Exception as error:
            QMessageBox.critical(
                self,
                "Remove Error",
                "The torrent could not be fully removed.\n\n" + str(error)
            )

    # --------------------------------------------------
    # LIVE DOWNLOAD MONITORING
    # --------------------------------------------------

    def update_downloads(self):

        for row, torrent in enumerate(self.torrents):

            try:

                status = torrent["handle"].status()

                # Magnet links do not contain torrent metadata initially.
                # Populate the torrent details as soon as metadata arrives.
                if torrent["info"] is None and status.has_metadata:
                    torrent_info = torrent["handle"].get_torrent_info()
                    torrent["info"] = torrent_info
                    torrent["name"] = torrent_info.name()
                    torrent["size"] = torrent_info.total_size()
                    torrent["files"] = len(torrent_info.files())

                    name_item = self.torrent_table.item(row, 1)
                    size_item = self.torrent_table.item(row, 2)

                    if name_item is not None:
                        name_item.setText(torrent["name"])

                    if size_item is not None:
                        size_item.setText(self.format_size(torrent["size"]))

                    if self.torrent_table.currentRow() == row:
                        self.show_torrent_information()

                progress = status.progress
                speed = status.download_rate

                # Play the completion sound only when this torrent transitions
                # from incomplete to complete during this running session.
                # The first status sample is treated as the baseline so already
                # completed torrents restored at startup do not trigger a sound.
                previous_progress = torrent.get("_last_progress")
                if previous_progress is None:
                    torrent["_last_progress"] = progress
                else:
                    if previous_progress < 1.0 and progress >= 1.0:
                        self.play_download_complete_sound()
                    torrent["_last_progress"] = progress

                seeds = status.num_seeds
                peers = status.num_peers

                if status.is_seeding:

                    state = "Seeding"

                elif progress >= 1.0:

                    state = "Completed"

                elif status.paused:

                    state = "Paused"

                else:

                    state = "Downloading"

                torrent["status"] = state

                if self._uses_rclone_destination(torrent):
                    if state in ("Downloading", "Seeding", "Checking"):
                        self._rclone_active_torrents.add(torrent.get("hash"))
                    elif state in ("Completed", "Error"):
                        self._rclone_active_torrents.discard(torrent.get("hash"))
                    # Keep the last-active marker while libtorrent reports
                    # Paused: an I/O failure during an Rclone outage can make
                    # it appear paused before the mount monitor sees the loss.

                # Progress percentage

                progress_percent = progress * 100

                progress_bar = self.torrent_table.cellWidget(
                    row, 3
                )

                if progress_bar is not None:

                    progress_bar.setValue(
                        int(progress * 1000)
                    )

                    progress_bar.setFormat(
                        "{:.1f}%".format(progress_percent)
                    )

                # Download speed

                speed_text = "{:.2f} KB/s".format(
                    speed / 1024
                )

                # ETA

                total_wanted = status.total_wanted

                remaining = max(
                    0, total_wanted - status.total_done
                )

                if speed > 0 and remaining > 0:

                    eta = self.format_eta(
                        remaining / speed
                    )

                elif progress >= 1.0:

                    eta = "Done"

                else:

                    eta = "--"

                values = {
                    4: state,
                    5: str(seeds),
                    6: str(peers),
                    7: speed_text,
                    8: eta
                }

                for column, value in values.items():

                    item = self.torrent_table.item(
                        row, column
                    )

                    if item is not None:
                        item.setText(value)

            except Exception:
                logger.exception("Unexpected error while updating torrent row %s.", row)

        self.update_sidebar_counts()

        if DRIVE_PATH.exists():

            self.set_rclone_indicator(
                True, "● Rclone Connected"
            )

        else:
            self.set_rclone_indicator(
                False, "● Rclone: Disconnected"
            )
            # The regular download refresh also supervises the mount after it
            # was initially connected, so a manual unmount is detected.
            if self.app_settings.get("auto_start_rclone", True):
                self.check_rclone_status()

    # --------------------------------------------------
    # SIDEBAR COUNTS
    # --------------------------------------------------

    def update_sidebar_counts(self):

        counts = {
            "Downloading": 0,
            "Completed": 0,
            "Error": 0,
            "Seeding": 0
        }

        for torrent in self.torrents:

            state = torrent.get("status", "")

            if state in counts:
                counts[state] += 1

        for index, category in enumerate(self.categories):

            self.sidebar.item(index).setText(
                "{}  ({})".format(
                    category,
                    counts[category]
                )
            )

    # --------------------------------------------------
    # TORRENT INFORMATION PANEL
    # --------------------------------------------------

    def show_torrent_information(self):

        row = self.torrent_table.currentRow()

        if row < 0 or row >= len(self.torrents):
            return

        torrent = self.torrents[row]

        self.general_info.setPlainText(
            "Torrent Name: {}\n"
            "Total Size: {}\n"
            "Number of Files: {}\n"
            "Status: {}\n"
            "Download Destination: {}\n".format(
                torrent["name"],
                self.format_size(torrent["size"]),
                torrent["files"],
                torrent["status"],
                torrent.get("save_path", str(DRIVE_PATH))
            )
        )

        if torrent["info"] is None:
            self.files_info.setPlainText(
                "Waiting for magnet metadata.\n"
                "Click Start and wait for the torrent to connect to peers."
            )
            self.trackers_info.setPlainText(
                "Tracker information will be available after metadata is received."
            )
        else:
            file_list = torrent["info"].files()
            file_text = ""

            for index in range(len(file_list)):
                file_name = file_list.file_path(index)
                file_size = file_list.file_size(index)

                file_text += "{} ({})\n".format(
                    file_name,
                    self.format_size(file_size)
                )

            self.files_info.setPlainText(file_text)

            tracker_list = torrent["info"].trackers()
            tracker_text = ""

            for tracker in tracker_list:
                tracker_text += tracker["url"] + "\n"

            self.trackers_info.setPlainText(
                tracker_text if tracker_text else "No trackers listed."
            )

        try:
            status = torrent["handle"].status()

            self.peers_info.setPlainText(
                "Connected Peers: {}\n"
                "Seeders: {}\n"
                "Download Speed: {:.2f} KB/s\n".format(
                    status.num_peers,
                    status.num_seeds,
                    status.download_rate / 1024
                )
            )

        except Exception:
            logger.exception("Could not retrieve selected torrent peer information.")
            self.peers_info.setPlainText(
                "Peer information unavailable."
            )


# --------------------------------------------------
# APPLICATION START
# --------------------------------------------------

if __name__ == "__main__":

    logger.info("Starting Torrent to GDrive.")
    app = QApplication(sys.argv)
    if APP_ICON_PATH.is_file():
        app.setWindowIcon(QIcon(str(APP_ICON_PATH)))

    window = TorrentApp()
    window.show()
    QTimer.singleShot(900, window.play_startup_sound)

    sys.exit(app.exec_())
