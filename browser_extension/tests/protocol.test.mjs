import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const {
    ALLOWED_MESSAGE_TYPES,
    PROTOCOL_VERSION,
    createEnvelope,
} = require("../shared/protocol.js");


test("createEnvelope fixes protocol version and generates unique IDs", () => {
    const now = () => new Date("2026-10-29T09:00:00.000Z");
    let id = 0;
    const randomUUID = () => `message-${++id}`;

    const first = createEnvelope({
        messageType: "heartbeat",
        payload: {},
        now,
        randomUUID,
    });
    const second = createEnvelope({
        messageType: "heartbeat",
        payload: {},
        now,
        randomUUID,
    });

    assert.equal(PROTOCOL_VERSION, 1);
    assert.equal(first.protocol_version, 1);
    assert.equal(first.timestamp, "2026-10-29T09:00:00.000Z");
    assert.notEqual(first.message_id, second.message_id);
});


test("createEnvelope rejects message types outside the protocol", () => {
    assert.equal(ALLOWED_MESSAGE_TYPES.has("inspect_form"), true);
    assert.equal(ALLOWED_MESSAGE_TYPES.has("submission_confirmed"), true);
    assert.equal(ALLOWED_MESSAGE_TYPES.has("collect_job_page"), true);
    assert.equal(ALLOWED_MESSAGE_TYPES.has("job_page_collected"), true);
    assert.throws(
        () => createEnvelope({messageType: "click_submit", payload: {}}),
        /不支持的消息类型/,
    );
});


test("current-job messages require a tab session", () => {
    for (const messageType of [
        "inspect_job",
        "job_inspected",
        "fill_message",
        "message_filled",
        "page_changed",
        "collect_job_page",
        "job_page_collected",
    ]) {
        assert.equal(ALLOWED_MESSAGE_TYPES.has(messageType), true);
        assert.throws(
            () => createEnvelope({messageType, taskId: 1, payload: {}}),
            /标签页会话/,
        );
        assert.equal(
            createEnvelope({
                messageType,
                taskId: 1,
                tabSessionId: "tab-session-1",
                payload: {},
            }).tab_session_id,
            "tab-session-1",
        );
    }
});
