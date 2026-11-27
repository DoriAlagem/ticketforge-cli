# TicketForge API – Reverse-Engineering Notes

TicketForge has no public docs. Everything below was discovered by inspecting the web app's
network traffic in Chrome DevTools (Network → Fetch/XHR, "Copy as cURL") and then verifying
each request independently with `curl`.

**Base URL:** `https://integrations-assignment-ticketforge.vercel.app/api/tforge`

## Authentication

HTTP **Basic Auth** – the web app sends `Authorization: Basic base64(username:password)` on every request.
No login/token endpoint is needed for the API.

## Endpoints

| Method | Path                             | Purpose                                        |
| ------ | -------------------------------- | ---------------------------------------------- |
| GET    | `/workitems/mine?limit=&cursor=` | List the current user's tickets (newest first) |
| GET    | `/workitem/{ref}`                | Get a single ticket                            |
| POST   | `/workitem/publish`              | Create a ticket                                |
| PUT    | `/workitem/{ref}`                | Update a ticket                                |
| GET    | `/custom-fields`                 | List custom field definitions                  |
| POST   | `/custom-fields`                 | Create a custom field                          |

Note the inconsistency: the list endpoint is plural (`workitems`), the others are singular (`workitem`).
Requesting `/workitem/mine` returns `not_found` because `mine` is treated as a ticket ref.

### Ticket object

```json
{
  "ref": "TF-841",
  "title": "test3",
  "description": "33",
  "stage": "open",
  "created": "2026-11-27T07:36:10.162Z",
  "updated": "2026-11-27T07:36:10.162Z",
  "customFields": { "priority": "3" }
}
```

- `customFields` is only present when the ticket has values.
- `dependsOn` is **never returned** by the API. The web UI does show dependencies, probably via
  Next.js server-rendered pages (the `?_rsc=` requests) rather than the JSON API.
- The ticket page in the UI shows `Owner: admin`, and `/workitems/mine` returns the tickets created by the authenticated user.

### Stages

`open` | `in_progress` | `review` | `closed` (UI labels: Open, In Progress, Review, Closed)

### List – `GET /workitems/mine`

```json
{
  "workitems": [ ... ],
  "pagination": {"limit": 2, "hasMore": true, "nextCursor": "2026-11-27T07:14:28.231Z:cmwyn..."}
}
```

Cursor-based pagination: pass `nextCursor` back as `?cursor=` to get the next page.

- The cursor is the `created` timestamp of the last item on the page plus an internal id.
- There is no total count – only `hasMore`, so the CLI shows "page N" without "of M".
- The server caps the page size at **5**: requesting `limit=10` returns 5 items and
  `"limit": 5` in the pagination object. The client relies on `hasMore`/`nextCursor`, so this works regardless.

### Create – `POST /workitem/publish`

```json
{
  "title": "UI bug",
  "description": "...",
  "dependsOn": ["TF-837", "TF-838"],
  "customFields": { "priority": "high" }
}
```

- `dependsOn` accepts a list of refs, `[]` or `null`.
- Response: `{"workitem": {...}}`

### Update – `PUT /workitem/{ref}`

```json
{"title": "...", "description": "...", "stage": "in_progress", "dependsOn": [...], "customFields": {...}}
```

- Full-replace semantics for core fields: sending only `{"stage": "open"}` fails with
  `title is required and must be non-empty`.
- Omitting `dependsOn` **keeps** existing dependencies (verified in the UI after the update).

### Custom fields

`POST /custom-fields` body: `{"name": "priority", "label": "Priority"}`

```json
{
  "customFields": [
    {
      "id": "cmwyo...",
      "name": "priority",
      "label": "Priority",
      "type": "text",
      "created": "...",
      "updated": "..."
    }
  ]
}
```

Ticket values are stored under `customFields` keyed by the field's `name`.
Custom fields appear to be per user: a newly registered user starts with none.

## Errors

```json
{
  "err": "not_found",
  "message": "workitem mine does not exist",
  "retryable": false
}
```

- A non-existent ticket returns **400** (not 404) with `err: "not_found"`, so the client relies on `err`, not only the status code.
- Seen codes: `not_found`, `invalid_input`, `forbidden`, `unauthorized`.

## Access control

Access is scoped per user, verified with two demo accounts:

- `GET /workitems/mine` only ever returns the authenticated user's tickets.
  `?all=true` is ignored (same list returned), and no `/workitems` or `/workitems/all`
  route exists (both return the app's 404 page, not a JSON API response).
- `GET /workitem/{ref}` is owner-scoped: fetching another user's ticket returns
  `403 {"err": "forbidden", "message": "you can only view your own workitems"}`,
  even though refs are global and guessable. No IDOR.

## Rate limiting

Every response includes:

```
x-ratelimit-limit: 50
x-ratelimit-remaining: 49
x-ratelimit-reset: 2026-11-27T07:19:02.134Z
```

50 requests per ~1-minute window. On HTTP 429 the client waits until `x-ratelimit-reset` and retries.
