"""Colours and style sheet. One dark theme: the tool is used backstage and at front of house."""
BG, PANEL, RAISED, LINE = "#171b20", "#1f242c", "#2a313b", "#323a45"
TEXT, MUTED = "#eceef1", "#a9b0ba"
ACCENT, SELECTED, ACTION = "#7aa7f8", "#202f42", "#2f5698"
GREEN, AMBER, RED = "#5fd08a", "#e9b44c", "#f47c72"
STATUS = {"ok": GREEN, "warning": AMBER, "blocked": RED, "off": "#66727a"}

QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QDialog, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; border: none; }}
QFrame#line {{ background: {LINE}; border: none; }}
QFrame#panel {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}
QFrame#notice {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; }}
QLabel {{ background: transparent; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="title"] {{ font-size: 20px; font-weight: 600; }}
QLabel[role="section"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="caps"] {{ font-size: 12px; color: {MUTED}; }}
QLabel[role="pill-on"] {{ color: {GREEN}; background: #1a3326; border-radius: 9px; padding: 1px 9px; }}
QLabel[role="pill-off"] {{ color: {MUTED}; background: {RAISED}; border-radius: 9px; padding: 1px 9px; }}
QLabel[role="pill-bad"] {{ color: {RED}; background: #3a2423; border-radius: 9px; padding: 1px 9px; }}
QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 8px 14px; min-height: 18px; }}
QPushButton:hover {{ background: #333c48; }}
QAbstractScrollArea::corner {{ background: transparent; }}
QPushButton:pressed {{ background: {PANEL}; }}
QPushButton:focus {{ border: 2px solid {TEXT}; padding: 7px 13px; }}
QPushButton:disabled {{ color: #77838b; background: {PANEL}; }}
QPushButton[role="primary"] {{ background: {ACTION}; color: white; border-color: {ACTION}; font-size: 15px; font-weight: 600;
    min-height: 26px; border-radius: 8px; }}
QPushButton[role="primary"]:hover {{ background: #3a66b0; }}
QPushButton[role="primary"]:focus {{ border: 2px solid {TEXT}; }}
QPushButton[role="primary"]:disabled {{ background: {RAISED}; color: #8b969d; border-color: {LINE}; }}
QPushButton[role="link"] {{ background: transparent; border: 1px solid transparent; color: {MUTED}; padding: 4px 6px; }}
QPushButton[role="link"]:hover {{ color: {TEXT}; }}
QPushButton[role="fix"] {{ background: transparent; border: 1px solid transparent; color: {ACCENT}; padding: 3px 4px; }}
QPushButton[role="fix"]:hover {{ color: {TEXT}; }}
QPushButton[role="fix"]:focus {{ border: 1px solid {TEXT}; }}
QPushButton[role="link"]:focus {{ border: 1px solid {TEXT}; }}
QCheckBox {{ spacing: 10px; padding: 4px 2px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {MUTED}; border-radius: 4px; background: {BG}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url(%CHECK%); }}
QCheckBox:focus {{ border: 1px solid {TEXT}; border-radius: 4px; padding: 3px 1px; }}
QProgressBar {{ background: {BG}; border: 1px solid {LINE}; border-radius: 6px; height: 14px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
QPlainTextEdit, QTextBrowser, QTreeWidget {{ background: {BG}; border: 1px solid {LINE}; border-radius: 6px;
    selection-background-color: {ACTION}; alternate-background-color: {PANEL}; }}
QTreeWidget::item, QListWidget::item {{ padding: 3px; }}
QHeaderView::section {{ background: {PANEL}; border: none; border-bottom: 1px solid {LINE}; padding: 5px; color: {MUTED}; }}
QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 6px; top: -1px; background: {PANEL}; }}
QTabBar::tab {{ padding: 8px 8px; background: transparent; color: {MUTED}; border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar QToolButton {{ background: {RAISED}; border: 1px solid {LINE}; }}
QTabBar::tab:focus {{ background: {RAISED}; }}
QComboBox {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 10px; }}
QComboBox:focus {{ border-color: {TEXT}; }}
QComboBox QAbstractItemView {{ background: {RAISED}; selection-background-color: {ACTION}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; padding-left: 6px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 3px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; padding-top: 6px; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""
