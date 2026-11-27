"""TicketForge CLI - manage TicketForge tickets from the terminal.

Run:  python main.py
"""
import getpass
import re
import sys

import display
from api_client import STAGES, APIError, TicketForgeClient
from config import DEFAULT_BASE_URL, load_config, save_config

PAGE_SIZE = 10
REF_PATTERN = re.compile(r"^TF-\d+$")


# ======================= input helpers =======================
def prompt_text(label, default=None, required=True):
    """Ask for text. If a default is given, pressing Enter keeps it."""
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        value = input(f"{label}{suffix}: ").strip()
        if not value and default not in (None, ""):
            return default
        if value or not required:
            return value
        display.error("This field is required.")


def prompt_choice(label, options, default=None):
    """Numbered menu. options: list of (value, label). Returns the chosen value."""
    print(f"{label}:")
    for i, (value, text) in enumerate(options, 1):
        marker = "  (current)" if value == default else ""
        print(f"  {i}. {text}{marker}")
    while True:
        hint = " (Enter to keep current)" if default else ""
        raw = input(f"Choose 1-{len(options)}{hint}: ").strip()
        if not raw and default:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        display.error("Invalid choice.")


def prompt_password(label="Password"):
    """Read a password without echoing it to the screen."""
    while True:
        value = getpass.getpass(f"{label}: ")
        if value:
            return value
        display.error("This field is required.")


def confirm(label, default=False):
    hint = "Y/n" if default else "y/N"
    raw = input(f"{label} ({hint}): ").strip().lower()
    return default if not raw else raw in ("y", "yes")


def prompt_ref(label="Ticket ref (e.g. TF-123)"):
    while True:
        ref = input(f"{label}: ").strip().upper()
        if ref.isdigit():  # allow typing just the number
            ref = f"TF-{ref}"
        if REF_PATTERN.match(ref):
            return ref
        display.error("Invalid ref. Use the format TF-123.")


def prompt_dependencies(client, exclude_ref=None):
    """Show recent tickets and let the user pick dependencies by ref.

    Returns a list of refs (possibly empty).
    """
    recent, _ = client.list_tickets(limit=PAGE_SIZE)
    recent = [t for t in recent if t["ref"] != exclude_ref]
    if recent:
        display.info("Recent tickets:")
        for t in recent:
            print(f"    {t['ref']:<9} {display.truncate(t.get('title'), 40)}")
    while True:
        raw = input("Depends on (comma-separated refs, Enter for none): ").strip()
        if not raw:
            return []
        refs = []
        for part in raw.split(","):
            ref = part.strip().upper()
            if ref.isdigit():
                ref = f"TF-{ref}"
            if ref and ref not in refs:
                refs.append(ref)
        bad_format = [r for r in refs if not REF_PATTERN.match(r)]
        if bad_format:
            display.error(f"Invalid ref format: {', '.join(bad_format)}")
            continue
        if exclude_ref in refs:
            display.error("A ticket can't depend on itself.")
            continue
        missing = [r for r in refs if not ticket_exists(client, r)]
        if missing:
            display.error(f"These tickets don't exist: {', '.join(missing)}")
            continue
        return refs


def ticket_exists(client, ref):
    try:
        client.get_ticket(ref)
        return True
    except APIError as e:
        if e.code == "not_found":
            return False
        raise


def prompt_custom_fields(fields, current=None):
    """Ask for a value for each custom field. Returns {name: value}."""
    current = current or {}
    values = {}
    for field in fields:
        name, label = field["name"], field.get("label") or field["name"]
        value = prompt_text(f"{label} (optional)", default=current.get(name), required=False)
        if value:
            values[name] = value
    return values


# ======================= actions =======================
def action_list(client):
    cursor, page = None, 1
    while True:
        display.info(f"Loading page {page}...")
        tickets, next_cursor = client.list_tickets(limit=PAGE_SIZE, cursor=cursor)
        display.ticket_table(tickets)
        if not next_cursor:
            display.info("End of list.")
            return
        if input("\n[n] next page, [Enter] back to menu: ").strip().lower() != "n":
            return
        cursor, page = next_cursor, page + 1


def action_view(client):
    ref = prompt_ref()
    ticket = client.get_ticket(ref)
    labels = {f["name"]: f.get("label") for f in client.list_custom_fields()}
    display.ticket_details(ticket, labels)


