const API_BASE = globalThis.JobPilotConfig.serviceBaseUrl;

const nodes = {
    resume: document.querySelector("#resume-select"),
    analyze: document.querySelector("#analyze-button"),
    constraints: document.querySelector("#constraint-summary"),
    constraintDetails: document.querySelector("#constraint-detail-list"),
    editConstraintsLink: document.querySelector("#edit-constraints-link"),
    confirmationPanel: document.querySelector("#job-confirmation-panel"),
    detailsDisclosure: document.querySelector("#job-details-disclosure"),
    confirmationHeading: document.querySelector("#job-details-heading"),
    confirmationSubtitle: document.querySelector("#job-details-subtitle"),
    evidenceHeading: document.querySelector("#evidence-heading"),
    evidenceList: document.querySelector("#job-evidence-list"),
    confirmActionBar: document.querySelector("#confirm-action-bar"),
    confirmJob: document.querySelector("#confirm-job-button"),
    analysisPanel: document.querySelector("#analysis-panel"),
    score: document.querySelector("#match-score"),
    badge: document.querySelector("#recommendation-badge"),
    hardChecks: document.querySelector("#hard-checks"),
    strengths: document.querySelector("#strengths"),
    risks: document.querySelector("#risks"),
    message: document.querySelector("#message-editor"),
    messageCount: document.querySelector("#message-count"),
    override: document.querySelector("#override-button"),
    copy: document.querySelector("#copy-button"),
    fill: document.querySelector("#fill-button"),
    statusBanner: document.querySelector("#status-banner"),
    status: document.querySelector("#state-message"),
    error: document.querySelector("#panel-error"),
};

const state = {
    connection: {connected: false},
    constraints: {},
    task: null,
    boundTabSessionId: null,
    confirmationTaskId: null,
    confirmationOriginal: {},
    disclosureSyncedKey: null,
    primaryAction: "analyze",
    copyFeedbackTimer: null,
};

const confirmationInputs = Object.fromEntries(
    [...document.querySelectorAll("[data-job-field]")].map((node) => [
        node.dataset.jobField,
        node,
    ]),
);

const confidenceLabels = {
    explicit: "页面明确提供",
    inferred: "模型推断",
    missing: "需要确认",
    user_confirmed: "已由你确认",
};

const fieldNames = {
    title: "岗位名称",
    company: "公司名称",
    location: "工作地点",
    salary_min: "最低月薪",
    salary_max: "最高月薪",
    salary_text: "薪资原文",
    experience_level: "经验要求",
    education_level: "学历要求",
    employment_type: "用工类型",
    description: "职位描述",
    requirements: "任职要求",
};

const LOADING_STATES = new Set([
    "reading",
    "collecting_page",
    "capturing_viewport",
    "extracting_job",
    "analyzing",
]);

const OK_STATES = new Set(["ready", "recommended", "filled", "confirmed"]);

const WARN_STATES = new Set([
    "needs_job_confirmation",
    "needs_confirmation",
    "waiting_user",
    "page_changed",
    "unsupported_page",
]);

const DANGER_STATES = new Set([
    "disconnected",
    "not_a_job_page",
    "session_auth_required",
    "vision_unavailable",
    "analysis_error",
    "collection_error",
    "not_recommended",
    "error",
]);


async function request(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(payload.detail || `请求失败（${response.status}）`);
    }
    return payload;
}


function replaceList(node, values, emptyText) {
    node.replaceChildren();
    const items = values.length ? values : [emptyText];
    for (const value of items) {
        const item = document.createElement("li");
        item.textContent = value;
        node.append(item);
    }
}


function stateTone(panelState) {
    if (LOADING_STATES.has(panelState)) {
        return "loading";
    }
    if (OK_STATES.has(panelState)) {
        return "ok";
    }
    if (WARN_STATES.has(panelState)) {
        return "warn";
    }
    if (DANGER_STATES.has(panelState)) {
        return "danger";
    }
    return "idle";
}


