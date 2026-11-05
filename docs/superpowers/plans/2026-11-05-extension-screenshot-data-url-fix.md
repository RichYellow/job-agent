# Extension Screenshot Data URL Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Decode extension viewport screenshots without making CSP-blocked `fetch(data:)` requests.

**Architecture:** Validate a Base64 image Data URL, decode it into bytes, construct a `Blob`, then reuse the existing bitmap scaling and JPEG compression pipeline. Do not change the manifest CSP, browser permissions, upload endpoint, or screenshot consent flow.

**Tech Stack:** JavaScript, Chromium Manifest V3 service worker APIs, Node.js built-in test runner

**Spec:** `docs/superpowers/specs/2026-11-05-extension-screenshot-data-url-design.md`

## Global Constraints

- Do not modify or relax the extension CSP.
- Do not add browser permissions or dependencies.
- Accept only Base64-encoded image Data URLs; malformed input must return `null` before bitmap creation.
- Preserve the 1600-pixel maximum edge, JPEG quality sequence, and 1,572,864-byte output limit.
- Screenshot bytes remain memory-only and are not persisted.

## Review Focus

- A valid `data:image/png;base64,...` must convert even when `fetch` would reject `data:` URLs.
- Malformed Base64 must return `null` without invoking `createImageBitmap`.
- Non-image Data URLs must return `null` without invoking `createImageBitmap`.
- A non-Base64 image Data URL must return `null` without invoking `createImageBitmap`.
- Existing scale, quality-reduction, byte-limit, and bitmap-close behavior must remain unchanged.

---

### Task 1: Replace CSP-blocked screenshot source conversion

**Files:**
- Modify: `browser_extension/shared/viewport_capture.js`
- Test: `browser_extension/tests/viewport_capture.test.mjs`

**Interfaces:**
- Consumes: `prepareViewportCapture(dataUrl: string, options?: object): Promise<Blob|null>` and its injected `createImageBitmap` / `OffscreenCanvas` test dependencies.
- Produces: the same public `prepareViewportCapture` contract without a `fetch` dependency.

- [ ] **Step 1: Write failing regression and validation tests**

Add tests named:

- `decodes a Base64 image Data URL without fetch`
- `rejects malformed non-image and non-Base64 Data URLs before bitmap creation`

The first test passes a `fetch` option that throws if called and asserts `prepareViewportCapture("data:image/png;base64,AA==", options)` returns a JPEG `Blob`. The second test checks malformed Base64, `data:text/plain;base64,...`, and `data:image/png,...` each return `null` while a counted `createImageBitmap` dependency remains unused.

- [ ] **Step 2: Run the focused test to verify RED**

Run: `node --test browser_extension/tests/viewport_capture.test.mjs`

Expected: the no-fetch regression fails because the current implementation calls `fetch(data:)`.

- [ ] **Step 3: Implement bounded Data URL decoding**

In `browser_extension/shared/viewport_capture.js`, add an internal `imageDataUrlToBlob(dataUrl: string): Blob|null` helper. It must accept only `data:image/png;base64,`, `data:image/jpeg;base64,`, and `data:image/webp;base64,`; validate canonical Base64 syntax; decode with `atob`; build a `Uint8Array` and then a `Blob` using the parsed MIME type; return `null` on parsing or decoding failure. Update `prepareViewportCapture` to use this helper and remove the `fetch` dependency.

- [ ] **Step 4: Run focused and complete extension verification**

Run: `node --test browser_extension/tests/viewport_capture.test.mjs`

Expected: all viewport capture tests pass.

Run: `node --test browser_extension/tests/*.test.mjs`

Expected: all extension tests pass.

Run: `Get-ChildItem browser_extension -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }`

Expected: all extension JavaScript files pass syntax checking.

- [ ] **Step 5: Run the backend regression suite**

Run: `\.venv\Scripts\python.exe -m pytest -q`

Expected: all backend tests pass.

- [ ] **Step 6: Commit the verified change**

```bash
git add docs/superpowers/specs/2026-11-05-extension-screenshot-data-url-design.md docs/superpowers/plans/2026-11-05-extension-screenshot-data-url-fix.md browser_extension/shared/viewport_capture.js browser_extension/tests/viewport_capture.test.mjs
git commit -m "fix: decode extension screenshots without fetch"
```

- [ ] **Step 7: Perform the live Edge acceptance check**

Reload the unpacked JobPilot extension, re-pair and re-authorize the BOSS tab, then click `重新分析当前岗位`. Confirm the service-worker console no longer reports a CSP violation for `fetch(data:)` and the task advances beyond `collection_error`.
