const applicationForm = document.getElementById(
    "application-form"
);
const applicationList = document.getElementById(
    "application-list"
);

const applicationResumeSelect = document.getElementById(
    "application-resume"
);
const applicationJobSelect = document.getElementById(
    "application-job"
);

const applicationStatusFilter = document.getElementById(
    "application-status-filter"
);
const applicationResumeFilter = document.getElementById(
    "application-resume-filter"
);

const applicationRefreshButton = document.getElementById(
    "application-refresh"
);

const applicationTotalCount = document.getElementById(
    "application-total-count"
);
const applicationPlannedCount = document.getElementById(
    "application-planned-count"
);
const applicationProgressCount = document.getElementById(
    "application-progress-count"
);
const applicationOfferedCount = document.getElementById(
    "application-offered-count"
);

const applicationIdInput = document.getElementById(
    "application-id"
);
const applicationStatusSelect = document.getElementById(
    "application-status"
);
const applicationChannelInput = document.getElementById(
    "application-channel"
);
const applicationUrlInput = document.getElementById(
    "application-url"
);
const applicationAppliedAtInput = document.getElementById(
    "application-applied-at"
);
const applicationFollowUpAtInput = document.getElementById(
    "application-follow-up-at"
);
const applicationCoverLetterInput = document.getElementById(
    "application-cover-letter"
);
const applicationNotesInput = document.getElementById(
    "application-notes"
);

const applicationFormTitle = document.getElementById(
    "application-form-title"
);
const applicationSubmitButton = document.getElementById(
    "application-submit"
);
const applicationCancelEditButton = document.getElementById(
    "application-cancel-edit"
);
const applicationFormMessage = document.getElementById(
    "application-form-message"
);


const applicationState = {
    resumes: [],
    jobs: [],
    applications: [],
    automationTasks: [],
};


const applicationStatusLabels = {
    planned: "计划投递",
    submitted: "已投递",
    viewed: "已查看",
    interviewing: "面试中",
    offered: "已录用",
    rejected: "已拒绝",
    withdrawn: "已撤回",
};

const applicationNextStatus = {
    planned: "submitted",
    submitted: "viewed",
    viewed: "interviewing",
    interviewing: "offered",
};

const automationTaskStatusLabels = {
    draft: "自动化草稿",
    ready: "自动化已就绪",
    running: "自动化执行中",
    waiting_review: "等待人工确认",
    blocked: "自动化受阻",
};

const automationTaskActions = {
    draft: [
        ["automation-ready", "准备任务"],
        ["automation-cancel", "取消任务"],
    ],
    ready: [
        ["automation-start", "启动任务"],
        ["automation-cancel", "取消任务"],
    ],
    running: [
        ["automation-pause", "暂停任务"],
        ["automation-cancel", "取消任务"],
    ],
    waiting_review: [
        ["automation-resume", "恢复任务"],
        ["automation-cancel", "取消任务"],
    ],
    blocked: [
        ["automation-resume", "恢复任务"],
        ["automation-cancel", "取消任务"],
    ],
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

    if (!response.ok) {
        let message = "请求失败";

        try {
            const data = await response.json();
            message = data.detail ?? message;
        } catch {
            message = `请求失败，状态码：${response.status}`;
        }

        throw new Error(message);
    }

    if (response.status === 204) {
        return null;
    }

    return response.json();
}


function formatApplicationDateTime(value) {
    if (!value) {
        return "未设置";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return value;
    }

    return new Intl.DateTimeFormat("zh-CN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
    }).format(date);
}


function getApplicationResume(resumeId) {
    return applicationState.resumes.find(
        (resume) => resume.id === resumeId
    );
}


function getApplicationJob(jobId) {
    return applicationState.jobs.find(
        (job) => job.id === jobId
    );
}


function buildApplicationResumeLabel(resume) {
    const target = resume.target_position
        ? ` · ${resume.target_position}`
        : "";

    return `${resume.resume_name}${target}`;
}


function buildApplicationJobLabel(job) {
    return `${job.company} · ${job.title}`;
}


