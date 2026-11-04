# Universal Job Page Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a current-tab job collector that reads an arbitrary authorized HTTPS job page, uses deterministic `JobPosting` evidence when complete, otherwise sends bounded visible text plus one transient viewport screenshot to the consented model endpoint, and feeds a validated job snapshot into JobPilot's existing matching flow.

**Architecture:** Split page reading from page operation. A site-neutral browser collector gathers bounded public evidence; a loopback-only extraction endpoint validates the paired tab and invokes deterministic or multimodal extraction; existing task orchestration consumes the normalized snapshot. The existing `adapter_key` column remains the storage name for the optional operation adapter, while a new `collector_key` records `universal` separately.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy/Alembic, SQLite, httpx, pytest/pytest-asyncio, Manifest V3 Edge extension, plain JavaScript, Node test runner.

**Spec:** `docs/superpowers/specs/2026-11-04-universal-job-page-collector-design.md`

## Global Constraints

- Process only the single tab explicitly authorized by the user; never background-capture another tab.
- Accept universal collection only for `https://` pages; the existing loopback mock flow remains separate.
- Use `activeTab`; do not add `<all_urls>` or persistent cross-site host access.
- Capture at most one current-viewport image, longest edge at most 1600 px, encoded size at most 1.5 MB.
- Visible text is bounded to 30,000 characters and excludes scripts, styles, hidden nodes, form values, Cookie/storage data and complete HTML.
- The screenshot, complete visible text, raw JSON-LD and raw model response are request-local only and must not be stored or logged.
- Automatic image upload is allowed only when the configured endpoint origin matches the separately stored consent origin and consent version.
- A Job requires explicit or user-confirmed `title` and `company`, plus non-empty `description` or `requirements`.
- Missing salary, experience, education, location or employment type blocks automatic passage only when the matching hard constraint is enabled.
- Generic pages may analyze and copy a message; filling and submission confirmation require a verified operation adapter.
- Never click “立即沟通” or “发送”; no failed or uncertain extraction may create an application record.
- Every product-code change follows red-green TDD and ends with a focused commit.

## Review Focus

- Same-URL SPA job switches must invalidate an in-flight result without reacting to ads, online indicators or timers; pinned by Task 2 and Task 7 page-identity tests.
- A changed model endpoint must clear screenshot consent and prevent image upload until reconfirmed; pinned by Task 4 API tests and Task 5 authorization tests.
- Oversized/malformed JSON-LD, visible text or image data must fail closed without persisting raw evidence; pinned by Task 2 and Task 5 boundary tests.
- Prompt-injection text inside a job page must remain quoted data and must not alter extraction rules; pinned by Task 3 parsing tests.
- A model that rejects image input must receive exactly one text-only fallback request, while authentication, rate-limit and timeout errors must not be retried as text; pinned by Task 3 client tests.

---

### Task 1: Separate Collector Identity from the Optional Operation Adapter

**Files:**
- Create: `migrations/versions/c31d4e5f6a70_add_task_collector_key.py`
- Modify: `app/database/models/automation_task.py`
- Modify: `app/schemas/automation_task.py`
- Modify: `app/repositories/automation_task.py`
- Modify: `app/api/routes/automation_task.py`
- Modify: `app/schemas/browser_extension.py`
- Test: `tests/test_automation_task_api.py`
- Test: `tests/test_browser_extension_protocol.py`

**Interfaces:**
- Produces: `ApplicationTask.collector_key: str | None`; existing `adapter_key` becomes the optional operation adapter without a database rename.
- Produces: `AutomationTaskCreate.collector_key`, `AutomationTaskResponse.collector_key`, and `AuthorizedTabState.collector_key` plus optional `adapter_key`.
- Preserves: existing mock and BOSS records by backfilling `collector_key = adapter_key` in the migration.
- Preserves: during the extension upgrade window, a legacy request that omits `collector_key` safely derives it from a valid legacy `adapter_key`; new universal requests must send `collector_key="universal"` explicitly.

- [ ] **Step 1: Write failing task/API tests**

Add tests asserting a `semi_auto` task can be created with `target_url`, `collector_key="universal"`, and `adapter_key=None`; a missing collector is rejected; existing mock payloads remain valid; responses expose both identities.

