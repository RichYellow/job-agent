(function exposeProtocol(root, factory) {
    const api = factory();
    root.JobPilotProtocol = api;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildProtocol() {
    "use strict";

    const PROTOCOL_VERSION = 1;
    const ALLOWED_MESSAGE_TYPES = new Set([
        "ack",
        "heartbeat",
        "tab_authorized",
        "tab_unavailable",
        "inspect_form",
        "form_inspected",
        "fill_form",
        "form_filled",
        "pause_task",
        "submission_confirmed",
        "task_error",
    ]);

    function defaultRandomUUID() {
        return globalThis.crypto.randomUUID();
    }

    function createEnvelope({
        messageType,
        taskId = null,
        tabSessionId = null,
        payload = {},
        now = () => new Date(),
        randomUUID = defaultRandomUUID,
    }) {
        if (!ALLOWED_MESSAGE_TYPES.has(messageType)) {
            throw new Error(`不支持的消息类型：${messageType}`);
        }
        return {
            protocol_version: PROTOCOL_VERSION,
            message_id: randomUUID(),
            message_type: messageType,
            task_id: taskId,
            tab_session_id: tabSessionId,
            timestamp: now().toISOString(),
            payload,
        };
    }

    function isProtocolEnvelope(value) {
        return Boolean(
            value &&
            value.protocol_version === PROTOCOL_VERSION &&
            typeof value.message_id === "string" &&
            ALLOWED_MESSAGE_TYPES.has(value.message_type) &&
            typeof value.payload === "object" &&
            value.payload !== null,
        );
    }

    return {
        ALLOWED_MESSAGE_TYPES,
        PROTOCOL_VERSION,
        createEnvelope,
        isProtocolEnvelope,
    };
}));