function stateLabel(panelState) {
    return {
        disconnected: "请先在扩展弹窗中连接 JobPilot",
        unsupported_page: "请授权一个 HTTPS 岗位详情页",
        ready: "已就绪，可分析当前岗位",
        reading: "正在读取当前页面可见岗位信息…",
        collecting_page: "正在收集当前岗位页的可见信息…",
        capturing_viewport: "正在截取当前可见页面用于辅助识别…",
        extracting_job: "正在识别岗位字段…",
        analyzing: "正在执行岗位约束和简历匹配…",
        needs_job_confirmation: "部分岗位信息需要你核对后再分析",
        not_a_job_page: "当前页面不像具体岗位详情页，请切换页面后重试",
        session_auth_required: "浏览器连接已失效，请在扩展弹窗中重新配对",
        vision_unavailable: "视觉识别暂不可用，请核对页面或模型设置",
        analysis_error: "岗位页面已读取，但模型结果格式异常，请重试或检查模型设置",
        collection_error: "岗位页面读取失败，请检查页面后重试",
        page_changed: "岗位页面已变化，请重新分析当前页面",
        recommended: "该岗位达到推荐阈值",
        not_recommended: "该岗位暂不推荐，可人工决定是否继续",
        needs_confirmation: "岗位关键信息不足，需要你确认",
        filled: "消息已填入，请在招聘页面检查并亲自发送",
        waiting_user: "任务暂停，等待你处理当前页面",
        confirmed: "已观察到明确发送成功证据并记录",
        error: "任务发生错误，请重新分析",
    }[panelState] || "等待操作";
}


function updateMessageCount() {
    if (!nodes.messageCount) {
        return;
    }
    const maxLen = nodes.message.maxLength > 0 ? nodes.message.maxLength : 500;
    nodes.messageCount.textContent = `${nodes.message.value.length} / ${maxLen}`;
}


function fieldDisplayValue(field, value) {
    if (field === "requirements") {
        return Array.isArray(value) ? value.join("\n") : "";
    }
    return value ?? "";
}


function renderJobConfirmation(panelState) {
    const {job, editable} = JobPilotSidePanelState.jobDetailsForPanel(
        state.task,
        panelState,
    );
    const show = Boolean(job);
    nodes.confirmationPanel.hidden = !show;
    if (!show) {
        if (state.task?.current_step !== "needs_job_confirmation") {
            state.confirmationTaskId = null;
            state.confirmationOriginal = {};
            state.disclosureSyncedKey = null;
        }
        return;
    }

    const task = state.task;
    const required = new Set(task?.draft?.requires_confirmation || []);
    const disclosureKey = `${task?.id || "none"}:${editable ? "edit" : "read"}`;
    if (state.disclosureSyncedKey !== disclosureKey) {
        state.disclosureSyncedKey = disclosureKey;
        nodes.detailsDisclosure.open = editable;
    }

    if (state.confirmationTaskId !== task?.id) {
        state.confirmationTaskId = task?.id || null;
        state.confirmationOriginal = {};
        for (const [field, input] of Object.entries(confirmationInputs)) {
            const displayValue = fieldDisplayValue(field, job[field]);
            input.value = String(displayValue);
            input.readOnly = !editable;
            state.confirmationOriginal[field] = String(displayValue);
        }
    }
    nodes.confirmationHeading.textContent = editable
        ? "确认岗位信息"
        : "识别到的岗位信息";

    const jobMeta = [job.title, job.company, job.salary_text]
        .filter(Boolean)
        .join(" · ");
    nodes.confirmationSubtitle.textContent = editable
        ? "请核对标记为“需要确认”的字段，修改后继续匹配。"
        : (jobMeta || "点击展开核对识别字段与证据");

    for (const [field, input] of Object.entries(confirmationInputs)) {
        input.readOnly = !editable;
        input.classList.toggle("needs-attention", editable && required.has(field));
    }

    const evidence = job.field_evidence || {};
    for (const label of document.querySelectorAll("[data-confidence-for]")) {
        const field = label.dataset.confidenceFor;
        const confidence = evidence[field]?.confidence || "missing";
        const needsConfirm = required.has(field);
        label.textContent = needsConfirm
            ? "需要确认"
            : (confidenceLabels[confidence] || confidence);
        label.dataset.confidence = needsConfirm ? "missing" : confidence;
        label.classList.toggle("needs-confirmation", needsConfirm);
    }

    const evidenceEntries = Object.entries(evidence);
    nodes.evidenceHeading.textContent = evidenceEntries.length
        ? `字段证据（${evidenceEntries.length}）`
        : "字段证据";
    nodes.evidenceList.replaceChildren();
    if (!evidenceEntries.length) {
        const emptyRow = document.createElement("li");
        emptyRow.textContent = "暂无字段证据记录";
        nodes.evidenceList.append(emptyRow);
    } else {
        for (const [field, item] of evidenceEntries) {
            const row = document.createElement("li");
            const fieldLabel = fieldNames[field] || field;
            const confLabel = confidenceLabels[item?.confidence] || item?.confidence || "未知";
            const sourceLabel = item?.evidence_type || "未知来源";
            const excerpt = item?.excerpt ? ` · ${item.excerpt}` : "";
            row.textContent = `${fieldLabel}：${confLabel} · ${sourceLabel}${excerpt}`;
            nodes.evidenceList.append(row);
        }
    }
}


