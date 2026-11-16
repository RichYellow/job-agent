import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const {
    availableActions,
    deriveSidePanelState,
    jobDetailsForPanel,
} = require("../shared/sidepanel_state.js");

const connection = {connected: true};
const tab = {adapter_key: "boss", tab_session_id: "tab-1"};


test("deriveSidePanelState covers the assisted application lifecycle", () => {
    const cases = [
        [{connection: {connected: false}, tab: null, task: null}, "disconnected"],
        [{connection, tab: null, task: null}, "unsupported_page"],
        [{connection, tab: {adapter_key: "mock"}, task: null}, "unsupported_page"],
        [{connection, tab: {collector_key: "universal", adapter_key: null}, task: null}, "ready"],
        [{connection, tab, task: null}, "ready"],
        [{connection, tab, task: {status: "running", current_step: "inspect_job"}}, "reading"],
        [{connection, tab, task: {status: "running", current_step: "analyzing"}}, "analyzing"],
        [{connection, tab, task: {status: "waiting_user", current_step: "analysis_ready", draft: {analysis: {recommended: true, message_draft: "您好"}}}}, "recommended"],
        [{connection, tab, task: {status: "waiting_user", current_step: "not_recommended", draft: {analysis: {recommended: false}}}}, "not_recommended"],
        [{connection, tab, task: {status: "waiting_user", current_step: "needs_confirmation"}}, "needs_confirmation"],
        [{connection, tab: {collector_key: "universal", adapter_key: null}, task: {status: "waiting_user", current_step: "needs_job_confirmation", draft: {proposed_job: {title: "Python"}}}}, "needs_job_confirmation"],
        [{connection, tab, task: {status: "waiting_user", current_step: "review_before_submit"}}, "filled"],
        [{connection, tab, task: {status: "waiting_user", current_step: "captcha"}}, "waiting_user"],
        [{connection, tab, task: {status: "succeeded", current_step: "submission_confirmed"}}, "confirmed"],
        [{connection, tab, task: {status: "failed"}}, "error"],
    ];
    for (const [input, expected] of cases) {
        assert.equal(deriveSidePanelState(input), expected);
    }
});


test("availableActions never offers an automatic send action", () => {
    assert.deepEqual(availableActions("ready", null), ["analyze"]);
    assert.deepEqual(availableActions("recommended", {
        adapter_key: "boss",
        draft: {analysis: {message_draft: "您好"}},
    }), ["fill_message"]);
    assert.deepEqual(availableActions("not_recommended", null), ["generate_message"]);
    assert.deepEqual(availableActions("needs_confirmation", null), ["generate_message"]);
    assert.deepEqual(availableActions("needs_job_confirmation", null), ["confirm_job"]);
    assert.deepEqual(availableActions("vision_unavailable", null), ["retry_analysis"]);
    assert.deepEqual(availableActions("not_a_job_page", null), ["retry_analysis"]);
    assert.deepEqual(availableActions("page_changed", null), ["retry_analysis"]);
    assert.deepEqual(
        availableActions("recommended", {
            adapter_key: null,
            draft: {analysis: {message_draft: "您好"}},
        }),
        ["copy_message"],
    );
    assert.deepEqual(
        availableActions("recommended", {
            adapter_key: "boss",
            draft: {analysis: {message_draft: "您好"}},
        }),
        ["fill_message"],
    );
    assert.deepEqual(
        availableActions("waiting_user", {
            adapter_key: "boss",
            current_step: "composer_unavailable",
            draft: {analysis: {recommended: true, message_draft: "您好"}},
        }),
        ["fill_message"],
    );
    assert.deepEqual(
        availableActions("waiting_user", {
            current_step: "page_changed",
            draft: {analysis: {recommended: true, message_draft: "旧消息"}},
        }),
        [],
    );
    for (const state of ["disconnected", "reading", "filled", "confirmed", "error"]) {
        assert.equal(availableActions(state, null).includes("send"), false);
    }
});


test("manifest and side panel expose only the approved controls", () => {
    const manifest = JSON.parse(fs.readFileSync(new URL("../manifest.json", import.meta.url)));
    const html = fs.readFileSync(new URL("../sidepanel.html", import.meta.url), "utf8");

    assert.equal(manifest.permissions.includes("sidePanel"), true);
    assert.equal(manifest.side_panel.default_path, "sidepanel.html");
    assert.equal(manifest.host_permissions.includes("https://www.zhipin.com/job_detail/*"), true);
    assert.equal(manifest.host_permissions.includes("<all_urls>"), false);
    for (const marker of [
        'id="resume-select"',
        'id="analyze-button"',
        'id="hard-checks"',
        'id="match-score"',
        'id="strengths"',
        'id="risks"',
        'id="message-editor"',
        'id="job-confirmation-panel"',
        'id="job-evidence-list"',
        'id="confirm-job-button"',
        'id="copy-button"',
        "仍然生成",
        "填入当前页面",
    ]) {
        assert.equal(html.includes(marker), true, marker);
    }
    assert.equal(/<button[^>]*>\s*发送\s*<\/button>/.test(html), false);
});


test("browser extension service address is centralized", () => {
    const config = fs.readFileSync(
        new URL("../shared/config.js", import.meta.url),
        "utf8",
    );
    const background = fs.readFileSync(
        new URL("../background.js", import.meta.url),
        "utf8",
    );
    const sidepanel = fs.readFileSync(
        new URL("../sidepanel.js", import.meta.url),
        "utf8",
    );

    assert.match(config, /serviceBaseUrl/);
    assert.match(background, /JobPilotConfig\.serviceBaseUrl/);
    assert.match(sidepanel, /JobPilotConfig\.serviceBaseUrl/);
    assert.equal(background.includes('const API_BASE = "http://127.0.0.1:8000"'), false);
    assert.equal(sidepanel.includes('const API_BASE = "http://127.0.0.1:8000"'), false);
});


test("confident and confirmation results both expose bounded job details", () => {
    const summary = {
        title: "Python 开发工程师",
        field_evidence: {
            title: {
                confidence: "explicit",
                evidence_type: "visible_text",
                excerpt: "Python 开发工程师",
            },
        },
    };
    assert.deepEqual(
        jobDetailsForPanel({draft: {job_summary: summary}}, "recommended"),
        {job: summary, editable: false},
    );
    assert.deepEqual(
        jobDetailsForPanel({draft: {proposed_job: summary}}, "needs_job_confirmation"),
        {job: summary, editable: true},
    );
});
