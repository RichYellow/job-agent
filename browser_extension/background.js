importScripts(
    "shared/protocol.js",
    "shared/universal_collector.js",
    "adapters/mock.js",
    "adapters/boss.js",
);

const API_BASE = "http://127.0.0.1:8000";
const WS_BASE = "ws://127.0.0.1:8000";
const HEARTBEAT_INTERVAL_MS = 20_000;
const MAX_RECONNECT_ATTEMPTS = 5;

let sessionToken = null;
let socket = null;
let heartbeatTimer = null;
let reconnectAttempts = 0;
let authorizedTabId = null;
let tabSessionId = null;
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
    if (!["inspect_form", "fill_form", "inspect_job", "fill_message"].includes(envelope.message_type)) {
        return;
    }
    if (!authorizedTabId || envelope.tab_session_id !== tabSessionId) {
        sendEnvelope("tab_unavailable", envelope.task_id, {
            reason: "tab_session_mismatch",
        });
        return;
    }
    const tab = await chrome.tabs.get(authorizedTabId).catch(() => null);
    const selected = tab ? adapterForUrl(tab.url) : null;
    if (!selected || selected.key !== authorizedAdapterKey) {
        sendEnvelope("tab_unavailable", envelope.task_id, {
            reason: "tab_unavailable",
        });
        authorizedTabId = null;
        tabSessionId = null;
        authorizedAdapterKey = null;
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
    socket = new WebSocket(
        `${WS_BASE}/api/browser-extension/ws?token=${encodeURIComponent(sessionToken)}`,
    );
    socket.addEventListener("open", () => {
        reconnectAttempts = 0;
        startHeartbeat();
    });
    socket.addEventListener("message", async (event) => {
        try {
            await handleServerCommand(JSON.parse(event.data));
        } catch (_error) {
            // Invalid server messages are ignored; no page action is taken.
        }
    });
    socket.addEventListener("close", () => {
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
    sessionToken = payload.token;
    await chrome.storage.session.set({jobpilotSessionToken: sessionToken});
    connectSocket();
}


async function authorizeCurrentTab() {
    if (!sessionToken) {
        throw new Error("请先完成配对");
    }
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    const selected = tab?.id ? adapterForUrl(tab.url) : null;
    if (!tab?.id || !selected) {
        throw new Error("当前页面不是已支持的具体岗位页或模拟申请页");
    }
    await chrome.scripting.executeScript({
        target: {tabId: tab.id},
        files: [
            "shared/protocol.js",
            "shared/universal_collector.js",
            "adapters/mock.js",
            "adapters/boss.js",
            "content.js",
        ],
    });
    authorizedTabId = tab.id;
    tabSessionId = crypto.randomUUID();
    authorizedAdapterKey = selected.key;
    await chrome.sidePanel.setOptions({
        tabId: tab.id,
        path: "sidepanel.html",
        enabled: selected.key === "boss",
    });
    sendEnvelope("tab_authorized", null, {
        tab_id: tab.id,
        url: tab.url,
        title: tab.title || "",
        adapter_key: selected.key,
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
        if (message.type === "open_side_panel") {
            if (!authorizedTabId || authorizedAdapterKey !== "boss") {
                throw new Error("请先授权 BOSS 具体岗位页");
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
        sendResponse({ok: false, error: error.message});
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
        authorizedAdapterKey = null;
    }
});


chrome.storage.session.get("jobpilotSessionToken").then((stored) => {
    sessionToken = stored.jobpilotSessionToken || null;
    connectSocket();
});