function render() {
    const tab = state.connection.authorized_tab;
    const panelState = JobPilotSidePanelState.deriveSidePanelState({
        connection: state.connection,
        tab,
        task: state.task,
    });
    const actions = JobPilotSidePanelState.availableActions(panelState, state.task);
    const composerUnavailable = state.task?.current_step === "composer_unavailable";
    nodes.status.textContent = composerUnavailable
        ? "请先在招聘页面亲自点击“立即沟通”，再重试填入"
        : stateLabel(panelState);
    nodes.statusBanner.dataset.tone = composerUnavailable ? "warn" : stateTone(panelState);

    const retry = actions.includes("retry_analysis");
    state.primaryAction = retry ? "retry_analysis" : "analyze";
    nodes.analyze.hidden = !actions.includes("analyze") && !retry;
    nodes.analyze.textContent = retry ? "重新分析当前岗位" : "分析当前岗位";
    nodes.analyze.disabled = !nodes.resume.value;
    nodes.override.hidden = !actions.includes("generate_message");
    const canConfirmJob = actions.includes("confirm_job");
    nodes.confirmJob.hidden = !canConfirmJob;
    nodes.confirmActionBar.hidden = !canConfirmJob;
    nodes.copy.hidden = !actions.includes("copy_message");
    nodes.fill.hidden = !actions.includes("fill_message");
    if (!nodes.copy.hidden && nodes.fill.hidden) {
        nodes.copy.classList.add("btn-primary");
        nodes.copy.classList.remove("btn-secondary");
    } else {
        nodes.copy.classList.add("btn-secondary");
        nodes.copy.classList.remove("btn-primary");
    }

    renderJobConfirmation(panelState);

    const analysis = state.task?.draft?.analysis;
    nodes.analysisPanel.hidden = !analysis && ![
        "reading", "collecting_page", "capturing_viewport", "extracting_job",
        "analyzing", "filled", "waiting_user", "confirmed",
    ].includes(panelState);
    if (!analysis) {
        nodes.score.textContent = "—";
        nodes.badge.textContent = stateLabel(panelState);
        nodes.badge.dataset.tone = stateTone(panelState);
        updateMessageCount();
        return;
    }
    nodes.score.textContent = analysis.score ?? "—";
    if (analysis.recommended) {
        nodes.badge.textContent = "推荐";
        nodes.badge.dataset.tone = "ok";
    } else if (analysis.missing_required_information?.length) {
        nodes.badge.textContent = "需确认";
        nodes.badge.dataset.tone = "warn";
    } else {
        nodes.badge.textContent = "暂不推荐";
        nodes.badge.dataset.tone = "danger";
    }
    replaceList(
        nodes.hardChecks,
        [
            ...(analysis.hard_filter_passed ? ["硬性约束已通过"] : []),
            ...(analysis.hard_fail_reasons || []),
            ...(analysis.missing_required_information || []),
        ],
        "暂无硬性检查结果",
    );
    replaceList(nodes.strengths, analysis.strengths || [], "暂无明确优势");
    replaceList(
        nodes.risks,
        [...(analysis.gaps || []), ...(analysis.suggestions || [])],
        "暂无已识别风险",
    );
    if (document.activeElement !== nodes.message) {
        nodes.message.value = analysis.message_draft || "";
        updateMessageCount();
    }
}