- [ ] **Step 2: Run the focused tests and confirm the expected failures**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_automation_task_api.py tests/test_browser_extension_protocol.py -q`

Expected: FAIL because `collector_key` is not accepted or persisted.

- [ ] **Step 3: Add the migration and model/schema/repository fields**

Add nullable `collector_key VARCHAR(100)`, backfill it from `adapter_key`, and update `create_automation_task(..., collector_key: str | None, adapter_key: str | None, ...)`. Validate new semi-auto page-reading tasks by `target_url + collector_key`; operation `adapter_key` is optional.

- [ ] **Step 4: Update route and browser-tab contracts**

For new universal tasks require a normalized HTTPS target. Keep legacy mock/BOSS requests valid while callers migrate. `AuthorizedTabState.adapter_key` becomes optional; `collector_key` may be omitted only by a legacy request with a valid `adapter_key`, and the validated state always contains the derived collector identity.

- [ ] **Step 5: Run focused tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_automation_task_api.py tests/test_browser_extension_protocol.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add migrations/versions/c31d4e5f6a70_add_task_collector_key.py app/database/models/automation_task.py app/schemas/automation_task.py app/repositories/automation_task.py app/api/routes/automation_task.py app/schemas/browser_extension.py tests/test_automation_task_api.py tests/test_browser_extension_protocol.py
git commit -m "feat: separate job collector identity"
```

### Task 2: Collect Site-Neutral Page Evidence in the Extension

**Files:**
- Create: `browser_extension/shared/universal_collector.js`
- Create: `browser_extension/tests/universal_collector.test.mjs`
- Modify: `browser_extension/content.js`
- Modify: `browser_extension/manifest.json`

**Interfaces:**
- Produces: `JobPilotUniversalCollector.supports(url: string): boolean`.
- Produces: `collect(document, url, {now}): UniversalPageEvidence` with `page_title`, valid `JobPosting` objects, bounded headings, bounded visible text, viewport metadata and `collector_version`.
- Produces: `requiresScreenshot(evidence): boolean` and `pageIdentity(evidence): string`.
- Consumes later: Task 6 sends the evidence and identity to the loopback endpoint.

- [ ] **Step 1: Write failing collector tests**

Cover: complete unique `JobPosting`; multiple/malformed/overlong JSON-LD; hidden/script/style/input-value exclusion; 30,000-character truncation; HTTPS-only support; same-URL SPA heading/company change; dynamic ad/timer text not changing identity; and `requiresScreenshot` returning false only for a unique complete deterministic posting.

- [ ] **Step 2: Run tests and verify RED**

Run: `node --test browser_extension/tests/universal_collector.test.mjs`

Expected: FAIL because the module does not exist.

- [ ] **Step 3: Implement the pure collector module**

Use DOM APIs only; do not read storage, cookies, input values or full `outerHTML`. Accept only JSON-LD objects whose `@type` includes `JobPosting`. Normalize tracking query parameters before identity construction and omit dynamic regions from identity inputs.

- [ ] **Step 4: Load the collector through the authorized content-script path**

Add `shared/universal_collector.js` to the injection list without adding `<all_urls>` host permission. Keep existing mock and operation adapters available.

- [ ] **Step 5: Run collector and all extension tests**

