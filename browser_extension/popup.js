const pairingPanel = document.querySelector("#pairing-panel");
const authorizationPanel = document.querySelector("#authorization-panel");
const pairingCode = document.querySelector("#pairing-code");
const pairButton = document.querySelector("#pair-button");
const authorizeButton = document.querySelector("#authorize-button");
const openSidepanelButton = document.querySelector("#open-sidepanel-button");
const connectionStatus = document.querySelector("#connection-status");
const currentTab = document.querySelector("#current-tab");
const popupMessage = document.querySelector("#popup-message");


function showMessage(message, kind = "") {
    popupMessage.textContent = message;
    popupMessage.className = kind;
}


async function sendBackgroundMessage(message) {
    const response = await chrome.runtime.sendMessage(message);
    if (!response?.ok) {
        throw new Error(response?.error || "扩展操作失败");
    }
    return response;
}


async function refreshStatus() {
    try {
        const response = await sendBackgroundMessage({type: "get_status"});
        const connected = Boolean(response.connected);
        pairingPanel.hidden = connected;
        authorizationPanel.hidden = !connected;
        connectionStatus.textContent = connected
            ? "已连接本地 JobPilot"
            : "尚未连接本地 JobPilot";
        if (connected) {
            const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
            currentTab.textContent = tab?.title || tab?.url || "未找到当前页面";
            openSidepanelButton.hidden = response.authorizedCollectorKey !== "universal";
        }
    } catch (error) {
        showMessage(error.message, "error");
    }
}


pairButton.addEventListener("click", async () => {
    const code = pairingCode.value.trim();
    if (!/^\d{6}$/.test(code)) {
        showMessage("请输入 6 位配对码", "error");
        return;
    }
    pairButton.disabled = true;
    try {
        await sendBackgroundMessage({type: "pair", code});
        showMessage("配对成功", "success");
        await refreshStatus();
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        pairButton.disabled = false;
    }
});


authorizeButton.addEventListener("click", async () => {
    authorizeButton.disabled = true;
    try {
        await sendBackgroundMessage({type: "authorize_current_tab"});
        showMessage("当前页面已授权", "success");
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