function renderApplicationSelectOptions() {
    const resumeOptions = applicationState.resumes
        .map((resume) => `
            <option value="${resume.id}">
                ${escapeApplicationHtml(
                    buildApplicationResumeLabel(resume)
                )}
            </option>
        `)
        .join("");

    const jobOptions = applicationState.jobs
        .map((job) => `
            <option value="${job.id}">
                ${escapeApplicationHtml(
                    buildApplicationJobLabel(job)
                )}
            </option>
        `)
        .join("");

    applicationResumeSelect.innerHTML = `
        <option value="">请选择简历</option>
        ${resumeOptions}
    `;

    applicationResumeFilter.innerHTML = `
        <option value="">全部简历</option>
        ${resumeOptions}
    `;

    applicationJobSelect.innerHTML = `
        <option value="">请选择岗位</option>
        ${jobOptions}
    `;
}


function renderApplicationStatistics() {
    const applications = applicationState.applications;

    const plannedCount = applications.filter(
        (item) => item.status === "planned"
    ).length;

    const progressStatuses = new Set([
        "submitted",
        "viewed",
        "interviewing",
    ]);

    const progressCount = applications.filter(
        (item) => progressStatuses.has(item.status)
    ).length;

    const offeredCount = applications.filter(
        (item) => item.status === "offered"
    ).length;

    applicationTotalCount.textContent =
        String(applications.length);

    applicationPlannedCount.textContent =
        String(plannedCount);

    applicationProgressCount.textContent =
        String(progressCount);

    applicationOfferedCount.textContent =
        String(offeredCount);
}


function isApplicationFollowUpOverdue(value) {
    if (!value) {
        return false;
    }

    const followUpDate = new Date(value);

    if (Number.isNaN(followUpDate.getTime())) {
        return false;
    }

    return followUpDate.getTime() < Date.now();
}


function getFilteredApplications() {
    const selectedStatus = applicationStatusFilter.value;
    const selectedResumeId = applicationResumeFilter.value;

    return applicationState.applications.filter(
        (application) => {
            const statusMatches =
                !selectedStatus ||
                application.status === selectedStatus;

            const resumeMatches =
                !selectedResumeId ||
                application.resume_id ===
                    Number(selectedResumeId);

            return statusMatches && resumeMatches;
        }
    );
}