Run: `node --test browser_extension/tests/*.test.mjs`

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add browser_extension/shared/universal_collector.js browser_extension/tests/universal_collector.test.mjs browser_extension/content.js browser_extension/manifest.json
git commit -m "feat: collect universal job page evidence"
```

### Task 3: Extract and Validate a Universal Job Snapshot

**Files:**
- Create: `app/schemas/universal_job.py`
- Create: `app/services/universal_job_extraction.py`
- Create: `tests/test_universal_job_extraction.py`
- Modify: `app/schemas/current_job_analysis.py`
- Modify: `tests/test_llm_client.py`

**Interfaces:**
- Produces: `UniversalPageEvidence`, `JobFieldEvidence`, `UniversalJobExtraction`, and `UniversalExtractionResponse` Pydantic models.
- Produces: `extract_deterministic_job(evidence: UniversalPageEvidence) -> UniversalJobExtraction | None`.
- Produces: `extract_universal_job(evidence, screenshot: bytes | None, client: OpenAICompatibleClient) -> UniversalJobExtraction`.
- Produces: `to_browser_snapshot(extraction, source_url, captured_at) -> BrowserJobSnapshot` with `adapter_key="universal"` and extended confidence/provenance.

- [ ] **Step 1: Write failing deterministic and model extraction tests**

Assert: complete unique `JobPosting` bypasses the model; incomplete evidence invokes vision when an image exists; image rejection statuses `{400, 404, 415, 422}` cause exactly one text fallback; `401`, `429`, timeout and network failures do not; prompt-injection page text is delimited as untrusted evidence; invalid JSON, fabricated unsupported fields and missing title/company fail validation.

- [ ] **Step 2: Run tests and verify RED**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_universal_job_extraction.py tests/test_llm_client.py -q`

Expected: FAIL because the extraction schemas/service do not exist.

- [ ] **Step 3: Implement schemas and deterministic extraction**

Use confidence values `explicit | inferred | missing | user_confirmed` and evidence types `json_ld | visible_text | vision | combined | user`. Enforce the spec's critical-field and evidence-excerpt limits.

- [ ] **Step 4: Implement prompt building, model parsing and fallback**

Call `generate_with_images()` at most once and `generate()` at most once. Do not return or log raw model content. Require the model to return one JSON object matching `UniversalJobExtraction`.

- [ ] **Step 5: Extend `BrowserJobSnapshot` provenance without weakening existing validation**

Add bounded `field_evidence` while retaining existing `field_confidence` compatibility for BOSS and mock snapshots.

- [ ] **Step 6: Run focused tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_universal_job_extraction.py tests/test_llm_client.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add app/schemas/universal_job.py app/services/universal_job_extraction.py app/schemas/current_job_analysis.py tests/test_universal_job_extraction.py tests/test_llm_client.py
git commit -m "feat: extract universal job snapshots"
```

### Task 4: Bind Screenshot Consent to the Configured Endpoint Origin

**Files:**
- Create: `migrations/versions/d82e4f6a7b91_add_screenshot_consent.py`
- Modify: `app/database/models/model_config.py`
- Modify: `app/schemas/model_config.py`
- Modify: `app/repositories/model_config.py`
- Modify: `app/api/routes/model_config.py`
- Modify: `app/templates/settings.html`
- Modify: `app/static/js/model_settings.js`
- Test: `tests/test_model_config_api.py`
- Test: `tests/test_model_config_repository.py`

**Interfaces:**
- Produces: `screenshot_consent_origin: str | None` and `screenshot_consent_version: int | None`, current version `1`.
- Produces: `is_screenshot_upload_allowed(config: ModelConfig) -> bool`.
- Consumes later: Task 5 rejects image-bearing requests unless consent matches `urlsplit(config.base_url).origin` exactly.

- [ ] **Step 1: Write failing consent tests**

Assert explicit enable stores only the endpoint origin and version `1`; saving a different origin without explicit consent clears both; changing only the path on the same origin preserves consent; API keys never appear in responses.

- [ ] **Step 2: Run tests and verify RED**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_model_config_api.py tests/test_model_config_repository.py -q`

Expected: FAIL because consent fields and UI payload do not exist.

- [ ] **Step 3: Add migration, repository logic and API fields**

Normalize origins to `scheme://host[:port]`; reject origins with credentials. The update request uses an explicit `allow_page_screenshots: bool` and never infers consent from OpenAI compatibility.

- [ ] **Step 4: Add the settings checkbox and disclosure**

Explain that the current authorized job viewport may contain recruiter/profile information and is sent only on fallback. When the base URL origin changes, render the checkbox unchecked.

