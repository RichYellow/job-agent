const applicationNodes = {
    form: document.querySelector("#application-form"),
    id: document.querySelector("#application-id"),
    title: document.querySelector("#application-form-title"),
    resume: document.querySelector("#application-resume"),
    job: document.querySelector("#application-job"),
    statusField: document.querySelector("#application-status-field"),
    status: document.querySelector("#application-status"),
    channel: document.querySelector("#application-channel"),
    url: document.querySelector("#application-url"),
    appliedAt: document.querySelector("#application-applied-at"),
    followUpAt: document.querySelector("#application-follow-up-at"),
    coverLetter: document.querySelector("#application-cover-letter"),
    notes: document.querySelector("#application-notes"),
    message: document.querySelector("#application-form-message"),
    submit: document.querySelector("#application-submit"),
    cancelEdit: document.querySelector("#application-cancel-edit"),
    refresh: document.querySelector("#application-refresh"),
    list: document.querySelector("#application-list"),
    listSummary: document.querySelector("#application-list-summary"),
    statusFilter: document.querySelector("#application-status-filter"),
    resumeFilter: document.querySelector("#application-resume-filter"),
    statCards: Array.from(document.querySelectorAll(".application-stat-card[data-stat-status]")),
    totalCount: document.querySelector("#application-total-count"),
    contactingCount: document.querySelector("#application-contacting-count"),
    interviewingCount: document.querySelector("#application-interviewing-count"),
    offeredCount: document.querySelector("#application-offered-count"),
    rejectedCount: document.querySelector("#application-rejected-count"),
};

const applicationState = {
    applications: [],
    resumes: [],
    jobs: [],
    prefillApplied: false,
};

const applicationStatusLabels = {
    submitted: "已投递",
    contacting: "沟通中",
    interviewing: "面试中",
    offered: "已录用",
    rejected: "已拒绝",
};

function normalizeApplicationStatus(status) {
    return status === "closed" ? "rejected" : status;
}

function resolveApplicationJobUrl(application, job) {
    return job?.source_url || application?.application_url || "";
}

const applicationSourceLabels = {
    manual: "手动补录",
    semi_auto: "半自动",
    full_auto: "全自动",
};

function escapeApplicationHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

async function requestApplicationJson(url, options = {}) {
    const response = await fetch(url, options);
    if (response.status === 204) {
        return null;
    }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        const detail = Array.isArray(payload.detail)
            ? payload.detail.map((item) => item.msg).join("；")
            : payload.detail;
        throw new Error(detail || "请求失败，状态码：" + response.status);
    }
    return payload;
}

function nullableApplicationValue(value) {
    const normalized = String(value ?? "").trim();
    return normalized || null;
}

function toApplicationIsoDate(value) {
    if (!value) {
        return null;
    }
    return new Date(value).toISOString();
}

function toApplicationLocalDate(value) {
    if (!value) {
        return "";
    }
    const date = new Date(value);
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 16);
}

function formatApplicationDateTime(value) {
    if (!value) {
        return "未设置";
    }
    return new Intl.DateTimeFormat("zh-CN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
    }).format(new Date(value));
}

function getApplicationResume(resumeId) {
    return applicationState.resumes.find((item) => item.id === resumeId);
}

function getApplicationJob(jobId) {
    return applicationState.jobs.find((item) => item.id === jobId);
}

function renderApplicationSelectOptions() {
    const resumeOptions = applicationState.resumes.map((resume) => (
        '<option value="' + resume.id + '">' +
        escapeApplicationHtml(resume.resume_name) + " · " +
        escapeApplicationHtml(resume.full_name) +
        "</option>"
    )).join("");
    const jobOptions = applicationState.jobs.map((job) => (
        '<option value="' + job.id + '">' +
        escapeApplicationHtml(job.title) + " · " +
        escapeApplicationHtml(job.company) +
        "</option>"
    )).join("");

    applicationNodes.resume.innerHTML = '<option value="">请选择简历</option>' + resumeOptions;
    applicationNodes.resumeFilter.innerHTML = '<option value="">全部简历</option>' + resumeOptions;
    applicationNodes.job.innerHTML = '<option value="">请选择岗位</option>' + jobOptions;
}

function renderApplicationStatistics() {
    const items = applicationState.applications;
    applicationNodes.totalCount.textContent = String(items.length);
    applicationNodes.contactingCount.textContent = String(
        items.filter((item) => normalizeApplicationStatus(item.status) === "contacting").length
    );
    applicationNodes.interviewingCount.textContent = String(
        items.filter((item) => normalizeApplicationStatus(item.status) === "interviewing").length
    );
    applicationNodes.offeredCount.textContent = String(
        items.filter((item) => normalizeApplicationStatus(item.status) === "offered").length
    );
    if (applicationNodes.rejectedCount) {
        applicationNodes.rejectedCount.textContent = String(
            items.filter((item) => normalizeApplicationStatus(item.status) === "rejected").length
        );
    }
}