function renderApplicationCard(application) {
    const resume = getApplicationResume(
        application.resume_id
    );
    const job = getApplicationJob(application.job_id);

    const resumeName = resume
        ? buildApplicationResumeLabel(resume)
        : `简历 #${application.resume_id}`;

    const jobTitle = job
        ? job.title
        : `岗位 #${application.job_id}`;

    const companyName = job
        ? job.company
        : "未知公司";

    const statusLabel =
        applicationStatusLabels[application.status] ??
        application.status;
    
    const nextStatus =
    applicationNextStatus[application.status];

    const nextStatusLabel = nextStatus
        ? applicationStatusLabels[nextStatus]
        : null;

    const automationTask = applicationState.automationTasks.find(
        (task) => task.application_id === application.id
    );
    const automationTaskHtml = automationTask
        ? `
            <div class="application-automation-status">
                <span>自动化任务</span>
                <strong>
                    ${escapeApplicationHtml(
                        automationTaskStatusLabels[
                            automationTask.status
                        ] ?? automationTask.status
                    )}
                </strong>
            </div>
        `
        : "";

    const automationActionsHtml = automationTask
        ? (automationTaskActions[automationTask.status] ?? [])
            .map(([action, label]) => `
                <button
                    class="application-action application-action-automation"
                    type="button"
                    data-action="${action}"
                    data-task-id="${automationTask.id}"
                >
                    ${label}
                </button>
            `)
            .join("")
        : `
            <button
                class="application-action application-action-automation"
                type="button"
                data-action="automation-create"
            >
                创建自动化任务
            </button>
        `;

    const nextStatusButtonHtml = nextStatus
        ? `
            <button
                class="
                    application-action
                    application-action-next
                "
                type="button"
                data-action="next"
            >
                推进到${escapeApplicationHtml(
                    nextStatusLabel
                )}
            </button>
        `
        : "";

    const channel =
        application.channel || "未记录";

    const followUpOverdue =
        isApplicationFollowUpOverdue(
            application.next_follow_up_at
        );

    const notesHtml = application.notes
        ? `
            <p class="application-notes-preview">
                ${escapeApplicationHtml(application.notes)}
            </p>
        `
        : "";

    const followUpHtml = application.next_follow_up_at
        ? `
            <div class="application-follow-up ${
                followUpOverdue ? "overdue" : ""
            }">
                <span>⏱</span>
                <span>
                    ${
                        followUpOverdue
                            ? "跟进时间已到："
                            : "下次跟进："
                    }
                    ${escapeApplicationHtml(
                        formatApplicationDateTime(
                            application.next_follow_up_at
                        )
                    )}
                </span>
            </div>
        `
        : "";

    return `
        <article
            class="application-card"
            data-application-id="${application.id}"
        >
            <div class="application-card-main">
                <div class="application-card-header">
                    <div class="application-card-title">
                        <h4>
                            ${escapeApplicationHtml(jobTitle)}
                        </h4>
                        <p>
                            ${escapeApplicationHtml(companyName)}
                            ·
                            ${escapeApplicationHtml(resumeName)}
                        </p>
                    </div>

                    <span
                        class="
                            application-status-badge
                            application-status-${application.status}
                        "
                    >
                        ${escapeApplicationHtml(statusLabel)}
                    </span>
                </div>

                <div class="application-meta">
                    <div class="application-meta-item">
                        <span>投递渠道</span>
                        ${escapeApplicationHtml(channel)}
                    </div>

                    <div class="application-meta-item">
                        <span>投递时间</span>
                        ${escapeApplicationHtml(
                            formatApplicationDateTime(
                                application.applied_at
                            )
                        )}
                    </div>
                </div>

                ${notesHtml}
                ${followUpHtml}
                ${automationTaskHtml}
            </div>

            <footer class="application-card-footer">
                <span class="application-updated-time">
                    更新于
                    ${escapeApplicationHtml(
                        formatApplicationDateTime(
                            application.updated_at
                        )
                    )}
                </span>

                <div class="application-actions">
                    <button
                        class="
                            application-action
                            application-action-edit
                        "
                        type="button"
                        data-action="edit"
                    >
                        编辑
                    </button>

                    ${nextStatusButtonHtml}

                    ${automationActionsHtml}

                    <button
                        class="
                            application-action
                            application-action-delete
                        "
                        type="button"
                        data-action="delete"
                    >
                        删除
                    </button>
                </div>
            </footer>
        </article>
    `;
}


function renderApplicationList() {
    const applications = getFilteredApplications();

    if (applications.length === 0) {
        applicationList.innerHTML = `
            <div class="application-empty">
                <strong>暂无符合条件的投递记录</strong>
                <span>
                    可以在左侧选择简历和岗位创建第一条记录。
                </span>
            </div>
        `;
        return;
    }

    applicationList.innerHTML = applications
        .map(renderApplicationCard)
        .join("");
}

function nullableApplicationValue(value) {
    const normalizedValue = value.trim();

    return normalizedValue || null;
}


function toApplicationIsoDate(value) {
    if (!value) {
        return null;
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return null;
    }

    return date.toISOString();
}


function toApplicationLocalDate(value) {
    if (!value) {
        return "";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "";
    }

    const offset = date.getTimezoneOffset() * 60_000;
    const localDate = new Date(date.getTime() - offset);

    return localDate.toISOString().slice(0, 16);
}


function showApplicationFormMessage(message, type) {
    applicationFormMessage.textContent = message;
    applicationFormMessage.className =
        `form-message ${type}`;
}


function clearApplicationFormMessage() {
    applicationFormMessage.textContent = "";
    applicationFormMessage.className = "form-message";
}


function resetApplicationForm() {
    applicationForm.reset();
    applicationIdInput.value = "";

    applicationResumeSelect.disabled = false;
    applicationJobSelect.disabled = false;

    applicationFormTitle.textContent =
        "新建投递记录";

    applicationSubmitButton.textContent =
        "保存投递记录";

    applicationCancelEditButton.hidden = true;

    clearApplicationFormMessage();
}


