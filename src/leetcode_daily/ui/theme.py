"""LeetCode-inspired dark and light QSS themes with explicit palette tokens."""

from __future__ import annotations

DARK_TOKENS = {
    "bg_primary": "#0D0D0D",
    "bg_secondary": "#191919",
    "bg_elevated": "#222222",
    "accent": "#FFA116",
    "accent_hover": "#FFB340",
    "accent_pressed": "#E08900",
    "success": "#2CBB5D",
    "danger": "#EF4743",
    "warning": "#FFC01E",
    "text_primary": "#F5F5F5",
    "text_secondary": "#A0A0A0",
    "border": "#303030",
    "border_strong": "#444444",
}

LIGHT_TOKENS = {
    "bg_primary": "#F5F6F8",
    "bg_secondary": "#FFFFFF",
    "bg_elevated": "#ECEEF2",
    "accent": "#E68A00",
    "accent_hover": "#FFA116",
    "accent_pressed": "#C77700",
    "success": "#1E9E4A",
    "danger": "#D93834",
    "warning": "#B88400",
    "text_primary": "#1A1A1A",
    "text_secondary": "#5F6368",
    "border": "#D8DCE2",
    "border_strong": "#BDC3CC",
}


def get_tokens(theme: str = "dark") -> dict[str, str]:
    return LIGHT_TOKENS if theme == "light" else DARK_TOKENS


def build_stylesheet(theme: str = "dark") -> str:
    t = get_tokens(theme)
    return f"""
    QWidget {{
        background-color: {t["bg_primary"]};
        color: {t["text_primary"]};
        font-family: "Segoe UI", "Inter", system-ui, sans-serif;
        font-size: 13px;
    }}

    QDialog, QMainWindow {{
        background-color: {t["bg_primary"]};
    }}

    QFrame#Card, QFrame#Surface {{
        background-color: {t["bg_secondary"]};
        border: 1px solid {t["border"]};
        border-radius: 12px;
    }}

    QFrame#ElevatedCard {{
        background-color: {t["bg_elevated"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
    }}

    QFrame#ReminderRoot {{
        background-color: {t["bg_secondary"]};
        border: 1px solid {t["border_strong"]};
        border-radius: 14px;
    }}

    QFrame#ReminderRoot[state="success"] {{
        border: 1px solid {t["success"]};
    }}

    QFrame#ReminderRoot[state="unavailable"] {{
        border: 1px solid {t["warning"]};
    }}

    QFrame#ReminderRoot[state="overdue"] {{
        border: 1px solid {t["danger"]};
    }}

    QLabel {{
        background-color: transparent;
        color: {t["text_primary"]};
    }}

    QLabel#Muted {{
        color: {t["text_secondary"]};
        font-size: 12px;
    }}

    QLabel#Headline {{
        font-size: 18px;
        font-weight: 700;
        color: {t["text_primary"]};
    }}

    QLabel#StatValue {{
        font-size: 24px;
        font-weight: 700;
        color: {t["text_primary"]};
    }}

    QLabel#AccentValue {{
        font-size: 24px;
        font-weight: 700;
        color: {t["accent"]};
    }}

    QLabel#SuccessValue {{
        font-size: 24px;
        font-weight: 700;
        color: {t["success"]};
    }}

    QLabel#Badge {{
        background-color: {t["bg_elevated"]};
        color: {t["text_secondary"]};
        border: 1px solid {t["border"]};
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    QLabel#BadgeAccent {{
        background-color: rgba(255, 161, 22, 0.14);
        color: {t["accent"]};
        border: 1px solid {t["accent"]};
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    QLabel#BadgeSuccess {{
        background-color: rgba(44, 187, 93, 0.14);
        color: {t["success"]};
        border: 1px solid {t["success"]};
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    QLabel#BadgeDanger {{
        background-color: rgba(239, 71, 67, 0.14);
        color: {t["danger"]};
        border: 1px solid {t["danger"]};
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    QPushButton {{
        background-color: {t["bg_elevated"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 600;
    }}

    QPushButton:hover {{
        background-color: {t["border"]};
        border-color: {t["border_strong"]};
    }}

    QPushButton:pressed {{
        background-color: {t["bg_primary"]};
    }}

    QPushButton:disabled {{
        color: {t["text_secondary"]};
        opacity: 0.6;
    }}

    QPushButton#PrimaryButton {{
        background-color: {t["accent"]};
        color: #0D0D0D;
        border: none;
        font-weight: 700;
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: {t["accent_hover"]};
    }}

    QPushButton#PrimaryButton:pressed {{
        background-color: {t["accent_pressed"]};
    }}

    QPushButton#DangerButton {{
        background-color: transparent;
        color: {t["danger"]};
        border: 1px solid {t["danger"]};
    }}

    QPushButton#DangerButton:hover {{
        background-color: rgba(239, 71, 67, 0.15);
    }}

    QPushButton#GhostIconButton {{
        background-color: transparent;
        color: {t["text_secondary"]};
        border: none;
        border-radius: 6px;
        padding: 4px 8px;
        font-weight: 600;
    }}

    QPushButton#GhostIconButton:hover {{
        background-color: {t["bg_elevated"]};
        color: {t["text_primary"]};
    }}

    QLineEdit, QSpinBox, QTimeEdit, QComboBox {{
        background-color: {t["bg_elevated"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 6px 10px;
    }}

    QLineEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{
        border-color: {t["accent"]};
    }}

    QProgressBar {{
        background-color: {t["bg_elevated"]};
        border: 1px solid {t["border"]};
        border-radius: 5px;
        height: 8px;
        text-align: center;
    }}

    QProgressBar::chunk {{
        background-color: {t["accent"]};
        border-radius: 4px;
    }}

    QProgressBar[state="success"]::chunk {{
        background-color: {t["success"]};
    }}

    QTableWidget {{
        background-color: {t["bg_secondary"]};
        alternate-background-color: {t["bg_elevated"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
        gridline-color: {t["border"]};
    }}

    QHeaderView::section {{
        background-color: {t["bg_elevated"]};
        color: {t["text_secondary"]};
        border: none;
        border-bottom: 1px solid {t["border"]};
        padding: 6px 10px;
        font-weight: 600;
    }}

    QMenu {{
        background-color: {t["bg_secondary"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border_strong"]};
        border-radius: 8px;
        padding: 6px;
    }}

    QMenu::item {{
        padding: 6px 22px 6px 12px;
        border-radius: 6px;
    }}

    QMenu::item:selected {{
        background-color: {t["bg_elevated"]};
        color: {t["accent"]};
    }}

    QMenu::separator {{
        height: 1px;
        background-color: {t["border"]};
        margin: 4px 8px;
    }}

    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    """
