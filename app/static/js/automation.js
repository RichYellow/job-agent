const automationNodes = {
    constraints: document.querySelector("#automation-constraints"),
    constraintsDisclosure: document.querySelector("#automation-constraints-disclosure"),
    constraintSummaryBadge: document.querySelector("#constraint-summary-badge"),
    taskList: document.querySelector("#automation-task-list"),
    taskPagination: document.querySelector("#automation-task-pagination"),
    clearEvents: document.querySelector("#automation-clear-events"),
    maintenanceMessage: document.querySelector(
        "#automation-task-maintenance-message"
    ),
    eventList: document.querySelector("#automation-event-list"),
    eventBackdrop: document.querySelector("#automation-event-backdrop"),
    refresh: document.querySelector("#automation-refresh"),
    browserStatus: document.querySelector("#browser-connection-status"),
    authorizedTab: document.querySelector("#browser-authorized-tab"),
    pairingCode: document.querySelector("#browser-pairing-code"),
    copyPairing: document.querySelector("#browser-copy-pairing"),
    createPairing: document.querySelector("#browser-create-pairing"),
    lastHeartbeat: document.querySelector("#browser-last-heartbeat"),
    assistantTabDot: document.querySelector("#assistant-tab-dot"),
    constraintSave: document.querySelector("#constraint-save"),
    constraintMessage: document.querySelector("#constraint-message"),
};

const automationState = {
    resumes: [],
    jobs: [],
    tasks: [],
    taskPage: 1,
    taskPageSize: 3,
    taskTotal: 0,
    taskTotalPages: 1,
    browser: null,
    constraints: null,
};

const automationStatusLabels = {
    draft: "草稿",
    ready: "已就绪",
    running: "分析中",
    waiting_user: "等待确认",
    succeeded: "已记录投递",
    failed: "失败",
    skipped: "已跳过",
    cancelled: "已终止",
};

const automationStepLabels = {
    collect_job_page: "读取岗位页面",
    inspect_job: "读取岗位信息",
    inspect_form: "识别表单字段",
    analyzing: "正在匹配分析",
    needs_job_confirmation: "等待确认岗位字段",
    analysis_ready: "已推荐并生成消息",
    not_recommended: "暂不推荐",
    needs_confirmation: "硬性条件待确认",
    fill_message: "填入首句消息",
    review_before_submit: "等待亲自发送",
    composer_unavailable: "未找到消息输入框",
    submission_confirmed: "已确认发送成功",
    page_changed: "页面已变化",
    collection_error: "页面读取失败",
    analysis_error: "模型解析异常",
    not_a_job_page: "非具体岗位详情页",
    vision_unavailable: "视觉识别不可用",
    session_auth_required: "扩展连接已失效",
    browser_connection: "浏览器连接中断",
    superseded: "已被新分析接续",
    skipped: "已跳过",
    cancelled: "已终止",
};

const automationReasonLabels = {
    manual_pause: "手动暂停",
    page_changed: "页面已变化",
    missing_fields: "字段缺失",
    login_required: "需要登录",
    captcha_required: "需要安全校验",
    browser_disconnected: "浏览器连接中断",
    not_connected: "浏览器未连接",
    not_recommended: "暂不推荐",
    needs_confirmation: "硬性条件待确认",
    needs_job_confirmation: "等待确认岗位字段",
    analysis_ready: "已推荐并生成消息",
    review_before_submit: "等待亲自发送",
    composer_unavailable: "未找到消息输入框",
};

function escapeAutomationHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

async function requestAutomationJson(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        const detail = Array.isArray(payload.detail)
            ? payload.detail.map((item) => item.msg).join("；")
            : payload.detail;
        throw new Error(detail || "请求失败，状态码：" + response.status);
    }
    return payload;
}

function splitAutomationList(value) {
    return String(value || "")
        .split(/[，,]/)
        .map((item) => item.trim())
        .filter(Boolean);
}

function optionalAutomationNumber(selector) {
    const input = document.querySelector(selector);
    const value = input ? input.value : "";
    return value ? Number(value) : null;
}