function getFilteredApplications() {
    const status = normalizeApplicationStatus(applicationNodes.statusFilter.value);
    const resumeId = Number(applicationNodes.resumeFilter.value || 0);
    return applicationState.applications.filter((application) => (
        (!status || normalizeApplicationStatus(application.status) === status) &&
        (!resumeId || application.resume_id === resumeId)
    ));
}

function syncStatCardActiveState() {
    const activeStatus = normalizeApplicationStatus(applicationNodes.statusFilter.value);
    for (const card of applicationNodes.statCards) {
        const cardStatus = card.dataset.statStatus || "";
        const isActive = cardStatus === activeStatus;
        card.classList.toggle("is-active", isActive);
        card.setAttribute("aria-pressed", isActive ? "true" : "false");
    }
}

function isFollowUpOverdue(application) {
    if (!application?.next_follow_up_at) {
        return false;
    }
    const status = normalizeApplicationStatus(application.status);
    if (status === "offered" || status === "rejected") {
        return false;
    }
    const time = Date.parse(application.next_follow_up_at);
    return !Number.isNaN(time) && time < Date.now();
}

function renderApplicationCard(application) {
    const resume = getApplicationResume(application.resume_id);
    const job = getApplicationJob(application.job_id);
    const jobTitle = job?.title || "岗位已删除";
    const company = job?.company || "未知公司";
    const resumeName = resume?.resume_name || "简历已删除";
    const sourceLabel = applicationSourceLabels[application.source] || application.source;
    const normalizedStatus = normalizeApplicationStatus(application.status);
    const statusLabel = applicationStatusLabels[normalizedStatus] || normalizedStatus;
    const overdue = isFollowUpOverdue(application);
    const followUpText = formatApplicationDateTime(application.next_follow_up_at) + (overdue ? "（已逾期）" : "");
    const notes = application.notes
        ? '<p class="application-card-notes">' + escapeApplicationHtml(application.notes) + "</p>"
        : "";
    const resolvedUrl = resolveApplicationJobUrl(application, job);
    const link = resolvedUrl
        ? '<a class="application-link" href="' + escapeApplicationHtml(resolvedUrl) + '" target="_blank" rel="noreferrer">岗位链接 ↗</a>'
        : "";

    return (
        '<article class="application-card" data-application-id="' + application.id + '">' +
            '<div class="application-card-body">' +
                '<div class="application-card-heading">' +
                    '<div><h4>' + escapeApplicationHtml(jobTitle) + '</h4>' +
                    '<p>' + escapeApplicationHtml(company) + ' · ' + escapeApplicationHtml(resumeName) + '</p></div>' +
                    '<span class="application-status status-' + escapeApplicationHtml(normalizedStatus) + '">' + escapeApplicationHtml(statusLabel) + '</span>' +
                '</div>' +
                '<div class="application-card-grid">' +
                    '<div><span>来源</span><strong>' + escapeApplicationHtml(sourceLabel) + '</strong></div>' +
                    '<div><span>投递渠道</span><strong>' + escapeApplicationHtml(application.channel) + '</strong></div>' +
                    '<div><span>投递时间</span><strong>' + escapeApplicationHtml(formatApplicationDateTime(application.applied_at)) + '</strong></div>' +
                    '<div' + (overdue ? ' class="is-overdue"' : '') + '><span>下次跟进</span><strong>' + escapeApplicationHtml(followUpText) + '</strong></div>' +
                '</div>' +
                notes +
            '</div>' +
            '<footer class="application-card-footer">' +
                '<span>更新于 ' + escapeApplicationHtml(formatApplicationDateTime(application.updated_at)) + '</span>' +
                '<div class="application-card-actions">' +
                    link +
                    '<button class="application-action" type="button" data-action="edit">编辑</button>' +
                    '<button class="application-action application-action-danger" type="button" data-action="delete">删除</button>' +
                '</div>' +
            '</footer>' +
        '</article>'
    );
}

