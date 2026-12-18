"""Design tokens and style sheet. One dark theme: the tool is used backstage and at front of house.

Every colour, size and spacing of the interface comes from here. Widgets use the semantic names, never a literal.
Neutral graphite surfaces, one accent for action, focus and selection; green, amber and red only for real states.
"""
import sys

# -- colour ---------------------------------------------------------------------------------------
WINDOW = "#1d1e20"        # page background
SURFACE = "#242528"       # inputs, lists, menus, status bar
CONTROL = "#303135"       # buttons and other controls
CONTROL_HOVER = "#393a3f"
CONTROL_PRESSED = "#2a2b2e"
LINE = "#3a3b3f"          # separators and control borders
TEXT = "#e4e4e6"
TEXT_SECONDARY = "#a3a4a9"
TEXT_DISABLED = "#6d6e73"
ACCENT = "#4b8bd4"        # primary action, focus, selection
ACCENT_HOVER = "#5797e0"
ACCENT_PRESSED = "#3f7cc2"
ON_ACCENT = "#ffffff"
SELECTION = "#2c4766"     # selected rows and text

GREEN, AMBER, RED, NEUTRAL = "#4fb36d", "#d7a23f", "#e0574f", "#7c7d82"
STATUS = {"ok": GREEN, "warning": AMBER, "blocked": RED, "pending": NEUTRAL, "checking": NEUTRAL, "neutral": NEUTRAL}
STATUS_WORD = {"ok": "Passed", "warning": "Warning", "blocked": "Failed", "pending": "Pending", "checking": "Checking…",
               "neutral": ""}

# -- type -----------------------------------------------------------------------------------------
# Native family; sizes in logical pixels, so they scale with the display setting.
WINDOWS = sys.platform == "win32"
FONT_FAMILY = "Segoe UI" if WINDOWS else None          # None: the system font of the platform
FONT = 12 if WINDOWS else 13                           # interface text
FONT_SMALL = 11 if WINDOWS else 12                     # secondary and technical text
FONT_TITLE = 15                                        # device name, page title
FONT_SECTION = 14                                      # section titles
WEIGHT_TITLE = 600

# -- geometry: 4 px grid --------------------------------------------------------------------------
S1, S2, S3, S4, S6 = 4, 8, 12, 16, 24
MARGIN = S4               # page edges
CONTROL_HEIGHT = 28
BORDER = 1
RADIUS = 3
MARK = 10                 # status indicator
ACTION_BAR = 52           # height of the bottom bar of every page

QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QDialog, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {WINDOW}; border: none; }}
QFrame#line {{ background: {LINE}; border: none; }}
QWidget#actionbar {{ background: {WINDOW}; }}
QLabel {{ background: transparent; }}
QLabel[role="secondary"] {{ color: {TEXT_SECONDARY}; font-size: {FONT_SMALL}px; }}
QLabel[role="muted"] {{ color: {TEXT_SECONDARY}; }}
QLabel[role="title"] {{ font-size: {FONT_TITLE}px; font-weight: {WEIGHT_TITLE}; }}
QLabel[role="section"] {{ font-size: {FONT_SECTION}px; font-weight: {WEIGHT_TITLE}; }}
QLabel[role="key"] {{ color: {TEXT_SECONDARY}; }}
QLabel[role="ok"] {{ color: {GREEN}; }}
QLabel[role="warning"] {{ color: {AMBER}; }}
QLabel[role="blocked"] {{ color: {RED}; }}
QLabel[role="pending"], QLabel[role="checking"], QLabel[role="neutral"] {{ color: {TEXT_SECONDARY}; }}

QPushButton {{ background: {CONTROL}; border: {BORDER}px solid {LINE}; border-radius: {RADIUS}px; padding: 0 {S3}px;
    min-height: {CONTROL_HEIGHT - 2 * BORDER}px; min-width: 64px; }}