function buildAutomationConstraints() {
    return {
        include_keywords: splitAutomationList(document.querySelector("#constraint-include")?.value),
        exclude_keywords: splitAutomationList(document.querySelector("#constraint-exclude")?.value),
        locations: splitAutomationList(document.querySelector("#constraint-locations")?.value),
        remote_preference: document.querySelector("#constraint-remote")?.value || null,
        salary_min: optionalAutomationNumber("#constraint-salary-min"),
        salary_max: optionalAutomationNumber("#constraint-salary-max"),
        experience_levels: splitAutomationList(document.querySelector("#constraint-experience")?.value),
        education_levels: splitAutomationList(document.querySelector("#constraint-education")?.value),
        employment_types: splitAutomationList(document.querySelector("#constraint-employment")?.value),
        company_blacklist: splitAutomationList(document.querySelector("#constraint-companies")?.value),
        posted_within_days: optionalAutomationNumber("#constraint-days"),
        match_threshold: Number(document.querySelector("#constraint-match-threshold")?.value || 70),
    };
}

function countActiveHardConstraints(constraints) {
    if (!constraints) {
        return 0;
    }
    let count = 0;
    if (constraints.include_keywords?.length) {
        count += 1;
    }
    if (constraints.exclude_keywords?.length) {
        count += 1;
    }
    if (constraints.locations?.length) {
        count += 1;
    }
    if (constraints.salary_min != null || constraints.salary_max != null) {
        count += 1;
    }
    if (constraints.experience_levels?.length) {
        count += 1;
    }
    if (constraints.education_levels?.length) {
        count += 1;
    }
    if (constraints.employment_types?.length) {
        count += 1;
    }
    if (constraints.company_blacklist?.length) {
        count += 1;
    }
    return count;
}

function updateConstraintSummary(constraints) {
    if (!automationNodes.constraintSummaryBadge) {
        return;
    }
    const activeCount = countActiveHardConstraints(constraints);
    const threshold = constraints?.match_threshold ?? 70;
    const prefix = activeCount > 0
        ? `已启用 ${activeCount} 项硬性约束`
        : "未设置硬性约束（全部留空时不拦截）";
    automationNodes.constraintSummaryBadge.textContent =
        `${prefix} · 推荐分数线 ${threshold}`;
}

function renderAutomationConstraints(constraints) {
    if (!automationNodes.constraints) {
        return;
    }
    document.querySelector("#constraint-include").value = (constraints.include_keywords || []).join(", ");
    document.querySelector("#constraint-exclude").value = (constraints.exclude_keywords || []).join(", ");
    document.querySelector("#constraint-locations").value = (constraints.locations || []).join(", ");
    document.querySelector("#constraint-remote").value = constraints.remote_preference || "";
    document.querySelector("#constraint-salary-min").value = constraints.salary_min ?? "";
    document.querySelector("#constraint-salary-max").value = constraints.salary_max ?? "";
    document.querySelector("#constraint-experience").value = (constraints.experience_levels || []).join(", ");
    document.querySelector("#constraint-education").value = (constraints.education_levels || []).join(", ");
    document.querySelector("#constraint-employment").value = (constraints.employment_types || []).join(", ");
    document.querySelector("#constraint-companies").value = (constraints.company_blacklist || []).join(", ");
    document.querySelector("#constraint-days").value = constraints.posted_within_days ?? "";
    document.querySelector("#constraint-match-threshold").value = constraints.match_threshold ?? 70;
    updateConstraintSummary(constraints);
}

async function loadAutomationPreference() {
    if (!automationNodes.constraints) {
        return;
    }
    const preference = await requestAutomationJson("/api/automation-preference");
    automationState.constraints = preference.constraints;
    renderAutomationConstraints(preference.constraints);
}

