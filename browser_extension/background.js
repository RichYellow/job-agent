importScripts(
    "shared/protocol.js",
    "shared/universal_collector.js",
    "shared/viewport_capture.js",
    "adapters/mock.js",
    "adapters/boss.js",
);

const API_BASE = "http://127.0.0.1:8000";
const WS_BASE = "ws://127.0.0.1:8000";
const HEARTBEAT_INTERVAL_MS = 20_000;
const MAX_RECONNECT_ATTEMPTS = 5;
const AUTHORIZED_TAB_STORAGE_KEY = "jobpilotAuthorizedTab";

let sessionToken = null;
let socket = null;
let heartbeatTimer = null;
let reconnectAttempts = 0;
let authorizedTabId = null;
let tabSessionId = null;
let authorizedCollectorKey = null;
let authorizedAdapterKey = null;


function adapterForUrl(url) {
    if (JobPilotBossAdapter.supports(url)) {
        return {key: "boss", adapter: JobPilotBossAdapter};
    }
    if (JobPilotMockAdapter.supports(url)) {
        return {key: "mock", adapter: JobPilotMockAdapter};
    }
    return null;
}


function selectionForUrl(url) {
    if (JobPilotMockAdapter.supports(url)) {
        return {collectorKey: "mock", adapterKey: "mock"};
    }
    if (JobPilotUniversalCollector.supports(url)) {
        return {
            collectorKey: "universal",
            adapterKey: JobPilotBossAdapter.supports(url) ? "boss" : null,
        };
    }
    return null;
}


function normalizedPageUrl(url) {
    const parsed = new URL(url);
    parsed.hash = "";
    const tracking = new Set([
        "fbclid", "gclid", "msclkid", "yclid", "mc_cid", "mc_eid",
        "securityid", "_security_check",
    ]);
    for (const key of [...parsed.searchParams.keys()]) {
        const normalized = key.toLowerCase();
        if (normalized.startsWith("utm_") || tracking.has(normalized)) {
            parsed.searchParams.delete(key);
        }
    }
    parsed.searchParams.sort();
    return parsed.href;
}


function sendEnvelope(messageType, taskId, payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
        throw new Error("JobPilot WebSocket 未连接");
    }
    socket.send(JSON.stringify(JobPilotProtocol.createEnvelope({
        messageType,
        taskId,
        tabSessionId,
        payload,
    })));
}


function stopHeartbeat() {
    if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
    }
}


function startHeartbeat() {
    stopHeartbeat();
    heartbeatTimer = setInterval(() => {
        try {
            sendEnvelope("heartbeat", null, {});
        } catch (_error) {
            stopHeartbeat();
        }
    }, HEARTBEAT_INTERVAL_MS);
}


async function handleServerCommand(envelope) {
    if (!JobPilotProtocol.isProtocolEnvelope(envelope)) {
        return;
    }
    if (["ack", "pause_task"].includes(envelope.message_type)) {
        return;
    }
    if (!["inspect_form", "fill_form", "inspect_job", "fill_message", "collect_job_page"].includes(envelope.message_type)) {
        return;
    }
    if (!authorizedTabId || envelope.tab_session_id !== tabSessionId) {
        sendEnvelope("tab_unavailable", envelope.task_id, {
            reason: "tab_session_mismatch",
        });
        return;
    }
    const tab = await chrome.tabs.get(authorizedTabId).catch(() => null);
    const selection = tab ? selectionForUrl(tab.url) : null;
    if (!selection || selection.collectorKey !== authorizedCollectorKey) {
        sendEnvelope("tab_unavailable", envelope.task_id, {
            reason: "tab_unavailable",
        });
        authorizedTabId = null;
        tabSessionId = null;
        authorizedCollectorKey = null;
        authorizedAdapterKey = null;
        await chrome.storage.session.remove(
            AUTHORIZED_TAB_STORAGE_KEY,
        ).catch(() => undefined);
        return;
    }
    if (
        envelope.message_type !== "collect_job_page" &&
        selection.adapterKey !== authorizedAdapterKey
    ) {
        sendEnvelope("tab_unavailable", envelope.task_id, {
            reason: "adapter_mismatch",
        });
        return;
    }
    await chrome.tabs.sendMessage(authorizedTabId, {
        type: "jobpilot_command",
        envelope,
    });
}