function renderApplicationListSummary(filteredCount) {
    if (!applicationNodes.listSummary) {
        return;
    }
    const status = normalizeApplicationStatus(applicationNodes.statusFilter.value);
    const resumeId = Number(applicationNodes.resumeFilter.value || 0);
    const hasFilter = Boolean(status || resumeId);
    const totalCount = applicationState.applications.length;
    if (!totalCount) {
        applicationNodes.listSummary.hidden = true;
        applicationNodes.listSummary.innerHTML = "";
        return;
    }
    const parts = [];
    if (status) {
        parts.push("状态：" + (applicationStatusLabels[status] || status));
    }
    if (resumeId) {
        const resume = getApplicationResume(resumeId);
        if (resume) {
            parts.push("简历：" + resume.resume_name);
        }
    }
    const label = hasFilter
        ? "当前筛选（" + parts.join(" · ") + "）：共 " + filteredCount + " 条"
        : "共 " + filteredCount + " 条投递记录";
    const clearButton = hasFilter
        ? '<button class="application-clear-filter" type="button" data-action="clear-filter">查看全部</button>'
        : "";
    applicationNodes.listSummary.hidden = false;
    applicationNodes.listSummary.innerHTML =
        "<span>" + escapeApplicationHtml(label) + "</span>" + clearButton;
}

function renderApplicationList() {
    syncStatCardActiveState();
    const applications = getFilteredApplications();
    renderApplicationListSummary(applications.length);
    if (!applications.length) {
        const hasFilter = Boolean(
            applicationNodes.statusFilter.value || applicationNodes.resumeFilter.value
        );
        applicationNodes.list.innerHTML = hasFilter
            ? '<div class="empty-state"><h3>当前筛选条件下暂无投递记录</h3><p>点击上方“全部”卡片或切换筛选条件查看其他记录。</p></div>'
            : '<div class="empty-state"><h3>暂无投递记录</h3><p>完成投递后可在左侧补录。</p></div>';
        return;
    }
    applicationNodes.list.innerHTML = applications.map(renderApplicationCard).join("");
}

function showApplicationFormMessage(message, type) {
    applicationNodes.message.textContent = message;
    applicationNodes.message.className = "form-message " + (type || "");
}

function setApplicationFactsDisabled(disabled) {
    applicationNodes.resume.disabled = disabled;
    applicationNodes.job.disabled = disabled;
    applicationNodes.channel.disabled = disabled;
    applicationNodes.appliedAt.disabled = disabled;
}

function resetApplicationForm() {
    applicationNodes.form.reset();
    applicationNodes.id.value = "";
    applicationNodes.title.textContent = "补录已完成的投递";
    applicationNodes.statusField.hidden = true;
    applicationNodes.cancelEdit.hidden = true;
    applicationNodes.submit.textContent = "保存投递记录";
    setApplicationFactsDisabled(false);
    const now = new Date();
    applicationNodes.appliedAt.value = toApplicationLocalDate(now);
    showApplicationFormMessage("", "");
}

function syncApplicationUrlFromSelectedJob() {
    if (applicationNodes.id.value) {
        return;
    }
    const selectedJob = getApplicationJob(Number(applicationNodes.job.value || 0));
    applicationNodes.url.value = selectedJob?.source_url || "";
}

function fillApplicationForm(application) {
    const job = getApplicationJob(application.job_id);
    applicationNodes.id.value = String(application.id);
    applicationNodes.resume.value = String(application.resume_id);
    applicationNodes.job.value = String(application.job_id);
    applicationNodes.status.value = normalizeApplicationStatus(application.status);
    applicationNodes.channel.value = application.channel;
    applicationNodes.url.value = resolveApplicationJobUrl(application, job);
    applicationNodes.appliedAt.value = toApplicationLocalDate(application.applied_at);
    applicationNodes.followUpAt.value = toApplicationLocalDate(application.next_follow_up_at);
    applicationNodes.coverLetter.value = application.cover_letter || "";
    applicationNodes.notes.value = application.notes || "";
    applicationNodes.title.textContent = "更新投递进展";
    applicationNodes.statusField.hidden = false;
    applicationNodes.cancelEdit.hidden = false;
    applicationNodes.submit.textContent = "保存修改";
    setApplicationFactsDisabled(true);
    applicationNodes.form.scrollIntoView({behavior: "smooth", block: "start"});
}

function applyApplicationPrefillFromQuery() {
    if (applicationState.prefillApplied || applicationNodes.id.value) {
        return;
    }
    applicationState.prefillApplied = true;
    const params = new URLSearchParams(window.location.search);
    const resumeId = params.get("resume_id");
    const jobId = params.get("job_id");
    const applicationUrl = params.get("application_url");
    let matched = false;
    if (resumeId && applicationState.resumes.some((item) => String(item.id) === resumeId)) {
        applicationNodes.resume.value = resumeId;
        matched = true;
    }
    if (jobId && applicationState.jobs.some((item) => String(item.id) === jobId)) {
        applicationNodes.job.value = jobId;
        matched = true;
    }
    if (applicationUrl) {
        applicationNodes.url.value = applicationUrl;
    } else if (jobId) {
        syncApplicationUrlFromSelectedJob();
    }
    if (matched) {
        showApplicationFormMessage("已预填简历与岗位，补充投递渠道和实际时间后保存即可。", "info");
    }
}