async function saveAutomationPreference() {
    if (!automationNodes.constraintSave) {
        return;
    }
    automationNodes.constraintSave.disabled = true;
    automationNodes.constraintMessage.textContent = "";
    try {
        const preference = await requestAutomationJson(
            "/api/automation-preference",
            {
                method: "PUT",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({constraints: buildAutomationConstraints()}),
            }
        );
        automationState.constraints = preference.constraints;
        renderAutomationConstraints(preference.constraints);
        automationNodes.constraintMessage.textContent = "岗位约束已保存";
        automationNodes.constraintMessage.className = "form-message success";
    } catch (error) {
        automationNodes.constraintMessage.textContent = error.message;
        automationNodes.constraintMessage.className = "form-message error";
    } finally {
        automationNodes.constraintSave.disabled = false;
    }
}

function renderBrowserConnectionStatus() {
    const browser = automationState.browser;
    const authorizedTab = browser?.authorized_tab;
    if (automationNodes.assistantTabDot) {
        automationNodes.assistantTabDot.classList.toggle(
            "is-online",
            Boolean(browser?.connected)
        );
        automationNodes.assistantTabDot.classList.toggle(
            "is-offline",
            !browser?.connected
        );
    }
    if (!automationNodes.browserStatus) {
        return;
    }
    automationNodes.browserStatus.className = "";
    if (!browser?.connected) {
        automationNodes.browserStatus.textContent = "未连接";
        automationNodes.browserStatus.classList.add("is-offline");
        automationNodes.authorizedTab.textContent = "尚未授权岗位页面";
        automationNodes.lastHeartbeat.textContent = "请生成配对码，再到浏览器扩展弹窗中输入";
        return;
    }

    automationNodes.browserStatus.textContent = authorizedTab
        ? "已连接 · 页面已授权"
        : "已连接 · 等待页面授权";
    automationNodes.browserStatus.classList.add("is-online");
    if (authorizedTab) {
        const modeLabel = authorizedTab.adapter_key || authorizedTab.collector_key || "universal";
        automationNodes.authorizedTab.innerHTML =
            "<strong>" + escapeAutomationHtml(authorizedTab.title || "未命名页面") + "</strong>" +
            "<span>" + escapeAutomationHtml(authorizedTab.url) + "</span>" +
            "<small>采集/适配模式：" + escapeAutomationHtml(modeLabel) + "</small>";
    } else {
        automationNodes.authorizedTab.textContent = "请在扩展弹窗中授权当前招聘岗位页";
    }
    automationNodes.lastHeartbeat.textContent = browser.last_heartbeat_at
        ? "最近心跳：" + new Date(browser.last_heartbeat_at).toLocaleString()
        : "扩展已连接";
}

async function loadBrowserConnectionStatus() {
    try {
        automationState.browser = await requestAutomationJson(
            "/api/browser-extension/status"
        );
    } catch (error) {
        automationState.browser = null;
        if (automationNodes.lastHeartbeat) {
            automationNodes.lastHeartbeat.textContent = "状态读取失败：" + error.message;
        }
    }
    renderBrowserConnectionStatus();
}

async function createBrowserPairingCode() {
    if (!automationNodes.createPairing) {
        return;
    }
    automationNodes.createPairing.disabled = true;
    try {
        const challenge = await requestAutomationJson(
            "/api/browser-extension/pairing-code",
            {method: "POST"}
        );
        automationNodes.pairingCode.textContent = challenge.code;
        automationNodes.copyPairing.disabled = false;
        automationNodes.lastHeartbeat.textContent = "配对码 5 分钟内有效，请在浏览器扩展弹窗中输入";
    } catch (error) {
        automationNodes.pairingCode.textContent = "生成失败";
        automationNodes.copyPairing.disabled = true;
        automationNodes.lastHeartbeat.textContent = error.message;
    } finally {
        automationNodes.createPairing.disabled = false;
    }
}

