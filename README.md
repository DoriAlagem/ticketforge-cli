# TicketForge CLI

An interactive command-line app for managing [TicketForge](https://integrations-assignment-ticketforge.vercel.app)
tickets from the terminal: list, view, create and update tickets, and manage custom fields.

TicketForge has no public API documentation – the API was reverse-engineered from the web app's
network traffic. See **[API_NOTES.md](API_NOTES.md)** for the full findings.

## Requirements

- Python 3.9+
- A TicketForge account (username + password)

## Installation

```bash
git clone https://github.com/DoriAlagem/ticketforge-cli.git && cd ticketforge-cli
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Running

```bash
python main.py
```

On first run the app starts the **setup step**: it asks for the API URL (Enter accepts the default),
username and password (the password is hidden while typing), verifies them with a test request, and saves them to `~/.ticketforge.json`.
You can re-run setup any time from the menu (`s`).

## Features

| Menu               | What it does                                                                                |
| ------------------ | ------------------------------------------------------------------------------------------- |
| 1. List my tickets | Paginated table (5 per page – the server's maximum – `n` for next page) with colored stages |
| 2. View a ticket   | Full details of one ticket, including custom fields                                         |
| 3. Create a ticket | Title, description, custom fields, and dependencies (validated against existing tickets)    |
| 4. Update a ticket | Shows current values; press Enter to keep a field. Stage is chosen from a menu              |
| 5. Custom fields   | List custom fields and add new ones                                                         |
| s. Setup           | Change connection / credentials                                                             |

Other behavior:

- **Rate limits:** on HTTP 429 the app waits until the reset time reported by the API and retries automatically (up to 3 times), and warns when fewer than 5 requests remain in the current window.
- **Custom fields are dynamic:** create/update ask for whatever fields are defined in TicketForge – no code changes needed when a field is added.
- **Error handling:** network errors, bad credentials, invalid input and API errors are shown as clear messages; the app never crashes on a failed request. Ctrl+C exits cleanly.
- **Colors** can be disabled with `NO_COLOR=1`.

## Screenshots

A full run from scratch with a new user, against the real TicketForge API.

**1. Setup** – first run, no saved configuration (password is hidden)
![Setup](screenshots/1-setup.png)

**2. Creating a ticket**
![Create](screenshots/2-create.png)

**3. Listing tickets**
![List](screenshots/3-list.png)

**4. Adding a custom field**
![Custom fields](screenshots/4-custom-fields.png)

**5. Updating a ticket** – stage changed to Review; the new custom field is asked for automatically
![Update](screenshots/5-update.png)

**6. Viewing the updated ticket**
![View](screenshots/6-view.png)

**7. Error handling** – a non-existent ticket shows a clear message instead of crashing
![Error](screenshots/7-error.png)

**8. Unit tests**
![Tests](screenshots/8-tests.png)

## Tests

```bash
python -m pytest
```

Unit tests cover the API client (auth, pagination, payloads, error parsing, rate-limit retry) with HTTP mocked.

## Project structure

| File            | Responsibility                                     |
| --------------- | -------------------------------------------------- |
| `main.py`       | Menu loop, prompts, input validation, setup flow   |
| `api_client.py` | All HTTP calls, error mapping, rate-limit handling |
| `display.py`    | Tables, colors, date formatting                    |
| `config.py`     | Load/save connection settings                      |
| `tests/`        | Unit tests for the API client                      |
| `API_NOTES.md`  | Reverse-engineered API documentation               |
| `screenshots/`  | Screenshots of a real run                          |

## Design decisions

- **API layer separated from the CLI.** `api_client.py` never prompts or prints; `main.py` never builds URLs. This keeps each part simple and makes the client testable without user input.
- **Update fetches the ticket first.** `PUT` requires the full ticket (title is mandatory), so the app loads current values, lets the user change some, and sends everything back.
- **Dependencies are only sent when the user changes them**, because omitting `dependsOn` preserves existing dependencies and the API never returns them.
- **Interactive menu rather than one-shot subcommands**, since the assignment asks for interactive input handling.
- **Password input is hidden** using Python's `getpass`, so it isn't shown on screen during setup.
- **Input is validated before any request is sent** (required fields, `TF-123` ref format, stage menu, dependencies must exist), so bad input never reaches the API.

## Assumptions & limitations

- **Existing dependencies can't be displayed**: the API doesn't return `dependsOn`. Changing dependencies in an update replaces them entirely.
- "List" shows the logged-in user's tickets (`/workitems/mine`) – no endpoint for all users' tickets was found. Access is scoped per user (see the Access control section in [API_NOTES.md](API_NOTES.md)): fetching another user's ticket returns `403 forbidden`.
- Custom fields appear to be per user: a newly registered user starts with no custom fields.
- Credentials are stored in plain text in `~/.ticketforge.json` (file permissions set to owner-only). A production version would use the OS keychain.
- Custom fields are assumed to be text (the only `type` observed).
- No delete endpoint was found in the web app, so tickets and custom fields can't be deleted.

## What I'd improve with more time

- OS keychain for credentials
- Non-interactive subcommands for scripting (e.g. `tf list --stage open`)
- Filtering/search when listing
- Integration tests against a mock server

## AI Disclosure

I used Claude (Anthropic) as an assistant throughout this assignment:

- **API discovery:** I inspected the web app myself with Chrome DevTools and verified the endpoints with `curl`. Claude helped me interpret the captured requests and suggested experiments to run (e.g. testing a partial `PUT`, the pagination cursor parameter, and an empty `dependsOn`).
- **Access-control check:** I decided to probe how the API scopes data across users, using two demo accounts I created. Claude suggested the specific requests to try (a cross-user single-ticket fetch, `/workitems` and `/workitems/all`, and `?all=true`) and helped interpret the results. The findings are in the Access control section of API_NOTES.md.
- **Code:** Claude wrote the initial version of the code, tests and documentation based on my findings. I went through the code with Claude to understand it, ran it against the real TicketForge API, and made changes (hiding the password input, matching the page size to the server's cap of 5).