function renderConstraintSummary(constraints = {}) {
    const threshold = constraints.match_threshold ?? 70;
    const activeItems = [];
    if (constraints.include_keywords?.length) {
        activeItems.push(`目标关键词（标题）：${constraints.include_keywords.join("、")}`);
    }
    if (constraints.exclude_keywords?.length) {
        activeItems.push(`排除关键词（标题）：${constraints.exclude_keywords.join("、")}`);
    }
    if (constraints.locations?.length) {
        activeItems.push(`城市：${constraints.locations.join("、")}`);
    }
    if (constraints.salary_min != null || constraints.salary_max != null) {
        const minText = constraints.salary_min != null ? constraints.salary_min : "不限";
        const maxText = constraints.salary_max != null ? constraints.salary_max : "不限";
        activeItems.push(`薪资范围：${minText} - ${maxText}`);
    }
    if (constraints.experience_levels?.length) {
        activeItems.push(`经验要求：${constraints.experience_levels.join("、")}`);
    }
    if (constraints.education_levels?.length) {
        activeItems.push(`学历要求：${constraints.education_levels.join("、")}`);
    }
    if (constraints.employment_types?.length) {
        activeItems.push(`用工类型：${constraints.employment_types.join("、")}`);
    }
    if (constraints.company_blacklist?.length) {
        activeItems.push(`公司黑名单：${constraints.company_blacklist.join("、")}`);
    }

    nodes.constraints.textContent = activeItems.length
        ? `已启用 ${activeItems.length} 项硬性约束 · 推荐分数线 ${threshold}`
        : `未设置硬性约束 · 推荐分数线 ${threshold}`;

    if (nodes.constraintDetails) {
        replaceList(
            nodes.constraintDetails,
            activeItems.length
                ? [...activeItems, `推荐分数线：${threshold} 分`]
                : [`未设置硬性约束，将直接进入匹配打分（推荐分数线 ${threshold} 分）`],
            `未设置硬性约束（推荐分数线 ${threshold} 分）`,
        );
    }
    if (nodes.editConstraintsLink) {
        nodes.editConstraintsLink.href = `${API_BASE}/ui/matches#automation-constraints`;
    }
}


async function loadBaseData() {
    const [connection, resumes, preference, tasks] = await Promise.all([
        request("/api/browser-extension/status"),
        request("/api/browser-extension/resume-options"),
        request("/api/automation-preference"),
        request("/api/automation-tasks"),
    ]);
    state.connection = connection;
    state.constraints = preference.constraints;
    nodes.resume.replaceChildren();
    for (const resume of resumes) {
        const option = document.createElement("option");
        option.value = String(resume.id);
        option.textContent = resume.target_position
            ? `${resume.resume_name} · ${resume.target_position}`
            : resume.resume_name;
        option.selected = resume.is_default;
        nodes.resume.append(option);
    }
    const tab = connection.authorized_tab;
    state.task = tasks.find((task) => (
        task.collector_key === "universal" &&
        task.target_url === tab?.url &&
        (
            !task.draft?.tab_session_id ||
            task.draft.tab_session_id === tab?.tab_session_id
        )
    )) || null;
    renderConstraintSummary(state.constraints);
    render();
}


async function refreshTask() {
    try {
        const connection = await request("/api/browser-extension/status");
        if (
            (state.boundTabSessionId || state.task?.draft?.tab_session_id) &&
            connection.authorized_tab?.tab_session_id !== (
                state.boundTabSessionId || state.task?.draft?.tab_session_id
            )
        ) {
            state.task = null;
            state.boundTabSessionId = null;
            state.disclosureSyncedKey = null;
        }
        state.connection = connection;
        if (state.task?.id) {
            state.task = await request(`/api/automation-tasks/${state.task.id}`);
        }
        nodes.error.textContent = "";
        render();
    } catch (error) {
        nodes.error.textContent = error.message;
    }
}