function buildApplicationPayload(isCreating) {
    const payload = {
        status: applicationStatusSelect.value,
        channel: nullableApplicationValue(
            applicationChannelInput.value
        ),
        application_url: nullableApplicationValue(
            applicationUrlInput.value
        ),
        cover_letter: nullableApplicationValue(
            applicationCoverLetterInput.value
        ),
        notes: nullableApplicationValue(
            applicationNotesInput.value
        ),
        applied_at: toApplicationIsoDate(
            applicationAppliedAtInput.value
        ),
        next_follow_up_at: toApplicationIsoDate(
            applicationFollowUpAtInput.value
        ),
    };

    if (isCreating) {
        payload.resume_id = Number(
            applicationResumeSelect.value
        );

        payload.job_id = Number(
            applicationJobSelect.value
        );
    }

    return payload;
}


function fillApplicationForm(application) {
    applicationIdInput.value =
        String(application.id);

    applicationResumeSelect.value =
        String(application.resume_id);

    applicationJobSelect.value =
        String(application.job_id);

    applicationStatusSelect.value =
        application.status;

    applicationChannelInput.value =
        application.channel ?? "";

    applicationUrlInput.value =
        application.application_url ?? "";

    applicationAppliedAtInput.value =
        toApplicationLocalDate(application.applied_at);

    applicationFollowUpAtInput.value =
        toApplicationLocalDate(
            application.next_follow_up_at
        );

    applicationCoverLetterInput.value =
        application.cover_letter ?? "";

    applicationNotesInput.value =
        application.notes ?? "";

    applicationResumeSelect.disabled = true;
    applicationJobSelect.disabled = true;

    applicationFormTitle.textContent =
        "编辑投递记录";

    applicationSubmitButton.textContent =
        "保存修改";

    applicationCancelEditButton.hidden = false;

    clearApplicationFormMessage();

    document.querySelector(
        ".application-form-panel"
    )?.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

async function loadApplicationPageData() {
    applicationList.innerHTML = `
        <div class="loading-state">
            正在加载投递记录……
        </div>
    `;

    try {
        const [
            resumes,
            jobs,
            applications,
            automationTasks,
        ] = await Promise.all([
            requestApplicationJson("/api/resumes"),
            requestApplicationJson("/api/jobs"),
            requestApplicationJson(
                "/api/job-applications"
            ),
            requestApplicationJson(
                "/api/automation-tasks"
            ),
        ]);

        applicationState.resumes = resumes;
        applicationState.jobs = jobs;
        applicationState.applications = applications;
        applicationState.automationTasks = automationTasks;

        renderApplicationSelectOptions();
        renderApplicationStatistics();
        renderApplicationList();
    } catch (error) {
        applicationList.innerHTML = `
            <div class="list-error">
                ${escapeApplicationHtml(error.message)}
            </div>
        `;
    }
}


applicationStatusFilter.addEventListener(
    "change",
    renderApplicationList
);

applicationResumeFilter.addEventListener(
    "change",
    renderApplicationList
);

applicationRefreshButton.addEventListener(
    "click",
    loadApplicationPageData
);

applicationCancelEditButton.addEventListener(
    "click",
    resetApplicationForm
);

applicationForm.addEventListener(
    "submit",
    async (event) => {
        event.preventDefault();

        const applicationId =
            applicationIdInput.value;

        const isCreating = !applicationId;

        clearApplicationFormMessage();

        if (
            isCreating &&
            (
                !applicationResumeSelect.value ||
                !applicationJobSelect.value
            )
        ) {
            showApplicationFormMessage(
                "请选择简历和岗位后再保存。",
                "error"
            );
            return;
        }

        if (
            applicationUrlInput.value.trim() &&
            !applicationUrlInput.validity.valid
        ) {
            showApplicationFormMessage(
                "请输入有效的投递地址。",
                "error"
            );
            return;
        }

        const payload =
            buildApplicationPayload(isCreating);

        applicationSubmitButton.disabled = true;
        applicationSubmitButton.textContent =
            isCreating ? "正在保存……" : "正在更新……";

        try {
            const url = isCreating
                ? "/api/job-applications"
                : `/api/job-applications/${applicationId}`;

            const method = isCreating
                ? "POST"
                : "PATCH";

            await requestApplicationJson(url, {
                method,
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload),
            });

            resetApplicationForm();

            showApplicationFormMessage(
                isCreating
                    ? "投递记录创建成功"
                    : "投递记录更新成功",
                "success"
            );

            await loadApplicationPageData();
        } catch (error) {
            showApplicationFormMessage(
                error.message,
                "error"
            );
        } finally {
            applicationSubmitButton.disabled = false;

            if (applicationIdInput.value) {
                applicationSubmitButton.textContent =
                    "保存修改";
            } else {
                applicationSubmitButton.textContent =
                    "保存投递记录";
            }
        }
    }
);