function connectSocket() {
    if (!sessionToken) {
        return;
    }
    if (socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(socket.readyState)) {
        return;
    }
    const nextSocket = new WebSocket(
        `${WS_BASE}/api/browser-extension/ws?token=${encodeURIComponent(sessionToken)}`,
    );
    socket = nextSocket;
    nextSocket.addEventListener("open", () => {
        reconnectAttempts = 0;
        startHeartbeat();
    });
    nextSocket.addEventListener("message", async (event) => {
        try {
            await handleServerCommand(JSON.parse(event.data));
        } catch (_error) {
            // Invalid server messages are ignored; no page action is taken.
        }
    });
    nextSocket.addEventListener("close", () => {
        if (socket !== nextSocket) {
            return;
        }
        stopHeartbeat();
        socket = null;
        if (sessionToken && reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
            reconnectAttempts += 1;
            setTimeout(connectSocket, reconnectAttempts * 1000);
        }
    });
}


async function pair(code) {
    const response = await fetch(`${API_BASE}/api/browser-extension/pair`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({code}),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(payload.detail || "配对失败");
    }
    const previousSocket = socket;
    sessionToken = payload.token;
    await chrome.storage.session.set({jobpilotSessionToken: sessionToken});
    await chrome.storage.session.remove(AUTHORIZED_TAB_STORAGE_KEY);
    authorizedTabId = null;
    tabSessionId = null;
    authorizedCollectorKey = null;
    authorizedAdapterKey = null;
    reconnectAttempts = 0;
    if (previousSocket) {
        socket = null;
        stopHeartbeat();
        previousSocket.close(1000, "JobPilot 已重新配对");
    }
    connectSocket();
}


async function authorizeCurrentTab() {
    if (!sessionToken) {
        throw new Error("请先完成配对");
    }
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    const selection = tab?.id ? selectionForUrl(tab.url) : null;
    if (!tab?.id || !selection) {
        throw new Error("当前页面不是 HTTPS 岗位页或模拟申请页");
    }
    await chrome.scripting.executeScript({
        target: {tabId: tab.id},
        files: [
            "shared/protocol.js",
            "shared/universal_collector.js",
            "shared/viewport_capture.js",
            "adapters/mock.js",
            "adapters/boss.js",
            "content.js",
        ],
    });
    authorizedTabId = tab.id;
    tabSessionId = crypto.randomUUID();
    authorizedCollectorKey = selection.collectorKey;
    authorizedAdapterKey = selection.adapterKey;
    await chrome.storage.session.set({
        [AUTHORIZED_TAB_STORAGE_KEY]: {
            tabId: authorizedTabId,
            tabSessionId,
            collectorKey: authorizedCollectorKey,
            adapterKey: authorizedAdapterKey,
        },
    });
    await chrome.sidePanel.setOptions({
        tabId: tab.id,
        path: "sidepanel.html",
        enabled: selection.collectorKey === "universal",
    });
    sendEnvelope("tab_authorized", null, {
        tab_id: tab.id,
        url: tab.url,
        title: tab.title || "",
        collector_key: selection.collectorKey,
        adapter_key: selection.adapterKey,
    });
}