async function copyBrowserPairingCode() {
    if (!automationNodes.pairingCode) {
        return;
    }
    const code = automationNodes.pairingCode.textContent.trim();
    if (!/^\d{6}$/.test(code)) {
        automationNodes.lastHeartbeat.textContent = "请先生成有效的六位配对码";
        automationNodes.copyPairing.disabled = true;
        return;
    }

    try {
        let copied = false;
        if (navigator.clipboard?.writeText) {
            try {
                await navigator.clipboard.writeText(code);
                copied = true;
            } catch {
                copied = false;
            }
        }
        if (!copied) {
            const helper = document.createElement("textarea");
            helper.value = code;
            helper.setAttribute("readonly", "");
            helper.style.position = "fixed";
            helper.style.opacity = "0";
            document.body.appendChild(helper);
            helper.select();
            copied = document.execCommand("copy");
            helper.remove();
        }
        if (!copied) {
            throw new Error("浏览器未允许复制");
        }
        const originalText = automationNodes.copyPairing.textContent;
        automationNodes.copyPairing.textContent = "已复制";
        automationNodes.lastHeartbeat.textContent = `配对码 ${code} 已复制`;
        window.setTimeout(() => {
            automationNodes.copyPairing.textContent = originalText;
        }, 1500);
    } catch (error) {
        automationNodes.lastHeartbeat.textContent =
            `复制失败，请手动选择六位配对码：${error.message}`;
    }
}

function renderAutomationTasks() {
    if (!automationNodes.taskList) {
        return;
    }
    if (!automationState.tasks.length) {
        automationNodes.taskList.innerHTML =
            '<div class="empty-state"><h3>暂无浏览器分析记录</h3><p>配对扩展后，在招聘详情页侧栏点击“分析当前岗位”即可在这里查看过程与排错记录。</p></div>';
        renderAutomationTaskPagination();
        return;
    }
    automationNodes.taskList.innerHTML = automationState.tasks.map((task) => {
        const resume = automationState.resumes.find((item) => item.id === task.resume_id);
        const job = automationState.jobs.find((item) => item.id === task.job_id);
        const mode = task.mode === "full_auto" ? "历史实验配置" : "浏览器实时分析";
        const score = task.draft?.analysis?.score;
        const scoreLabel = score != null ? `${score} 分` : "未打分";
        const actions = [];
        actions.push('<button class="button button-secondary" type="button" data-task-action="events">查看事件</button>');
        if (task.status === "ready") {
            actions.push('<button class="button button-primary" type="button" data-task-action="start">开始执行</button>');
        }
        if (task.status === "waiting_user") {
            actions.push('<button class="button button-primary" type="button" data-task-action="continue">重试 / 继续</button>');
            actions.push('<button class="button button-secondary" type="button" data-task-action="skip">跳过</button>');
        }
        if (["draft", "ready", "running", "waiting_user"].includes(task.status)) {
            actions.push('<button class="button button-secondary" type="button" data-task-action="cancel">终止</button>');
        }
        const stepLabel = automationStepLabels[task.current_step] || task.current_step || "尚未执行";
        const reasonLabel = automationReasonLabels[task.waiting_reason] || task.waiting_reason || "无";
        const reasonText = reasonLabel === stepLabel ? "同上" : reasonLabel;
        const jobLabel = job
            ? `${job.title} · ${job.company}`
            : (task.target_url || "尚未识别具体岗位");
        return (
            '<article class="automation-task-card" data-task-id="' + task.id + '">' +
                '<div class="automation-task-heading"><div><h4>' + escapeAutomationHtml(jobLabel) + '</h4><p>' + escapeAutomationHtml(mode) + '</p></div>' +
                '<span class="automation-task-status">' + escapeAutomationHtml(automationStatusLabels[task.status] || task.status) + '</span></div>' +
                '<div class="automation-task-meta">' +
                    '<div><span>使用简历</span><strong>' + escapeAutomationHtml(resume?.resume_name || "未知简历") + '</strong></div>' +
                    '<div><span>当前步骤</span><strong>' + escapeAutomationHtml(stepLabel) + '</strong></div>' +
                    '<div><span>匹配评分</span><strong>' + escapeAutomationHtml(scoreLabel) + '</strong></div>' +
                    '<div><span>等待原因</span><strong>' + escapeAutomationHtml(reasonText) + '</strong></div>' +
                '</div>' +
                '<div class="automation-task-actions">' + actions.join("") + '</div>' +
            '</article>'
        );
    }).join("");
    renderAutomationTaskPagination();
}