async function analyzeCurrentJob() {
    const tab = state.connection.authorized_tab;
    if (!tab || tab.collector_key !== "universal" || !nodes.resume.value) {
        throw new Error("请先授权 HTTPS 岗位详情页并选择简历");
    }
    const task = await request("/api/automation-tasks", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            mode: "semi_auto",
            resume_id: Number(nodes.resume.value),
            target_url: tab.url,
            collector_key: "universal",
            adapter_key: tab.adapter_key || null,
            constraints: state.constraints,
        }),
    });
    state.boundTabSessionId = tab.tab_session_id;
    state.task = await request(`/api/automation-tasks/${task.id}/actions`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "start"}),
    });
    render();
}


async function performTaskAction(action, message = null) {
    if (!state.task?.id) {
        throw new Error("当前没有可操作的分析任务");
    }
    const body = {action};
    if (message !== null) {
        body.message = message;
    }
    state.task = await request(`/api/automation-tasks/${state.task.id}/actions`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
    });
    render();
}


function readConfirmedJobFields() {
    const required = new Set(state.task?.draft?.requires_confirmation || []);
    const fields = {};
    for (const [field, input] of Object.entries(confirmationInputs)) {
        const current = input.value.trim();
        const changed = current !== (state.confirmationOriginal[field] || "");
        if (!required.has(field) && !changed) {
            continue;
        }
        if (["salary_min", "salary_max"].includes(field)) {
            fields[field] = current === "" ? null : Number(current);
        } else if (field === "requirements") {
            fields[field] = current
                .split(/\r?\n/)
                .map((item) => item.trim())
                .filter(Boolean);
        } else {
            fields[field] = current || null;
        }
    }
    return fields;
}


async function confirmCurrentJob() {
    if (!state.task?.id) {
        throw new Error("当前没有等待确认的岗位");
    }
    state.task = await request(`/api/automation-tasks/${state.task.id}/actions`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            action: "confirm_job",
            job_fields: readConfirmedJobFields(),
        }),
    });
    state.confirmationTaskId = null;
    state.confirmationOriginal = {};
    state.disclosureSyncedKey = null;
    render();
}


async function copyMessage() {
    const message = nodes.message.value.trim();
    if (!message) {
        throw new Error("没有可复制的消息");
    }
    await navigator.clipboard.writeText(message);
    nodes.status.textContent = "消息已复制，请回到招聘页面检查并亲自发送";
    nodes.statusBanner.dataset.tone = "ok";
    nodes.copy.textContent = "已复制";
    if (state.copyFeedbackTimer) {
        window.clearTimeout(state.copyFeedbackTimer);
    }
    state.copyFeedbackTimer = window.setTimeout(() => {
        nodes.copy.textContent = "复制消息";
        state.copyFeedbackTimer = null;
    }, 1800);
}


async function withBusy(button, operation) {
    button.disabled = true;
    nodes.error.textContent = "";
    try {
        await operation();
    } catch (error) {
        nodes.error.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}


nodes.resume.addEventListener("change", render);
nodes.message.addEventListener("input", updateMessageCount);
nodes.analyze.addEventListener("click", () => withBusy(
    nodes.analyze,
    () => (
        state.primaryAction === "retry_analysis"
            ? performTaskAction("continue")
            : analyzeCurrentJob()
    ),
));
nodes.override.addEventListener("click", () => withBusy(
    nodes.override,
    () => performTaskAction("generate_message"),
));
nodes.confirmJob.addEventListener("click", () => withBusy(
    nodes.confirmJob,
    confirmCurrentJob,
));
nodes.copy.addEventListener("click", () => withBusy(nodes.copy, copyMessage));
nodes.fill.addEventListener("click", () => withBusy(
    nodes.fill,
    () => performTaskAction("fill_message", nodes.message.value.trim()),
));

loadBaseData().catch((error) => {
    nodes.error.textContent = error.message;
});
window.setInterval(refreshTask, 1500);