QPushButton:hover {{ background: {CONTROL_HOVER}; }}
QPushButton:pressed {{ background: {CONTROL_PRESSED}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_DISABLED}; background: {SURFACE}; border-color: {SURFACE}; }}
QPushButton[role="primary"] {{ background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT}; min-width: 120px; }}
QPushButton[role="primary"]:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton[role="primary"]:pressed {{ background: {ACCENT_PRESSED}; }}
QPushButton[role="primary"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="primary"]:disabled {{ background: {SURFACE}; border-color: {LINE}; color: {TEXT_DISABLED}; }}
QPushButton[role="danger"]:!disabled {{ background: #8f3833; border-color: #8f3833; color: {ON_ACCENT}; }}
QPushButton[role="danger"]:hover {{ background: #a0403a; }}
QPushButton[role="danger"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="link"] {{ background: transparent; border: {BORDER}px solid transparent; color: {ACCENT}; padding: 0 {S1}px;
    min-width: 0; }}
QPushButton[role="link"]:hover {{ color: {ACCENT_HOVER}; text-decoration: underline; }}
QPushButton[role="link"]:focus {{ border-color: {ACCENT}; }}

QRadioButton, QCheckBox {{ spacing: {S2}px; background: transparent; min-height: 22px; }}
QRadioButton:disabled, QCheckBox:disabled {{ color: {TEXT_DISABLED}; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border: {BORDER}px solid {TEXT_SECONDARY}; border-radius: 8px;
    background: {SURFACE}; }}
QRadioButton::indicator:checked {{ border: 4px solid {ACCENT}; background: {ON_ACCENT}; width: 8px; height: 8px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: {BORDER}px solid {TEXT_SECONDARY}; border-radius: 2px;
    background: {SURFACE}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url(%CHECK%); }}
QRadioButton:focus, QCheckBox:focus {{ outline: none; }}
QRadioButton:focus::indicator, QCheckBox:focus::indicator {{ border-color: {ACCENT}; }}

QProgressBar {{ background: {SURFACE}; border: {BORDER}px solid {LINE}; border-radius: {RADIUS}px; max-height: 8px;
    min-height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}
QPlainTextEdit, QTextBrowser, QTreeWidget {{ background: {SURFACE}; border: {BORDER}px solid {LINE}; border-radius: {RADIUS}px;
    selection-background-color: {SELECTION}; alternate-background-color: #27282b; }}
QPlainTextEdit:focus, QTextBrowser:focus, QTreeWidget:focus {{ border-color: {ACCENT}; }}
QTreeWidget::item {{ padding: 2px; }}
QHeaderView::section {{ background: {SURFACE}; border: none; border-bottom: {BORDER}px solid {LINE}; padding: {S1}px {S2}px;
    color: {TEXT_SECONDARY}; }}
QTabWidget::pane {{ border: none; border-top: {BORDER}px solid {LINE}; top: -1px; }}
QTabBar::tab {{ padding: {S1 + 2}px {S3}px; background: transparent; color: {TEXT_SECONDARY}; border: none;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:focus {{ background: {CONTROL}; }}
QComboBox {{ background: {CONTROL}; border: {BORDER}px solid {LINE}; border-radius: {RADIUS}px; padding: 0 {S2}px;
    min-height: {CONTROL_HEIGHT - 2 * BORDER}px; }}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {SELECTION}; }}

QMenuBar {{ background: {WINDOW}; border-bottom: {BORDER}px solid {LINE}; }}
QMenuBar::item {{ background: transparent; padding: {S1}px {S2}px; }}
QMenuBar::item:selected {{ background: {CONTROL}; }}
QMenuBar::item:disabled {{ color: {TEXT_DISABLED}; }}
QMenu {{ background: {SURFACE}; border: {BORDER}px solid {LINE}; padding: {S1}px 0; }}
QMenu::item {{ padding: {S1}px {S6}px {S1}px {S4}px; }}
QMenu::item:selected {{ background: {SELECTION}; }}
QMenu::item:disabled {{ color: {TEXT_DISABLED}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: {S1}px 0; }}
QStatusBar {{ background: {SURFACE}; border-top: {BORDER}px solid {LINE}; color: {TEXT_SECONDARY}; font-size: {FONT_SMALL}px; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {TEXT_SECONDARY}; font-size: {FONT_SMALL}px; padding: 0 {S2}px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; padding-left: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 3px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; padding-top: 2px; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; }}
QToolTip {{ background: {SURFACE}; color: {TEXT}; border: {BORDER}px solid {LINE}; padding: {S1}px; }}
"""