function renderAutomationTaskPagination() {
    if (!automationNodes.taskPagination) {
        return;
    }
    if (automationState.taskTotal === 0) {
        automationNodes.taskPagination.hidden = true;
        automationNodes.taskPagination.innerHTML = "";
        return;
    }
    const page = automationState.taskPage;
    const totalPages = automationState.taskTotalPages;
    automationNodes.taskPagination.hidden = false;
    automationNodes.taskPagination.innerHTML =
        '<span>第 ' + page + ' / ' + totalPages + ' 页 · 共 ' +
            automationState.taskTotal + ' 条</span>' +
        '<div class="pagination-actions">' +
            '<button class="button button-secondary" type="button" data-task-page="' +
                (page - 1) + '" ' + (page <= 1 ? "disabled" : "") +
            '>上一页</button>' +
            '<button class="button button-secondary" type="button" data-task-page="' +
                (page + 1) + '" ' + (page >= totalPages ? "disabled" : "") +
            '>下一页</button>' +
        '</div>';
}

function applyAutomationTaskPage(taskPage) {
    automationState.tasks = taskPage.items;
    automationState.taskPage = taskPage.page;
    automationState.taskPageSize = taskPage.page_size;
    automationState.taskTotal = taskPage.total;
    automationState.taskTotalPages = taskPage.total_pages;
}

async function loadAutomationTasks(page = automationState.taskPage) {
    if (!automationNodes.taskList) {
        return;
    }
    try {
        const taskPage = await requestAutomationJson(
            "/api/automation-tasks/page?include_terminal=true" +
            "&page=" + encodeURIComponent(page) +
            "&page_size=" + encodeURIComponent(automationState.taskPageSize)
        );
        applyAutomationTaskPage(taskPage);
        if (taskPage.page > taskPage.total_pages) {
            await loadAutomationTasks(taskPage.total_pages);
            return;
        }
        renderAutomationTasks();
    } catch (error) {
        automationNodes.taskList.innerHTML =
            '<div class="error-state">加载失败：' +
            escapeAutomationHtml(error.message) +
            "</div>";
        if (automationNodes.taskPagination) {
            automationNodes.taskPagination.hidden = true;
        }
    }
}

function closeAutomationEvents() {
    if (automationNodes.eventList) {
        automationNodes.eventList.hidden = true;
    }
    if (automationNodes.eventBackdrop) {
        automationNodes.eventBackdrop.hidden = true;
    }
}

async function clearUselessAutomationEvents() {
    if (!automationNodes.clearEvents) {
        return;
    }
    automationNodes.clearEvents.disabled = true;
    automationNodes.clearEvents.textContent = "正在清理……";
    automationNodes.maintenanceMessage.textContent = "";
    automationNodes.maintenanceMessage.className =
        "form-message automation-task-maintenance-message";
    try {
        const result = await requestAutomationJson(
            "/api/automation-tasks/events/cleanup",
            {method: "POST"}
        );
        closeAutomationEvents();
        automationNodes.maintenanceMessage.textContent =
            result.deleted_events > 0 || result.deleted_tasks > 0
                ? `已清理 ${result.deleted_events} 条无用事件和 ` +
                    `${result.deleted_tasks} 条未识别岗位的失败记录；` +
                    "有效记录已保留。"
                : "没有需要清理的无用事件或记录。";
        automationNodes.maintenanceMessage.classList.add("success");
        await loadAutomationTasks();
    } catch (error) {
        automationNodes.maintenanceMessage.textContent =
            "事件清理失败：" + error.message;
        automationNodes.maintenanceMessage.classList.add("error");
    } finally {
        automationNodes.clearEvents.disabled = false;
        automationNodes.clearEvents.textContent = "一键清空无用事件";
    }
}

