const pairingPanel = document.querySelector("#pairing-panel");
const authorizationPanel = document.querySelector("#authorization-panel");
const pairingCode = document.querySelector("#pairing-code");
const pairButton = document.querySelector("#pair-button");
const authorizeButton = document.querySelector("#authorize-button");
const openSidepanelButton = document.querySelector("#open-sidepanel-button");
const connectionBadge = document.querySelector("#connection-badge");
const connectionStatus = document.querySelector("#connection-status");
const currentTab = document.querySelector("#current-tab");
const currentTabHost = document.querySelector("#current-tab-host");
const popupMessage = document.querySelector("#popup-message");


function showMessage(message, kind = "") {
    popupMessage.textContent = message;
    popupMessage.className = kind ? `form-message ${kind}` : "form-message";
}


async function sendBackgroundMessage(message) {
    const response = await chrome.runtime.sendMessage(message);
    if (!response?.ok) {
        throw new Error(response?.error || "扩展操作失败");
    }
    return response;
}


function extractHostLabel(url) {
    if (!url) {
        return "";
    }
    try {
        const parsed = new URL(url);
        return `${parsed.host}${parsed.pathname === "/" ? "" : parsed.pathname}`;
    } catch {
        return url;
    }
}


function syncButtonHierarchy(canOpenSidepanel) {
    openSidepanelButton.hidden = !canOpenSidepanel;
    authorizeButton.classList.toggle("btn-primary", !canOpenSidepanel);
    authorizeButton.classList.toggle("btn-secondary", canOpenSidepanel);
}


async function refreshStatus() {
    try {
        const response = await sendBackgroundMessage({type: "get_status"});
        const connected = Boolean(response.connected);
        pairingPanel.hidden = connected;
        authorizationPanel.hidden = !connected;
        connectionBadge.dataset.state = connected ? "online" : "offline";
        connectionStatus.textContent = connected ? "已连接" : "未连接";
        if (connected) {
            const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
            currentTab.textContent = tab?.title || tab?.url || "未找到当前页面";
            const hostLabel = extractHostLabel(tab?.url);
            currentTabHost.textContent = hostLabel;
            currentTabHost.hidden = !hostLabel;
            syncButtonHierarchy(response.authorizedCollectorKey === "universal");
        }
    } catch (error) {
        connectionBadge.dataset.state = "offline";
        connectionStatus.textContent = "异常";
        showMessage(error.message, "error");
    }
}


async function handlePair() {
    const code = pairingCode.value.trim();
    if (!/^\d{6}$/.test(code)) {
        showMessage("请输入 6 位配对码", "error");
        pairingCode.focus();
        return;
    }
    pairButton.disabled = true;
    try {
        await sendBackgroundMessage({type: "pair", code});
        showMessage("配对成功，已连接本地 JobPilot", "success");
        await refreshStatus();
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        pairButton.disabled = false;
    }
}


pairingCode.addEventListener("input", () => {
    const digits = pairingCode.value.replace(/\D/g, "").slice(0, 6);
    if (pairingCode.value !== digits) {
        pairingCode.value = digits;
    }
});

pairingCode.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        handlePair();
    }
});

pairButton.addEventListener("click", handlePair);


authorizeButton.addEventListener("click", async () => {
    authorizeButton.disabled = true;
    try {
        await sendBackgroundMessage({type: "authorize_current_tab"});
        showMessage("当前页面已授权，可以打开分析侧栏", "success");
        await refreshStatus();
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        authorizeButton.disabled = false;
    }
});


openSidepanelButton.addEventListener("click", async () => {
    try {
        await sendBackgroundMessage({type: "open_side_panel"});
        window.close();
    } catch (error) {
        showMessage(error.message, "error");
    }
});


refreshStatus();
