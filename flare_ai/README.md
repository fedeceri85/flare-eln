# FLARE AI assistant

`flare_ai` is the optional, removable Django application for FLARE's configurable assistant. It owns
the agent, validated tools, streamed chat interface, access control, static assets
and tests. The ordinary `lab` application must never import it.

## Enable the assistant

The app is present in the standard image but disabled by default. Configure:

```text
FLARE_AI_ENABLED=1
FLARE_AI_GROUP_NAME=FLARE AI users
```

The provider connection (Base URL, API key, Model, Assistant name) is
configured through **Settings → AI Assistant** in the application UI
(Administrators and superusers only). These values are stored in the database,
not in `.env`.

Run the project migrations. Access is checked through the stable
`flare_ai.use_assistant` permission, not the group name:

- Lab Managers, Administrators and superusers always have access.
- Researchers and Read-only users need the permission, granted by ticking
  **AI Assistant user** in **Settings → User access** (which adds them to the
  group named by `FLARE_AI_GROUP_NAME`) or by adding them to that group in
  Django Admin.

Inactive users and users without access do not receive the drawer and cannot
call its endpoints.

The API key is stored in plain text in the database and must never be rendered
in any template or response body. The Settings page shows a masked status
(`set (…)`) and never pre-fills the key field.

## Chat behavior

The authenticated drawer is mounted from the shared FLARE base template. Its
transcript, open state and conversation UUID live in per-tab `sessionStorage`;
authoritative Pydantic message history is bounded to ten completed turns in the
existing Django session. Responses stream as newline-delimited JSON from
`/ai/chat/stream/`. Navigating during a response interrupts that response while
preserving completed messages.

Opening an empty chat sends a hidden greeting to warm the model while the drawer
shows a loading indicator. The completed greeting offers three starter
questions. Reset starts a new conversation and repeats this warm-up.

Only the relative current path is submitted. The server resolves the route and
related record identifiers/names; raw page HTML and unsaved form values are not
sent to the model.

The first explicit user prompt each day creates one `AI assistant used` entry in
FLARE's existing read-only Usage Events admin report. Further prompts from that
user on the same day do not create more entries. The event contains the user,
timestamp and a count of one; it never contains the prompt, response, page
context or conversation ID. Hidden warm-up greetings are not counted.

## File attachments

A chat prompt may carry a single attached file. The client sends it as
`multipart/form-data` with the fields `conversation_id`, `page_path`, `message`
and `attachment`; the browser sets the multipart `Content-Type` boundary, so the
client must not set it manually. JSON prompts without a file keep using the
existing `application/json` body and remain fully supported.

Supported files are CSV, XLSX, TXT and Markdown, up to 10 MB. The server
validates the extension, rejects empty and oversized files, accepts exactly one
file, and refuses to pair an attachment with the hidden greeting. All validation
happens before the agent runs, so a rejected upload never calls the model and
never records usage.

The upload is request-scoped. A streaming upload handler enforces the 10 MB
limit while Django parses the request, before a larger file can be written in
full. `flare_ai.attachments` exposes only safe
metadata (identifier, name, lower-cased suffix, size, MIME type and the Django
uploaded file) through `AIRequestContext.attachment`; it never reads or copies
the file content. The server closes the underlying file in a `finally` block, so
it is released on success, provider failure and interrupted streaming. Django
may use temporary disk storage while handling larger accepted files; that
temporary file is closed at the end of the request. No database row or
permanent application file is created.

The assistant can read CSV and XLSX content. For an import request it can stage
parsed spreadsheet data in the user's conversation session while asking for an
experiment, then create an owner-scoped spreadsheet import draft. Staging expires
after one hour and import drafts expire after 24 hours; raw uploads are not saved.
The user reviews and submits the import in the existing wizard.

## Tools

- `search_mice(filters: MouseSearchInput)` performs bounded, typed animal
  searches and returns relative record and combined-summary URLs.
- `search_recordings(filters: RecordingSearchInput)` performs bounded, typed
  recording searches and returns selected-recording and experiment URLs.
- `user_guide(topic="overview")` returns verified static website instructions.
- `prepare_animal_form(draft: AnimalFormDraftInput)` validates a review-only
  Add animals payload, stores it temporarily in the user's session and returns
  a relative review URL. It never submits the form or creates animals.
- `stage_spreadsheet`, `prepare_spreadsheet_import`, `inspect_spreadsheet_import`
  and `configure_spreadsheet_import` prepare an existing experiment's import
  draft. They do not create animals, recordings or procedures, approve updates,
  or submit an import.

All ORM lookup paths are defined by server code. The model supplies validated
values and never supplies SQL or arbitrary Django lookup expressions. Search
tools are read-only; the animal-form tool can write only a short-lived session
draft, while the existing Django form remains the sole record-creation path.

Direct tool example:

```python
from flare_ai.schemas import MouseSearchInput
from flare_ai.tools.mice import search_mice

print(search_mice(MouseSearchInput(status="Alive", sex="F")))
```

## Tests

```sh
.venv_ai/bin/python manage.py test flare_ai.tests --settings=labdb.test_settings
```

The tests use fake models for the chat transport and do not contact a live AI
provider. Update `user_guide.md` and its topic literal together when FLARE
workflows change.
