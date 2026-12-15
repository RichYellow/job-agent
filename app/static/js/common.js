const systemIndicator = document.querySelector(
    "#system-indicator"
);

const systemStatus = document.querySelector(
    "#system-status"
);

async function requestJson(url, options = {}) {
    const response = await fetch(url, options);

    let data = null;

    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (!response.ok) {
        const detail = data?.detail;

        let message = `请求失败：HTTP ${response.status}`;

        if (typeof detail === "string") {
            message = detail;
        }

        if (Array.isArray(detail)) {
            message = detail
                .map((item) => item.msg)
                .filter(Boolean)
                .join("；");
        }

        throw new Error(message);
    }

    return data;
}

function extractList(data) {
    if (Array.isArray(data)) {
        return data;
    }

    if (Array.isArray(data?.items)) {
        return data.items;
    }

    if (Array.isArray(data?.results)) {
        return data.results;
    }

    return [];
}

function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function renderPagination(
    container,
    { page, totalPages, total, pageAttr }
) {
    if (!container) {
        return;
    }

    if (!total) {
        container.hidden = true;
        container.innerHTML = "";
        return;
    }

    container.hidden = false;
    container.innerHTML = `
        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条
        </span>

        <div class="pagination-actions">
            <button
                class="button button-secondary"
                type="button"
                ${pageAttr}="${page - 1}"
                ${page <= 1 ? "disabled" : ""}
            >
                上一页
            </button>

            <button
                class="button button-secondary"
                type="button"
                ${pageAttr}="${page + 1}"
                ${page >= totalPages ? "disabled" : ""}
            >
                下一页
            </button>
        </div>
    `;
}

function formatDate(value) {
    if (!value) {
        return "暂无时间";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return value;
    }

    return date.toLocaleString("zh-CN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
    });
}

async function checkSystemStatus() {
    if (!systemIndicator || !systemStatus) {
        return;
    }

    systemIndicator.classList.remove("online", "offline");
    systemStatus.textContent = "正在连接后端";

    try {
        await requestJson("/api/health");

        systemIndicator.classList.add("online");
        systemStatus.textContent = "后端服务运行正常";
    } catch (error) {
        systemIndicator.classList.add("offline");
        systemStatus.textContent = "后端服务连接失败";

        console.error(error);
    }
}

checkSystemStatus();