async function uploadJobEvidence(message, sender) {
    if (!JobPilotViewportCapture.matchesAuthorizedSender({
        senderTabId: sender.tab?.id,
        authorizedTabId,
        eventTabSessionId: message.tabSessionId,
        authorizedTabSessionId: tabSessionId,
    })) {
        throw new Error("岗位证据来自未授权标签页或过期会话");
    }
    const tab = await chrome.tabs.get(authorizedTabId);
    const [activeTab] = await chrome.tabs.query({active: true, currentWindow: true});
    if (
        normalizedPageUrl(tab.url) !==
        normalizedPageUrl(message.evidence.source_url)
    ) {
        throw new Error("授权标签页已变化");
    }
    const authorizedTabIsActive = activeTab?.id === authorizedTabId;

    let screenshotBlob = null;
    let screenshotSkippedReason = null;
    const needsScreenshot = JobPilotUniversalCollector.requiresScreenshot(
        message.evidence,
    );
    let screenshotAllowed = false;
    try {
        const configResponse = await fetch(`${API_BASE}/api/model-config`);
        if (configResponse.ok) {
            const config = await configResponse.json();
            screenshotAllowed = config.allow_page_screenshots === true;
        }
    } catch (_error) {
        screenshotAllowed = false;
    }
    if (
        JobPilotViewportCapture.shouldCaptureEvidence({
            requiresScreenshot: needsScreenshot,
        })
    ) {
        if (!screenshotAllowed) {
            screenshotSkippedReason = "screenshot_not_authorized";
        } else if (!authorizedTabIsActive) {
            screenshotSkippedReason = "tab_inactive";
        } else {
            try {
                const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, {
                    format: "png",
                });
                screenshotBlob =
                    await JobPilotViewportCapture.prepareViewportCapture(dataUrl);
                if (!screenshotBlob) {
                    screenshotSkippedReason = "screenshot_preparation_failed";
                }
            } catch (_error) {
                // A visible screenshot is an optional fallback. Keep the text
                // evidence usable when the active tab cannot be captured.
                screenshotSkippedReason = "screenshot_capture_failed";
            }
        }
    }

    const body = new FormData();
    body.set("task_id", String(message.taskId));
    body.set("tab_session_id", tabSessionId);
    body.set("page_identity", message.pageIdentity);
    body.set("evidence_json", JSON.stringify(message.evidence));
    if (screenshotBlob) {
        body.set("screenshot", screenshotBlob, "job-page.jpg");
    }
    const response = await fetch(`${API_BASE}/api/browser-extension/job-extraction`, {
        method: "POST",
        headers: {Authorization: `Bearer ${sessionToken}`},
        body,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        const error = new Error(payload.detail || "岗位页面提取失败");
        if (response.status === 401) {
            error.code = "session_auth_required";
        } else if (response.status === 403) {
            error.code = "screenshot_consent_required";
        } else if (response.status === 409) {
            error.code = "page_changed";
        } else if (response.status === 422) {
            error.code = "extraction_failed";
        } else if (response.status >= 500) {
            error.code = "vision_unavailable";
        } else {
            error.code = "extraction_failed";
        }
        throw error;
    }

    const currentTab = await chrome.tabs.get(authorizedTabId).catch(() => null);
    const identity = currentTab && authorizedAdapterKey !== "boss"
        ? await chrome.tabs.sendMessage(authorizedTabId, {
            type: "jobpilot_verify_identity",
            pageIdentity: message.pageIdentity,
        }).catch(() => null)
        : null;
    if (
        !currentTab ||
        normalizedPageUrl(currentTab.url) !== normalizedPageUrl(message.evidence.source_url) ||
        (
            authorizedAdapterKey !== "boss" &&
            (!identity?.ok || !identity.matches)
        )
    ) {
        sendEnvelope("page_changed", message.taskId, {
            page_identity: identity?.pageIdentity || null,
            url: currentTab?.url || null,
        });
        return;
    }
    sendEnvelope("job_page_collected", message.taskId, {
        page_identity: message.pageIdentity,
        extraction_response: payload,
        screenshot_skipped_reason: screenshotSkippedReason,
    });
}


async function reportPageIdentityChange(message, sender) {
    if (!JobPilotViewportCapture.matchesAuthorizedSender({
        senderTabId: sender.tab?.id,
        authorizedTabId,
        eventTabSessionId: message.tabSessionId,
        authorizedTabSessionId: tabSessionId,
    })) {
        throw new Error("页面变化来自未授权标签页或过期会话");
    }
    const response = await fetch(
        `${API_BASE}/api/browser-extension/job-page-identity-changed`,
        {
            method: "POST",
            headers: {
                Authorization: `Bearer ${sessionToken}`,
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                task_id: message.taskId,
                tab_session_id: message.tabSessionId,
                previous_page_identity: message.previousPageIdentity,
                page_identity: message.pageIdentity,
                url: message.url,
            }),
        },
    );
    if (!response.ok) {
        throw new Error("页面身份失效登记失败");
    }
    sendEnvelope("page_changed", message.taskId, {
        previous_page_identity: message.previousPageIdentity,
        page_identity: message.pageIdentity,
        url: message.url,
    });
}


function bytesToBase64(bytes) {
    let binary = "";
    const chunkSize = 0x8000;
    for (let index = 0; index < bytes.length; index += chunkSize) {
        binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize));
    }
    return btoa(binary);
}