applicationList.addEventListener(
    "click",
    async (event) => {
        const actionButton = event.target.closest(
            "[data-action]"
        );

        if (!actionButton) {
            return;
        }

        const card = actionButton.closest(
            ".application-card"
        );

        const applicationId = Number(
            card?.dataset.applicationId
        );

        const application =
            applicationState.applications.find(
                (item) => item.id === applicationId
            );

        if (!application) {
            return;
        }

        const action = actionButton.dataset.action;

        if (action === "edit") {
            fillApplicationForm(application);
            return;
        }

        if (action === "next") {
            const nextStatus =
                applicationNextStatus[application.status];

            if (!nextStatus) {
                return;
            }

            const payload = {
                status: nextStatus,
            };

            if (
                nextStatus === "submitted" &&
                !application.applied_at
            ) {
                payload.applied_at =
                    new Date().toISOString();
            }

            actionButton.disabled = true;
            actionButton.textContent = "更新中……";

            try {
                await requestApplicationJson(
                    `/api/job-applications/${applicationId}`,
                    {
                        method: "PATCH",
                        headers: {
                            "Content-Type": "application/json",
                        },
                        body: JSON.stringify(payload),
                    }
                );

                await loadApplicationPageData();
            } catch (error) {
                window.alert(
                    `状态更新失败：${error.message}`
                );

                actionButton.disabled = false;
                actionButton.textContent =
                    `推进到${
                        applicationStatusLabels[nextStatus]
                    }`;
            }

            return;
        }

        if (action.startsWith("automation-")) {
            const taskId = Number(
                actionButton.dataset.taskId
            );
            const transitions = {
                "automation-ready": {status: "ready"},
                "automation-start": {status: "running"},
                "automation-pause": {
                    status: "waiting_review",
                    waiting_reason: "manual_pause",
                    message: "用户暂停任务",
                },
                "automation-resume": {status: "running"},
                "automation-cancel": {status: "cancelled"},
            };

            if (
                action === "automation-cancel" &&
                !window.confirm("确定取消这个自动化任务吗？")
            ) {
                return;
            }

            actionButton.disabled = true;
            const originalText = actionButton.textContent;
            actionButton.textContent = "处理中……";

            try {
                if (action === "automation-create") {
                    await requestApplicationJson(
                        `/api/job-applications/${applicationId}` +
                        "/automation-tasks",
                        {
                            method: "POST",
                            headers: {
                                "Content-Type": "application/json",
                            },
                            body: "{}",
                        }
                    );
                } else {
                    await requestApplicationJson(
                        `/api/automation-tasks/${taskId}/transition`,
                        {
                            method: "POST",
                            headers: {
                                "Content-Type": "application/json",
                            },
                            body: JSON.stringify(
                                transitions[action]
                            ),
                        }
                    );
                }
                await loadApplicationPageData();
            } catch (error) {
                window.alert(
                    `自动化任务操作失败：${error.message}`
                );
                actionButton.disabled = false;
                actionButton.textContent = originalText;
            }
            return;
        }
        
        if (action !== "delete") {
            return;
        }

        const job = getApplicationJob(
            application.job_id
        );

        const jobName = job
            ? `${job.company} · ${job.title}`
            : `岗位 #${application.job_id}`;

        const confirmed = window.confirm(
            `确定删除“${jobName}”的投递记录吗？`
        );

        if (!confirmed) {
            return;
        }

        actionButton.disabled = true;
        actionButton.textContent = "删除中……";

        try {
            await requestApplicationJson(
                `/api/job-applications/${applicationId}`,
                {
                    method: "DELETE",
                }
            );

            if (
                Number(applicationIdInput.value) ===
                applicationId
            ) {
                resetApplicationForm();
            }

            await loadApplicationPageData();
        } catch (error) {
            window.alert(
                `删除失败：${error.message}`
            );

            actionButton.disabled = false;
            actionButton.textContent = "删除";
        }
    }
);

loadApplicationPageData();