def action_create(client):
    title = prompt_text("Title")
    description = prompt_text("Description")
    fields = client.list_custom_fields()
    custom = prompt_custom_fields(fields) if fields else {}
    depends_on = prompt_dependencies(client)

    ticket = client.create_ticket(title, description, depends_on, custom)
    display.success(f"Created {ticket['ref']}: {ticket['title']}")


def action_update(client):
    ref = prompt_ref()
    ticket = client.get_ticket(ref)
    fields = client.list_custom_fields()
    display.info("Current values:")
    display.ticket_details(ticket, {f["name"]: f.get("label") for f in fields})
    print()
    display.info("Press Enter to keep a value unchanged.")

    title = prompt_text("Title", default=ticket.get("title"))
    description = prompt_text("Description", default=ticket.get("description"))
    stage = prompt_choice(
        "Stage", [(s, display.STAGE_LABELS[s]) for s in STAGES], default=ticket.get("stage")
    )

    custom = (
        prompt_custom_fields(fields, ticket.get("customFields"))
        if fields
        else ticket.get("customFields")
    )

    depends_on = None  # None = leave dependencies untouched
    if confirm("Change dependencies? (this replaces the existing ones)"):
        depends_on = prompt_dependencies(client, exclude_ref=ref)

    updated = client.update_ticket(ref, title, description, stage, depends_on, custom)
    display.success(f"Updated {updated['ref']} (stage: {display.STAGE_LABELS.get(updated['stage'], updated['stage'])})")


def action_custom_fields(client):
    fields = client.list_custom_fields()
    if fields:
        print(display.bold(f"{'NAME':<20}{'LABEL':<25}{'TYPE':<10}"))
        for f in fields:
            print(f"{f['name']:<20}{f.get('label', ''):<25}{f.get('type', ''):<10}")
    else:
        display.info("No custom fields defined yet.")

    if not confirm("\nAdd a new custom field?"):
        return
    while True:
        name = prompt_text("Field name (e.g. priority)").strip()
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
            break
        display.error("Use letters, digits and underscores only (no spaces).")
    if any(f["name"] == name for f in fields):
        display.error(f"A field named '{name}' already exists.")
        return
    label = prompt_text("Display label", default=name.replace("_", " ").title())
    client.create_custom_field(name, label)
    display.success(f"Custom field '{label}' added. You'll be asked for it when creating tickets.")


# ======================= setup =======================
def run_setup():
    display.header("Setup - connect to TicketForge")
    base_url = prompt_text("API base URL", default=DEFAULT_BASE_URL)
    username = prompt_text("Username")
    password = prompt_password()

    client = build_client(base_url, username, password)
    display.info("Checking connection...")
    try:
        client.verify_credentials()
    except APIError as e:
        display.error(f"Could not connect: {e}")
        return None
    save_config(base_url, username, password)
    display.success(f"Connected as '{username}'. Settings saved.")
    return client


def build_client(base_url, username, password):
    def notify(seconds):
        display.warning(f"Rate limit reached. Waiting {seconds:.0f}s before retrying...")

    return TicketForgeClient(base_url, username, password, on_rate_limit=notify)


# ======================= main loop =======================
MENU = {
    "1": ("List my tickets", action_list),
    "2": ("View a ticket", action_view),
    "3": ("Create a ticket", action_create),
    "4": ("Update a ticket", action_update),
    "5": ("Custom fields", action_custom_fields),
}


def main():
    display.header("TicketForge CLI")
    config = load_config()
    if config:
        client = build_client(config["base_url"], config["username"], config["password"])
        display.info(f"Logged in as '{config['username']}'.")
    else:
        display.info("No configuration found - let's set things up.")
        client = None
        while client is None:
            client = run_setup()
            if client is None and not confirm("Try again?", default=True):
                return

    while True:
        print()
        for key, (label, _) in MENU.items():
            print(f"  {key}. {label}")
        print("  s. Setup (change connection)")
        print("  q. Quit")
        choice = input("\nChoose an option: ").strip().lower()

        if not choice:
            continue
        if choice in ("q", "quit", "exit"):
            print("Goodbye!")
            return
        if choice == "s":
            client = run_setup() or client
            continue
        if choice not in MENU:
            display.error("Invalid choice, try again.")
            continue

        label, action = MENU[choice]
        display.header(label)
        try:
            action(client)
        except APIError as e:
            display.error(str(e))

        if client.rate_limit_remaining is not None and client.rate_limit_remaining < 5:
            display.warning(f"Only {client.rate_limit_remaining} API requests left this minute.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
        sys.exit(0)