function renderAutomationEvents(events, taskId) {
    if (!automationNodes.eventList || !automationNodes.eventBackdrop) {
        return;
    }
    automationNodes.eventList.hidden = false;
    automationNodes.eventBackdrop.hidden = false;
    automationNodes.eventList.innerHTML =
        '<div class="automation-event-heading"><div><h4 id="automation-event-title">分析记录 #' +
        escapeAutomationHtml(taskId) +
        ' 事件</h4><p>按发生顺序展示，敏感信息已脱敏。</p></div><button class="button button-secondary" type="button" data-close-events aria-label="关闭任务事件">关闭</button></div>' +
        events.map((event) => (
            '<div class="automation-event-item"><strong>#' + event.sequence + ' ' + escapeAutomationHtml(event.event_type) + '</strong><p>' + escapeAutomationHtml(event.message || "无说明") + '</p></div>'
        )).join("");
    automationNodes.eventList.querySelector("[data-close-events]")?.focus();
}

async function loadAutomationData() {
    if (!automationNodes.taskList) {
        return;
    }
    try {
        const results = await Promise.all([
            requestAutomationJson("/api/resumes"),
            requestAutomationJson("/api/jobs"),
            requestAutomationJson(
                "/api/automation-tasks/page?include_terminal=true" +
                "&page=" + encodeURIComponent(automationState.taskPage) +
                "&page_size=" + encodeURIComponent(automationState.taskPageSize)
            ),
        ]);
        automationState.resumes = results[0];
        automationState.jobs = results[1];
        if (results[2].page > results[2].total_pages) {
            results[2] = await requestAutomationJson(
                "/api/automation-tasks/page?include_terminal=true" +
                "&page=" + encodeURIComponent(results[2].total_pages) +
                "&page_size=" + encodeURIComponent(automationState.taskPageSize)
            );
        }
        applyAutomationTaskPage(results[2]);
        renderAutomationTasks();
    } catch (error) {
        automationNodes.taskList.innerHTML = '<div class="error-state">加载失败：' + escapeAutomationHtml(error.message) + '</div>';
    }
}

function openConstraintsIfTargeted() {
    if (
        window.location.hash === "#automation-constraints" &&
        automationNodes.constraintsDisclosure
    ) {
        automationNodes.constraintsDisclosure.open = true;
        automationNodes.constraints?.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
    }
}

automationNodes.taskList?.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-task-action]");
    const card = event.target.closest("[data-task-id]");
    if (!button || !card) {
        return;
    }
    const taskId = Number(card.dataset.taskId);
    try {
        if (button.dataset.taskAction === "events") {
            const events = await requestAutomationJson("/api/automation-tasks/" + taskId + "/events");
            renderAutomationEvents(events, taskId);
            return;
        }
        await requestAutomationJson("/api/automation-tasks/" + taskId + "/actions", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({action: button.dataset.taskAction}),
        });
        await loadAutomationData();
    } catch (error) {
        window.alert(error.message);
    }
});

automationNodes.taskPagination?.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-task-page]");
    if (!button || button.disabled) {
        return;
    }
    const requestedPage = Number(button.dataset.taskPage);
    if (!Number.isInteger(requestedPage) || requestedPage < 1) {
        return;
    }
    automationState.taskPage = requestedPage;
    await loadAutomationTasks(requestedPage);
});

automationNodes.eventList?.addEventListener("click", (event) => {
    if (event.target.closest("[data-close-events]")) {
        closeAutomationEvents();
    }
});

automationNodes.eventBackdrop?.addEventListener("click", closeAutomationEvents);

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && automationNodes.eventList && !automationNodes.eventList.hidden) {
        closeAutomationEvents();
    }
});

automationNodes.refresh?.addEventListener("click", loadAutomationData);
automationNodes.clearEvents?.addEventListener(
    "click",
    clearUselessAutomationEvents
);
automationNodes.copyPairing?.addEventListener("click", copyBrowserPairingCode);
automationNodes.createPairing?.addEventListener("click", createBrowserPairingCode);
automationNodes.constraintSave?.addEventListener("click", saveAutomationPreference);

window.addEventListener("hashchange", openConstraintsIfTargeted);
window.refreshBrowserAssistantPanel = loadAutomationData;

openConstraintsIfTargeted();
Promise.all([
    loadAutomationData(),
    loadBrowserConnectionStatus(),
    loadAutomationPreference(),
]);
window.setInterval(loadBrowserConnectionStatus, 5000);
