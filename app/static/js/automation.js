const automationNodes = {
    form: document.querySelector("#automation-form"),
    resume: document.querySelector("#automation-resume"),
    job: document.querySelector("#automation-job"),
    targetUrl: document.querySelector("#automation-target-url"),
    semiFields: document.querySelector("#semi-auto-fields"),
    constraints: document.querySelector("#automation-constraints"),
    fullFields: document.querySelector("#full-auto-fields"),
    maxSubmissions: document.querySelector("#automation-max-submissions"),
    save: document.querySelector("#automation-save"),
    message: document.querySelector("#automation-form-message"),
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
    ready: "已保存",
    running: "运行中",
    waiting_user: "等待用户",
    succeeded: "已完成",
    failed: "失败",
    skipped: "已跳过",
    cancelled: "已终止",
};

const automationStepLabels = {
    not_recommended: "暂不推荐",
    needs_confirmation: "待确认",
    waiting_page: "等待页面",
    waiting_user: "等待用户",
    filling: "填写中",
    submitted: "已提交",
    opened: "已打开岗位页",
};

const automationReasonLabels = {
    manual_pause: "手动暂停",
    page_changed: "页面已变化",
    missing_fields: "字段缺失",
    login_required: "需要登录",
    not_connected: "浏览器未连接",
    not_recommended: "暂不推荐",
    needs_confirmation: "待确认",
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

function currentAutomationMode() {
    return document.querySelector('[name="automation-mode"]:checked').value;
}

function splitAutomationList(value) {
    return String(value || "")
        .split(/[，,]/)
        .map((item) => item.trim())
        .filter(Boolean);
}

function optionalAutomationNumber(selector) {
    const value = document.querySelector(selector).value;
    return value ? Number(value) : null;
}

function buildAutomationConstraints() {
    return {
        include_keywords: splitAutomationList(document.querySelector("#constraint-include").value),
        exclude_keywords: splitAutomationList(document.querySelector("#constraint-exclude").value),
        locations: splitAutomationList(document.querySelector("#constraint-locations").value),
        remote_preference: document.querySelector("#constraint-remote").value || null,
        salary_min: optionalAutomationNumber("#constraint-salary-min"),
        salary_max: optionalAutomationNumber("#constraint-salary-max"),
        experience_levels: splitAutomationList(document.querySelector("#constraint-experience").value),
        education_levels: splitAutomationList(document.querySelector("#constraint-education").value),
        employment_types: splitAutomationList(document.querySelector("#constraint-employment").value),
        company_blacklist: splitAutomationList(document.querySelector("#constraint-companies").value),
        posted_within_days: optionalAutomationNumber("#constraint-days"),
        match_threshold: Number(document.querySelector("#constraint-match-threshold").value || 70),
    };
}

function renderAutomationConstraints(constraints) {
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
}

async function loadAutomationPreference() {
    const preference = await requestAutomationJson("/api/automation-preference");
    automationState.constraints = preference.constraints;
    renderAutomationConstraints(preference.constraints);
}

async function saveAutomationPreference() {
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

function showAutomationMessage(message, type) {
    automationNodes.message.textContent = message;
    automationNodes.message.className = "form-message " + (type || "");
}

function renderBrowserConnectionStatus() {
    const browser = automationState.browser;
    const authorizedTab = browser?.authorized_tab;
    automationNodes.browserStatus.className = "";
    if (!browser?.connected) {
        automationNodes.browserStatus.textContent = "未连接";
        automationNodes.browserStatus.classList.add("is-offline");
        automationNodes.authorizedTab.textContent = "尚未授权申请页面";
        automationNodes.targetUrl.value = "";
        automationNodes.lastHeartbeat.textContent = "请生成配对码，再到 Edge 扩展中输入";
        return;
    }

    automationNodes.browserStatus.textContent = authorizedTab
        ? "已连接·页面已授权"
        : "已连接·等待页面授权";
    automationNodes.browserStatus.classList.add("is-online");
    if (authorizedTab) {
        automationNodes.authorizedTab.innerHTML =
            "<strong>" + escapeAutomationHtml(authorizedTab.title || "未命名页面") + "</strong>" +
            "<span>" + escapeAutomationHtml(authorizedTab.url) + "</span>" +
            "<small>适配器：" + escapeAutomationHtml(authorizedTab.adapter_key) + "</small>";
        automationNodes.targetUrl.value = authorizedTab.url;
    } else {
        automationNodes.authorizedTab.textContent = "请在扩展中授权当前申请页面";
        automationNodes.targetUrl.value = "";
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
        automationNodes.lastHeartbeat.textContent = "状态读取失败：" + error.message;
    }
    renderBrowserConnectionStatus();
}

async function createBrowserPairingCode() {
    automationNodes.createPairing.disabled = true;
    try {
        const challenge = await requestAutomationJson(
            "/api/browser-extension/pairing-code",
            {method: "POST"}
        );
        automationNodes.pairingCode.textContent = challenge.code;
        automationNodes.copyPairing.disabled = false;
        automationNodes.lastHeartbeat.textContent = "配对码 5 分钟内有效，请在 Edge 扩展中输入";
    } catch (error) {
        automationNodes.pairingCode.textContent = "生成失败";
        automationNodes.copyPairing.disabled = true;
        automationNodes.lastHeartbeat.textContent = error.message;
    } finally {
        automationNodes.createPairing.disabled = false;
    }
}


async function copyBrowserPairingCode() {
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

function updateAutomationMode() {
    const fullAuto = currentAutomationMode() === "full_auto";
    automationNodes.semiFields.hidden = fullAuto;
    automationNodes.constraints.hidden = !fullAuto;
    automationNodes.fullFields.hidden = !fullAuto;
    automationNodes.job.required = !fullAuto;
    automationNodes.maxSubmissions.required = fullAuto;
    automationNodes.save.textContent = fullAuto
        ? "保存实验性配置"
        : "保存半自动任务";
    showAutomationMessage("", "");
}

function renderAutomationOptions() {
    automationNodes.resume.innerHTML = '<option value="">请选择简历</option>' +
        automationState.resumes.map((resume) => (
            '<option value="' + resume.id + '">' +
            escapeAutomationHtml(resume.resume_name) + " · " +
            escapeAutomationHtml(resume.full_name) +
            "</option>"
        )).join("");
    automationNodes.job.innerHTML = '<option value="">请选择岗位</option>' +
        automationState.jobs.map((job) => (
            '<option value="' + job.id + '">' +
            escapeAutomationHtml(job.title) + " · " +
            escapeAutomationHtml(job.company) +
            "</option>"
        )).join("");

    const params = new URLSearchParams(window.location.search);
    if (params.get("resume_id")) {
        automationNodes.resume.value = params.get("resume_id");
    }
    if (params.get("job_id")) {
        automationNodes.job.value = params.get("job_id");
    }
    if (params.get("mode") === "full_auto") {
        document.querySelector('[name="automation-mode"][value="full_auto"]').checked = true;
    }
    updateAutomationMode();
}

function renderAutomationTasks() {
    if (!automationState.tasks.length) {
        automationNodes.taskList.innerHTML = '<div class="empty-state"><h3>暂无自动投递任务</h3><p>在左侧保存任务配置后会显示在这里。</p></div>';
        renderAutomationTaskPagination();
        return;
    }
    automationNodes.taskList.innerHTML = automationState.tasks.map((task) => {
        const resume = automationState.resumes.find((item) => item.id === task.resume_id);
        const job = automationState.jobs.find((item) => item.id === task.job_id);
        const mode = task.mode === "full_auto" ? "全自动（实验性）" : "半自动";
        const actions = [];
        actions.push('<button class="button button-secondary" type="button" data-task-action="events">查看事件</button>');
        if (task.status === "ready") {
            actions.push('<button class="button button-primary" type="button" data-task-action="start">开始填写</button>');
        }
        if (task.status === "waiting_user") {
            actions.push('<button class="button button-primary" type="button" data-task-action="continue">继续</button>');
            actions.push('<button class="button button-secondary" type="button" data-task-action="skip">跳过</button>');
        }
        if (["draft", "ready", "running", "waiting_user"].includes(task.status)) {
            actions.push('<button class="button button-secondary" type="button" data-task-action="cancel">终止</button>');
        }
        const stepLabel = automationStepLabels[task.current_step] || task.current_step || "尚未执行";
        const reasonLabel = automationReasonLabels[task.waiting_reason] || task.waiting_reason || "无";
        const reasonText = reasonLabel === stepLabel ? "同上" : reasonLabel;
        return (
            '<article class="automation-task-card" data-task-id="' + task.id + '">' +
                '<div class="automation-task-heading"><div><h4>' + escapeAutomationHtml(mode) + '</h4><p>' + escapeAutomationHtml(job?.title || "按约束筛选岗位") + '</p></div>' +
                '<span class="automation-task-status">' + escapeAutomationHtml(automationStatusLabels[task.status] || task.status) + '</span></div>' +
                '<div class="automation-task-meta">' +
                    '<div><span>使用简历</span><strong>' + escapeAutomationHtml(resume?.resume_name || "未知简历") + '</strong></div>' +
                    '<div><span>当前步骤</span><strong>' + escapeAutomationHtml(stepLabel) + '</strong></div>' +
                    '<div><span>单次上限</span><strong>' + escapeAutomationHtml(task.max_submissions || "单岗位") + '</strong></div>' +
                    '<div><span>等待原因</span><strong>' + escapeAutomationHtml(reasonText) + '</strong></div>' +
                '</div>' +
                '<div class="automation-task-actions">' + actions.join("") + '</div>' +
            '</article>'
        );
    }).join("");
    renderAutomationTaskPagination();
}

function renderAutomationTaskPagination() {
    if (automationState.taskTotal === 0) {
        automationNodes.taskPagination.hidden = true;
        automationNodes.taskPagination.innerHTML = "";
        return;
    }
    const page = automationState.taskPage;
    const totalPages = automationState.taskTotalPages;
    automationNodes.taskPagination.hidden = false;
    automationNodes.taskPagination.innerHTML =
        '<button class="button button-secondary" type="button" data-task-page="' +
            (page - 1) + '" ' + (page <= 1 ? "disabled" : "") +
        '>上一页</button>' +
        '<span>第 ' + page + ' / ' + totalPages + ' 页 · 共 ' +
            automationState.taskTotal + ' 条</span>' +
        '<button class="button button-secondary" type="button" data-task-page="' +
            (page + 1) + '" ' + (page >= totalPages ? "disabled" : "") +
        '>下一页</button>';
}

function applyAutomationTaskPage(taskPage) {
    automationState.tasks = taskPage.items;
    automationState.taskPage = taskPage.page;
    automationState.taskPageSize = taskPage.page_size;
    automationState.taskTotal = taskPage.total;
    automationState.taskTotalPages = taskPage.total_pages;
}

async function loadAutomationTasks(page = automationState.taskPage) {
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
        automationNodes.taskPagination.hidden = true;
    }
}

function closeAutomationEvents() {
    automationNodes.eventList.hidden = true;
    automationNodes.eventBackdrop.hidden = true;
}

async function clearUselessAutomationEvents() {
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
                    `${result.deleted_tasks} 个未识别岗位的失败任务；` +
                    "有效记录已保留。"
                : "没有需要清理的无用事件或任务。";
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
    automationNodes.eventList.hidden = false;
    automationNodes.eventBackdrop.hidden = false;
    automationNodes.eventList.innerHTML = '<div class="automation-event-heading"><div><h4 id="automation-event-title">任务 #' + escapeAutomationHtml(taskId) + ' 事件</h4><p>按发生顺序展示，敏感信息已脱敏。</p></div><button class="button button-secondary" type="button" data-close-events aria-label="关闭任务事件">关闭</button></div>' +
        events.map((event) => (
            '<div class="automation-event-item"><strong>#' + event.sequence + ' ' + escapeAutomationHtml(event.event_type) + '</strong><p>' + escapeAutomationHtml(event.message || "无说明") + '</p></div>'
        )).join("");
    automationNodes.eventList.querySelector("[data-close-events]")?.focus();
}

async function loadAutomationData() {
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
        renderAutomationOptions();
        renderAutomationTasks();
    } catch (error) {
        automationNodes.taskList.innerHTML = '<div class="error-state">加载失败：' + escapeAutomationHtml(error.message) + '</div>';
    }
}

function buildAutomationPayload() {
    const mode = currentAutomationMode();
    if (mode === "semi_auto") {
        const authorizedTab = automationState.browser?.authorized_tab;
        if (!automationState.browser?.connected || !authorizedTab) {
            throw new Error("请先连接 Edge 扩展并授权当前申请页面");
        }
        return {
            mode,
            resume_id: Number(automationNodes.resume.value),
            job_id: Number(automationNodes.job.value),
            target_url: authorizedTab.url,
            adapter_key: authorizedTab.adapter_key,
        };
    }
    return {
        mode,
        resume_id: Number(automationNodes.resume.value),
        adapter_key: "experimental",
        max_submissions: Number(automationNodes.maxSubmissions.value),
        constraints: buildAutomationConstraints(),
    };
}

automationNodes.form.addEventListener("submit", async (event) => {
    event.preventDefault();
    automationNodes.save.disabled = true;
    try {
        const task = await requestAutomationJson("/api/automation-tasks", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(buildAutomationPayload()),
        });
        showAutomationMessage(
            task.mode === "full_auto"
                ? "实验性约束配置已保存；当前不会执行真实网站操作。"
                : "半自动任务已就绪，可在任务卡中开始填写。",
            "success"
        );
        automationState.taskPage = 1;
        await loadAutomationData();
    } catch (error) {
        showAutomationMessage(error.message, "error");
    } finally {
        automationNodes.save.disabled = false;
    }
});

automationNodes.taskList.addEventListener("click", async (event) => {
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

automationNodes.taskPagination.addEventListener("click", async (event) => {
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

automationNodes.eventList.addEventListener("click", (event) => {
    if (event.target.closest("[data-close-events]")) {
        closeAutomationEvents();
    }
});

automationNodes.eventBackdrop.addEventListener("click", closeAutomationEvents);

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !automationNodes.eventList.hidden) {
        closeAutomationEvents();
    }
});

document.querySelectorAll('[name="automation-mode"]').forEach((input) => {
    input.addEventListener("change", updateAutomationMode);
});
automationNodes.refresh.addEventListener("click", loadAutomationData);
automationNodes.clearEvents.addEventListener(
    "click",
    clearUselessAutomationEvents
);
automationNodes.copyPairing.addEventListener("click", copyBrowserPairingCode);
automationNodes.createPairing.addEventListener("click", createBrowserPairingCode);
automationNodes.constraintSave.addEventListener("click", saveAutomationPreference);

updateAutomationMode();
Promise.all([
    loadAutomationData(),
    loadBrowserConnectionStatus(),
    loadAutomationPreference(),
]);
window.setInterval(loadBrowserConnectionStatus, 5000);