- [ ] **Step 5: Run focused tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_model_config_api.py tests/test_model_config_repository.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add migrations/versions/d82e4f6a7b91_add_screenshot_consent.py app/database/models/model_config.py app/schemas/model_config.py app/repositories/model_config.py app/api/routes/model_config.py app/templates/settings.html app/static/js/model_settings.js tests/test_model_config_api.py tests/test_model_config_repository.py
git commit -m "feat: bind screenshot consent to model endpoint"
```

### Task 5: Add the Loopback-Only Extraction Endpoint

**Files:**
- Modify: `app/services/browser_session.py`
- Modify: `app/api/routes/browser_extension.py`
- Create: `tests/test_universal_job_extraction_api.py`
- Modify: `tests/test_browser_extension_pairing.py`

**Interfaces:**
- Produces: `BrowserSessionManager.validate_active_token(token: str) -> bool` and `get_authorized_tab() -> AuthorizedTabState | None`.
- Produces: `POST /api/browser-extension/job-extraction` multipart fields `task_id`, `tab_session_id`, `page_identity`, `evidence_json`, optional `screenshot`.
- Returns: `UniversalExtractionResponse`; never persists request-local evidence.
- Consumes: Task 3 extraction service and Task 4 consent decision.

- [ ] **Step 1: Write failing endpoint security tests**

Cover: non-loopback request; missing/expired/non-active bearer token; wrong tab session; mismatched URL/page identity; malformed or overlong evidence; unsupported image MIME; image over 1.5 MB; changed endpoint origin consent; successful deterministic request without image; successful consented image request; and raw evidence absent from task/events/database after response.

- [ ] **Step 2: Run tests and verify RED**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_universal_job_extraction_api.py tests/test_browser_extension_pairing.py -q`

Expected: FAIL with route not found and missing session methods.

- [ ] **Step 3: Add active-token and authorized-tab accessors**

All reads remain under the existing session-manager lock. A valid but non-active token is insufficient for screenshot extraction.

- [ ] **Step 4: Implement the multipart endpoint**

Stream-read the optional file with a hard limit; accept `image/png`, `image/jpeg`, or `image/webp`. Validate evidence before calling Task 3. Do not include raw request bodies or model output in exceptions.