async function fetchLocalFile(url) {
    const parsed = new URL(url, API_BASE);
    if (parsed.origin !== API_BASE) {
        throw new Error("只允许下载本地 JobPilot 文件");
    }
    const response = await fetch(parsed.href);
    if (!response.ok) {
        throw new Error("简历文件下载失败");
    }
    const bytes = new Uint8Array(await response.arrayBuffer());
    if (bytes.byteLength > 5 * 1024 * 1024) {
        throw new Error("简历文件超过 5 MB");
    }
    return {
        base64: bytesToBase64(bytes),
        contentType: response.headers.get("content-type") || "application/pdf",
    };
}


chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    (async () => {
        if (message.type === "get_status") {
            return {
                ok: true,
                connected: Boolean(socket && socket.readyState === WebSocket.OPEN),
                authorizedTabId,
                authorizedCollectorKey,
                authorizedAdapterKey,
            };
        }
        if (message.type === "pair") {
            await pair(message.code);
            return {ok: true};
        }
        if (message.type === "authorize_current_tab") {
            await authorizeCurrentTab();
            return {ok: true};
        }
        if (message.type === "fetch_file") {
            return {ok: true, ...(await fetchLocalFile(message.url))};
        }
        if (message.type === "extract_job_page") {
            await uploadJobEvidence(message, sender);
            return {ok: true};
        }
        if (message.type === "job_page_identity_changed") {
            await reportPageIdentityChange(message, sender);
            return {ok: true};
        }
        if (message.type === "open_side_panel") {
            if (!authorizedTabId || authorizedCollectorKey !== "universal") {
                throw new Error("请先授权 HTTPS 岗位页");
            }
            await chrome.sidePanel.open({tabId: authorizedTabId});
            return {ok: true};
        }
        if (message.type === "content_event") {
            if (sender.tab?.id !== authorizedTabId) {
                throw new Error("事件来自未授权标签页");
            }
            sendEnvelope(
                message.messageType,
                message.taskId,
                message.payload || {},
            );
            return {ok: true};
        }
        throw new Error("不支持的扩展消息");
    })().then(sendResponse).catch((error) => {
        sendResponse({
            ok: false,
            error: error.message,
            error_code: error.code || "content_script_error",
        });
    });
    return true;
});


chrome.tabs.onRemoved.addListener((tabId) => {
    if (tabId === authorizedTabId) {
        try {
            sendEnvelope("tab_unavailable", null, {reason: "tab_closed"});
        } catch (_error) {
            // The backend already treats a disconnected extension as paused.
        }
        authorizedTabId = null;
        tabSessionId = null;
        authorizedCollectorKey = null;
        authorizedAdapterKey = null;
        chrome.storage.session.remove(AUTHORIZED_TAB_STORAGE_KEY).catch(
            () => undefined,
        );
    }
});


async function restoreExtensionState() {
    const stored = await chrome.storage.session.get([
        "jobpilotSessionToken",
        AUTHORIZED_TAB_STORAGE_KEY,
    ]);
    sessionToken = stored.jobpilotSessionToken || null;
    const savedTab = stored[AUTHORIZED_TAB_STORAGE_KEY];
    if (
        savedTab &&
        Number.isInteger(savedTab.tabId) &&
        typeof savedTab.tabSessionId === "string" &&
        typeof savedTab.collectorKey === "string"
    ) {
        const tab = await chrome.tabs.get(savedTab.tabId).catch(() => null);
        const selection = tab ? selectionForUrl(tab.url) : null;
        const ping = tab
            ? await chrome.tabs.sendMessage(tab.id, {
                type: "jobpilot_ping",
            }).catch(() => null)
            : null;
        if (
            selection &&
            selection.collectorKey === savedTab.collectorKey &&
            selection.adapterKey === savedTab.adapterKey &&
            ping?.ok === true
        ) {
            authorizedTabId = savedTab.tabId;
            tabSessionId = savedTab.tabSessionId;
            authorizedCollectorKey = savedTab.collectorKey;
            authorizedAdapterKey = savedTab.adapterKey;
        } else {
            await chrome.storage.session.remove(
                AUTHORIZED_TAB_STORAGE_KEY,
            );
        }
    }
    connectSocket();
}


restoreExtensionState().catch(() => {
    sessionToken = null;
    connectSocket();
});