async function loadApplicationPageData() {
    applicationNodes.list.innerHTML = '<div class="loading-state">正在加载投递记录……</div>';
    try {
        const results = await Promise.all([
            requestApplicationJson("/api/resumes"),
            requestApplicationJson("/api/jobs"),
            requestApplicationJson("/api/job-applications"),
        ]);
        applicationState.resumes = results[0];
        applicationState.jobs = results[1];
        applicationState.applications = results[2];
        renderApplicationSelectOptions();
        applyApplicationPrefillFromQuery();
        renderApplicationStatistics();
        renderApplicationList();
    } catch (error) {
        applicationNodes.list.innerHTML = '<div class="error-state">加载失败：' + escapeApplicationHtml(error.message) + '</div>';
    }
}

applicationNodes.form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const applicationId = Number(applicationNodes.id.value || 0);
    const isEditing = Boolean(applicationId);
    const payload = isEditing
        ? {
            status: applicationNodes.status.value,
            application_url: nullableApplicationValue(applicationNodes.url.value),
            cover_letter: nullableApplicationValue(applicationNodes.coverLetter.value),
            notes: nullableApplicationValue(applicationNodes.notes.value),
            next_follow_up_at: toApplicationIsoDate(applicationNodes.followUpAt.value),
        }
        : {
            resume_id: Number(applicationNodes.resume.value),
            job_id: Number(applicationNodes.job.value),
            channel: applicationNodes.channel.value.trim(),
            applied_at: toApplicationIsoDate(applicationNodes.appliedAt.value),
            application_url: nullableApplicationValue(applicationNodes.url.value),
            cover_letter: nullableApplicationValue(applicationNodes.coverLetter.value),
            notes: nullableApplicationValue(applicationNodes.notes.value),
        };

    applicationNodes.submit.disabled = true;
    try {
        await requestApplicationJson(
            isEditing ? "/api/job-applications/" + applicationId : "/api/job-applications",
            {
                method: isEditing ? "PATCH" : "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(payload),
            }
        );
        resetApplicationForm();
        await loadApplicationPageData();
        showApplicationFormMessage(isEditing ? "投递进展已更新" : "投递记录已补录", "success");
    } catch (error) {
        showApplicationFormMessage(error.message, "error");
    } finally {
        applicationNodes.submit.disabled = false;
    }
});

applicationNodes.list.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-action]");
    const card = event.target.closest("[data-application-id]");
    if (!button || !card) {
        return;
    }
    const applicationId = Number(card.dataset.applicationId);
    const application = applicationState.applications.find((item) => item.id === applicationId);
    if (!application) {
        return;
    }

    if (button.dataset.action === "edit") {
        fillApplicationForm(application);
        return;
    }

    if (button.dataset.action === "delete") {
        if (!window.confirm("确定删除这条投递记录吗？")) {
            return;
        }
        try {
            await requestApplicationJson("/api/job-applications/" + applicationId, {method: "DELETE"});
            if (Number(applicationNodes.id.value) === applicationId) {
                resetApplicationForm();
            }
            await loadApplicationPageData();
        } catch (error) {
            window.alert(error.message);
        }
    }
});

function applyStatCardFilter(card) {
    const targetStatus = card.dataset.statStatus || "";
    applicationNodes.statusFilter.value = targetStatus;
    renderApplicationList();
}

for (const card of applicationNodes.statCards) {
    card.addEventListener("click", () => applyStatCardFilter(card));
    card.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            applyStatCardFilter(card);
        }
    });
}

if (applicationNodes.listSummary) {
    applicationNodes.listSummary.addEventListener("click", (event) => {
        if (!event.target.closest('[data-action="clear-filter"]')) {
            return;
        }
        applicationNodes.statusFilter.value = "";
        applicationNodes.resumeFilter.value = "";
        renderApplicationList();
    });
}

applicationNodes.refresh.addEventListener("click", loadApplicationPageData);
applicationNodes.cancelEdit.addEventListener("click", resetApplicationForm);
applicationNodes.job.addEventListener("change", syncApplicationUrlFromSelectedJob);
applicationNodes.statusFilter.addEventListener("change", renderApplicationList);
applicationNodes.resumeFilter.addEventListener("change", renderApplicationList);

resetApplicationForm();
loadApplicationPageData();
