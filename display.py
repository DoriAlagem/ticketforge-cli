"""Terminal output helpers (ANSI colors, tables). No third-party dependencies."""
import os
import sys
from datetime import datetime

_USE_COLOR = sys.stdout.isatty() and os.getenv("NO_COLOR") is None

STAGE_COLORS = {"open": "36", "in_progress": "33", "review": "35", "closed": "32"}
STAGE_LABELS = {"open": "Open", "in_progress": "In Progress", "review": "Review", "closed": "Closed"}


def color(text, code):
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else str(text)


def bold(text):
    return color(text, "1")


def header(text):
    line = "=" * 60
    print(f"\n{color(line, '34')}\n  {bold(text)}\n{color(line, '34')}")


def success(text):
    print(color(f"✔ {text}", "32"))


def error(text):
    print(color(f"✘ {text}", "31"))


def warning(text):
    print(color(f"! {text}", "33"))


def info(text):
    print(color(f"→ {text}", "2"))


def stage_badge(stage):
    return color(STAGE_LABELS.get(stage, stage), STAGE_COLORS.get(stage, "0"))


def format_date(iso):
    if not iso:
        return "-"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return iso


def truncate(text, width):
    text = str(text or "")
    return text if len(text) <= width else text[: width - 1] + "…"


def ticket_table(tickets):
    if not tickets:
        info("No tickets found.")
        return
    print(bold(f"{'REF':<9}{'TITLE':<32}{'STAGE':<13}{'CREATED':<16}"))
    print("-" * 70)
    for t in tickets:
        stage = t.get("stage", "")
        # pad based on the plain label so colors don't break alignment
        stage_cell = stage_badge(stage) + " " * (13 - len(STAGE_LABELS.get(stage, stage)))
        ref_cell = color(f"{t.get('ref', ''):<9}", "1;34")
        print(f"{ref_cell}{truncate(t.get('title'), 30):<32}{stage_cell}{format_date(t.get('created')):<16}")


def ticket_details(ticket, custom_field_labels=None):
    labels = custom_field_labels or {}
    rows = [
        ("Ref", color(ticket.get("ref"), "1;34")),
        ("Title", ticket.get("title")),
        ("Description", ticket.get("description") or "-"),
        ("Stage", stage_badge(ticket.get("stage", ""))),
        ("Created", format_date(ticket.get("created"))),
        ("Updated", format_date(ticket.get("updated"))),
    ]
    for name, value in (ticket.get("customFields") or {}).items():
        rows.append((labels.get(name, name), value or "-"))
    width = max(len(label) for label, _ in rows)
    for label, value in rows:
        print(f"  {bold(label.ljust(width))} : {value}")