- [ ] **Step 5: Run focused tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_universal_job_extraction_api.py tests/test_browser_extension_pairing.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add app/services/browser_session.py app/api/routes/browser_extension.py tests/test_universal_job_extraction_api.py tests/test_browser_extension_pairing.py
git commit -m "feat: add protected job extraction endpoint"
```

### Task 6: Capture and Upload the Authorized Viewport

**Files:**
- Create: `browser_extension/shared/viewport_capture.js`
- Create: `browser_extension/tests/viewport_capture.test.mjs`
- Modify: `browser_extension/shared/protocol.js`
- Modify: `browser_extension/background.js`
- Modify: `browser_extension/content.js`
- Modify: `browser_extension/popup.js`
- Modify: `browser_extension/manifest.json`
- Test: `browser_extension/tests/protocol.test.mjs`
- Test: `browser_extension/tests/sidepanel_state.test.mjs`

**Interfaces:**
- Produces: browser messages `collect_job_page` and `job_page_collected`.
- Produces: `prepareViewportCapture(dataUrl, {maxEdge: 1600, maxBytes: 1572864, createImageBitmap, OffscreenCanvas}) -> Promise<Blob | null>`.
- Background uploads evidence using the active session token, then emits only the normalized extraction response over WebSocket.
- Authorized tab payload carries `collector_key="universal"` and optional operation `adapter_key`.

- [ ] **Step 1: Write failing protocol and capture tests**

Assert protocol membership/session requirements; longest-edge scaling; byte-limit quality reduction then null fallback; no capture when deterministic evidence is complete; sender tab/session matching; manifest retains no `<all_urls>`.

- [ ] **Step 2: Run tests and verify RED**

Run: `node --test browser_extension/tests/protocol.test.mjs browser_extension/tests/viewport_capture.test.mjs browser_extension/tests/sidepanel_state.test.mjs`

Expected: FAIL because new messages and capture module do not exist.

- [ ] **Step 3: Implement pure capture processing**

Use `createImageBitmap` and `OffscreenCanvas`; never write the image to extension storage. Return null after bounded compression attempts rather than exceeding the limit.

- [ ] **Step 4: Generalize authorization and content collection**

Any current HTTPS tab can use `collector_key="universal"`; choose the BOSS operation adapter only when its strict URL check passes. On `collect_job_page`, the content script gathers evidence and requests background extraction.

- [ ] **Step 5: Implement capture, upload and normalized event emission in the service worker**

Call `chrome.tabs.captureVisibleTab` only for the authorized active tab and only after `requiresScreenshot`. Send multipart to Task 5 with bearer token. Re-check the tab URL and identity before emitting `job_page_collected`.

- [ ] **Step 6: Run all extension tests and syntax checks**

Run: `node --test browser_extension/tests/*.test.mjs`

Run: `Get-ChildItem browser_extension -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add browser_extension/shared/viewport_capture.js browser_extension/tests/viewport_capture.test.mjs browser_extension/shared/protocol.js browser_extension/background.js browser_extension/content.js browser_extension/popup.js browser_extension/manifest.json browser_extension/tests/protocol.test.mjs browser_extension/tests/sidepanel_state.test.mjs
git commit -m "feat: capture universal job page evidence"
```

### Task 7: Orchestrate Universal Extraction and Stale-Page Safety

**Files:**
- Modify: `app/services/browser_automation.py`
- Modify: `app/repositories/job.py`
- Modify: `app/schemas/browser_extension.py`
- Modify: `tests/test_browser_automation.py`
- Modify: `tests/test_job_repository.py`
- Modify: `tests/test_browser_extension_protocol.py`

**Interfaces:**
- Consumes: `job_page_collected` with Task 3 response and Task 6 stable `page_identity`.
- Produces: universal tasks transition `ready → running/collect_job_page → waiting_user/analysis_ready|needs_job_confirmation|analysis_error`.
- Produces: normalized Job records with `source_platform="universal"`, normalized URL, source domain and bounded provenance in `raw_data`.
- Preserves: existing BOSS operation-adapter fill and submission-confirmation paths.

- [ ] **Step 1: Write failing orchestration tests**

Cover high-confidence direct analysis; low-confidence title/company confirmation; hard-constraint-dependent missing fields; generic page with no operation adapter; stale tab session; URL change; same-URL SPA identity change; duplicate event idempotency; and no Job/application on extraction failure.

- [ ] **Step 2: Run tests and verify RED**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_browser_automation.py tests/test_job_repository.py tests/test_browser_extension_protocol.py -q`

Expected: FAIL because universal collection is not routed.

- [ ] **Step 3: Start universal tasks with `collect_job_page`**

Route by `collector_key`; keep mock and legacy flows unchanged. Store the expected tab session, normalized target URL and initial page identity before accepting results.

- [ ] **Step 4: Handle normalized extraction responses**

Persist only normalized fields, field evidence summaries and extraction mode. Analyze immediately when critical fields pass; otherwise store a bounded `proposed_job` and enter `needs_job_confirmation`.

- [ ] **Step 5: Gate operation actions by `adapter_key`**

`fill_message_for_task` requires a verified operation adapter and matching current tab. Message generation remains available without one; no submission observer/application record path is enabled for generic pages.

- [ ] **Step 6: Run focused tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_browser_automation.py tests/test_job_repository.py tests/test_browser_extension_protocol.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add app/services/browser_automation.py app/repositories/job.py app/schemas/browser_extension.py tests/test_browser_automation.py tests/test_job_repository.py tests/test_browser_extension_protocol.py
git commit -m "feat: orchestrate universal job analysis"
```

### Task 8: Let Users Confirm Fields and Copy Messages

**Files:**
- Modify: `app/schemas/automation_task.py`
- Modify: `app/api/routes/automation_task.py`
- Modify: `app/services/browser_automation.py`
- Modify: `browser_extension/shared/sidepanel_state.js`
- Modify: `browser_extension/sidepanel.html`
- Modify: `browser_extension/sidepanel.css`
- Modify: `browser_extension/sidepanel.js`
- Modify: `browser_extension/tests/sidepanel_state.test.mjs`
- Modify: `tests/test_automation_task_api.py`

**Interfaces:**
- Produces: task action `confirm_job` with `job_fields: UniversalJobConfirmation`; other actions reject this payload.
- Produces: `confirm_universal_job_for_task(session, task, confirmation, model_client) -> ApplicationTask`.
- Produces: side-panel actions `confirm_job`, `fill_message` when an operation adapter exists, and `copy_message` otherwise.

- [ ] **Step 1: Write failing API/state tests**

Assert editable confirmation replaces only allowed standard fields, marks them `user_confirmed`, reruns all validation/filter/matching, rejects stale page/session, and never means approval to submit. Assert a generic page shows Copy but not Fill/Send; BOSS can still show Fill; all states never expose Send.

- [ ] **Step 2: Run tests and verify RED**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_automation_task_api.py -q`

Run: `node --test browser_extension/tests/sidepanel_state.test.mjs`

Expected: FAIL because confirmation and copy actions do not exist.

- [ ] **Step 3: Implement confirmation schema and service**

Allow only the standard job fields from the spec; enforce all existing length and salary-order validation. Re-run hard constraints and model matching after confirmation; retain only bounded evidence summaries.

- [ ] **Step 4: Add the editable field panel and extraction-state labels**

Render `collecting_page`, `capturing_viewport`, `extracting_job`, `vision_unavailable`, `not_a_job_page`, and `needs_job_confirmation`. Clearly label `explicit`, `inferred`, `missing`, and `user_confirmed` fields.

- [ ] **Step 5: Add copy-only behavior for pages without an operation adapter**

Use a direct user click to copy the generated message; do not add automatic paste or send. Preserve existing BOSS fill behavior.

- [ ] **Step 6: Run focused Python and extension tests**

Run: `\.venv\Scripts\python.exe -m pytest tests/test_automation_task_api.py tests/test_browser_automation.py -q`

Run: `node --test browser_extension/tests/*.test.mjs`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add app/schemas/automation_task.py app/api/routes/automation_task.py app/services/browser_automation.py browser_extension/shared/sidepanel_state.js browser_extension/sidepanel.html browser_extension/sidepanel.css browser_extension/sidepanel.js browser_extension/tests/sidepanel_state.test.mjs tests/test_automation_task_api.py tests/test_browser_automation.py
git commit -m "feat: confirm universal job details"
```

### Task 9: Migration, Documentation and End-to-End Verification

**Files:**
- Modify: `docs/browser-extension-setup.md`
- Create: `docs/universal-job-collector-acceptance.md`
- Modify: `README.md`
- Test: all existing Python and extension tests

**Interfaces:**
- Produces: installation, screenshot-consent, generic-page analysis and manual acceptance instructions.
- Verifies: BOSS, a second domestic job site, one company careers page and one non-job page.

- [ ] **Step 1: Apply migrations to a copied production-shaped SQLite database**

Run `alembic upgrade head` against a temporary copy, verify existing tasks/config survive, consent defaults to disabled, and downgrade/upgrade round-trip restores the schema without raw evidence columns.

- [ ] **Step 2: Update setup and acceptance documentation**

Document the new settings consent, per-tab authorization, extraction states, generic copy-only behavior, no screenshot persistence, and the four-page acceptance matrix.

- [ ] **Step 3: Run the full Python suite**

Run: `\.venv\Scripts\python.exe -m pytest -q`

Expected: all tests pass; only the already-known Starlette/httpx deprecation warning is acceptable.

- [ ] **Step 4: Run the full extension suite and syntax checks**

Run: `node --test browser_extension/tests/*.test.mjs`

Run: `Get-ChildItem browser_extension -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }`

Expected: all tests and syntax checks pass.

- [ ] **Step 5: Verify repository integrity**

Run: `git diff --check`

Expected: no whitespace errors; no screenshot, raw page fixture, key, Cookie or token files are tracked.

- [ ] **Step 6: Commit**

```powershell
git add docs/browser-extension-setup.md docs/universal-job-collector-acceptance.md README.md
git commit -m "docs: add universal job collector acceptance"
```

- [ ] **Step 7: Perform low-frequency manual acceptance**

Reload the unpacked extension, explicitly enable screenshot consent for the current endpoint, pair and authorize one page at a time, then execute the four-page matrix. The human user performs any login, CAPTCHA and final send action. Record only pass/fail and non-sensitive error codes.

