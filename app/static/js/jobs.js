const jobsLayout = document.querySelector("#jobs-layout");
const toggleImportPanelButton = document.querySelector(
    "#toggle-import-panel"
);
const jobImportForm = document.querySelector("#job-import-form");
const jobRawText = document.querySelector("#job-raw-text");
const jobSourcePlatform = document.querySelector(
    "#job-source-platform"
);
const jobSourceUrl = document.querySelector("#job-source-url");
const jobImportMessage = document.querySelector(
    "#job-import-message"
);
const jobImportSubmit = document.querySelector(
    "#job-import-submit"
);
const jobList = document.querySelector("#job-list");
const jobListSummary = document.querySelector(
    "#job-list-summary"
);
const jobSearchInput = document.querySelector("#job-search-input");
const jobSourceFilter = document.querySelector(
    "#job-source-filter"
);
const jobStatusFilter = document.querySelector(
    "#job-status-filter"
);
const reloadJobsButton = document.querySelector("#reload-jobs");
const jobPagination = document.querySelector(
    "#job-pagination"
);

const jobPageSize = 6;
const JOB_STALE_THRESHOLD_MS = 30 * 24 * 60 * 60 * 1000;

const JOB_STATUS_LABELS = {
    collected: "已收集",
    shortlisted: "已入围",
    applied: "已投递",
    interviewing: "面试中",
    offered: "已录用",
    ignored: "已忽略",
};

const SOURCE_PLATFORM_LABELS = {
    boss: "BOSS直聘",
    zhipin: "BOSS直聘",
    "51job": "前程无忧",
    job51: "前程无忧",
    qiancheng: "前程无忧",
    liepin: "猎聘",
    lagou: "拉勾",
    zhilian: "智联招聘",
    manual: "手动录入",
    "manual-text": "手动录入",
};

const jobState = {
    jobs: [],
    page: 1,
    expandedIds: new Set(),
    importCollapsed: false,
};

function classifyJobSourceLabel(job) {
    const platform = String(job?.source_platform ?? "")
        .trim()
        .toLowerCase();
    let hostname = "";
    if (job?.source_url) {
        try {
            hostname = new URL(job.source_url).hostname.toLowerCase();
        } catch {
            hostname = "";
        }
    }
    if (
        hostname === "zhipin.com"
        || hostname.endsWith(".zhipin.com")
        || platform.includes("boss")
        || platform.includes("zhipin")
    ) {
        return "BOSS直聘";
    }
    if (
        hostname === "51job.com"
        || hostname.endsWith(".51job.com")
        || platform.includes("51job")
    ) {
        return "前程无忧";
    }
    if (SOURCE_PLATFORM_LABELS[platform]) {
        return SOURCE_PLATFORM_LABELS[platform];
    }
    if (platform === "other" || platform === "universal") {
        return "其他网站";
    }
    return "未知网站";
}

function formatSalary(job) {
    if (!job.salary_min && !job.salary_max) {
        return "薪资面议";
    }

    const minimum = job.salary_min
        ? `${Math.round(job.salary_min / 1000)}K`
        : "";

    const maximum = job.salary_max
        ? `${Math.round(job.salary_max / 1000)}K`
        : "";

    const range = minimum && maximum
        ? `${minimum}-${maximum}`
        : minimum || maximum;

    const periodNames = {
        month: "/月",
        year: "/年",
        day: "/天",
    };

    const period = periodNames[job.salary_period] ?? "";

    return `${range}${period}`;
}

function getJobCollectedAt(job) {
    return job?.raw_data?.captured_at || job?.created_at || null;
}

function isJobCollectionStale(job, nowMs = Date.now()) {
    const collectedAt = getJobCollectedAt(job);

    if (!collectedAt) {
        return false;
    }

    const collectedMs = Date.parse(collectedAt);

    if (Number.isNaN(collectedMs)) {
        return false;
    }

    return nowMs - collectedMs > JOB_STALE_THRESHOLD_MS;
}

function getFilteredJobs() {
    const keyword = String(jobSearchInput?.value ?? "")
        .trim()
        .toLowerCase();
    const sourceFilter = jobSourceFilter?.value ?? "";
    const statusFilter = jobStatusFilter?.value ?? "active_only";

    return jobState.jobs.filter((job) => {
        if (statusFilter === "active_only") {
            if (job.status === "ignored") {
                return false;
            }
        } else if (statusFilter && job.status !== statusFilter) {
            return false;
        }

        if (sourceFilter && classifyJobSourceLabel(job) !== sourceFilter) {
            return false;
        }

        if (keyword) {
            const haystack = [
                job.title,
                job.company,
                job.location,
                ...(Array.isArray(job.requirements) ? job.requirements : []),
            ]
                .filter(Boolean)
                .join(" ")
                .toLowerCase();
            if (!haystack.includes(keyword)) {
                return false;
            }
        }

        return true;
    });
}

function renderJobDetailsDrawer(job, isExpanded) {
    const requirements = Array.isArray(job.requirements)
        ? job.requirements.filter(Boolean)
        : [];
    const benefits = Array.isArray(job.benefits)
        ? job.benefits.filter(Boolean)
        : [];
    const description = String(job.description ?? "").trim();

    const sections = [];
    if (description) {
        sections.push(`
            <div class="job-details-section">
                <strong>岗位描述</strong>
                <p>${escapeHtml(description)}</p>
            </div>
        `);
    }
    if (requirements.length) {
        sections.push(`
            <div class="job-details-section">
                <strong>任职要求</strong>
                <ul>
                    ${requirements
                        .map((item) => `<li>${escapeHtml(item)}</li>`)
                        .join("")}
                </ul>
            </div>
        `);
    }
    if (benefits.length) {
        sections.push(`
            <div class="job-details-section">
                <strong>福利亮点</strong>
                <p>${escapeHtml(benefits.join(" · "))}</p>
            </div>
        `);
    }
    if (!sections.length) {
        sections.push(`
            <div class="job-details-section">
                <p>暂无更多岗位详情。</p>
            </div>
        `);
    }

    return `
        <div
            class="job-details-drawer"
            data-job-details="${job.id}"
            ${isExpanded ? "" : "hidden"}
        >
            ${sections.join("")}
        </div>
    `;
}

function createJobCard(job) {
    const requirements = Array.isArray(job.requirements)
        ? job.requirements.slice(0, 4)
        : [];

    const requirementHtml = requirements.length
        ? `<span class="requirement-tag">${escapeHtml(
              requirements
                  .map((item) =>
                      String(item)
                          .trim()
                          .replace(/[；;，,\s]+$/, "")
                  )
                  .filter(Boolean)
                  .join("；")
          )}</span>`
        : `<span class="requirement-tag">暂无结构化要求</span>`;

    const sourceLabel = classifyJobSourceLabel(job);
    const statusLabel =
        JOB_STATUS_LABELS[job.status] ?? job.status;
    const isIgnored = job.status === "ignored";
    const isExpanded = jobState.expandedIds.has(job.id);

    const statusHtml =
        job.status && job.status !== "collected"
            ? `<span class="job-status status-${escapeHtml(job.status)}">${escapeHtml(
                  statusLabel
              )}</span>`
            : "";

    const collectedAt = getJobCollectedAt(job);
    const staleNoticeHtml = isJobCollectionStale(job)
        ? `<span class="job-stale-note">请核对岗位是否仍然存在</span>`
        : "";

    const sourceLinkHtml = job.source_url
        ? `<a
                class="job-action"
                href="${escapeHtml(job.source_url)}"
                target="_blank"
                rel="noreferrer"
            >岗位链接 ↗</a>`
        : "";

    return `
        <article class="job-card ${isIgnored ? "is-ignored" : ""}" data-job-card-id="${job.id}">
            <div class="job-card-header">
                <div class="job-card-title-block">
                    <h4>${escapeHtml(job.title)}</h4>

                    <p class="job-company">
                        ${escapeHtml(job.company)}
                    </p>
                </div>

                <div class="job-badges">
                    <span class="job-source-badge">${escapeHtml(sourceLabel)}</span>
                    ${statusHtml}
                </div>
            </div>

            <div class="job-meta">
                <span>
                    ${escapeHtml(job.location ?? "地点不限")}
                </span>

                <span>
                    ¥ ${escapeHtml(formatSalary(job))}
                </span>

                <span>
                    ${escapeHtml(
                        job.experience_level ?? "经验不限"
                    )}
                </span>

                <span>
                    ${escapeHtml(
                        job.education_level ?? "学历不限"
                    )}
                </span>
            </div>

            <div class="job-requirements">
                ${requirementHtml}
            </div>

            ${renderJobDetailsDrawer(job, isExpanded)}

            <div class="job-card-footer">
                <div class="job-date-group">
                    <span class="job-date">
                        导入于 ${escapeHtml(
                            formatDate(collectedAt)
                        )}
                    </span>
                    ${staleNoticeHtml}
                </div>

                <div class="job-actions">
                    ${sourceLinkHtml}
                    <button
                        class="job-action"
                        type="button"
                        data-job-action="toggle-details"
                        data-job-id="${job.id}"
                    >
                        ${isExpanded ? "收起详情" : "查看详情"}
                    </button>
                    <button
                        class="job-action job-action-primary analyze-job"
                        type="button"
                        data-job-id="${job.id}"
                    >
                        智能匹配
                    </button>
                    <button
                        class="job-action job-action-muted"
                        type="button"
                        data-job-action="toggle-ignore"
                        data-job-id="${job.id}"
                    >
                        ${isIgnored ? "恢复" : "忽略"}
                    </button>
                    <button
                        class="job-action job-action-danger"
                        type="button"
                        data-job-action="delete"
                        data-job-id="${job.id}"
                    >
                        删除
                    </button>
                </div>
            </div>
        </article>
    `;
}

function renderJobListSummary(filteredCount) {
    if (!jobListSummary) {
        return;
    }
    const totalCount = jobState.jobs.length;
    if (!totalCount) {
        jobListSummary.hidden = true;
        jobListSummary.innerHTML = "";
        return;
    }
    const hasCustomFilter = Boolean(
        String(jobSearchInput?.value ?? "").trim()
        || (jobSourceFilter?.value ?? "")
        || (jobStatusFilter?.value ?? "active_only") !== "active_only"
    );
    const text = hasCustomFilter
        ? `筛选结果：${filteredCount} / ${totalCount} 条岗位`
        : `共 ${filteredCount} 条有效岗位（总计 ${totalCount} 条）`;
    const resetBtn = hasCustomFilter
        ? `<button class="job-clear-filter" type="button" data-action="reset-job-filter">重置筛选</button>`
        : "";
    jobListSummary.hidden = false;
    jobListSummary.innerHTML = `<span>${escapeHtml(text)}</span>${resetBtn}`;
}

function renderJobPagination(total, totalPages) {
    if (!total) {
        jobPagination.hidden = true;
        jobPagination.innerHTML = "";
        return;
    }

    const page = jobState.page;

    jobPagination.hidden = false;
    jobPagination.innerHTML = `
        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条
        </span>

        <div class="pagination-actions">
            <button
                class="button button-secondary"
                type="button"
                data-job-page="${page - 1}"
                ${page <= 1 ? "disabled" : ""}
            >
                上一页
            </button>

            <button
                class="button button-secondary"
                type="button"
                data-job-page="${page + 1}"
                ${page >= totalPages ? "disabled" : ""}
            >
                下一页
            </button>
        </div>
    `;
}

function renderJobPage(page = jobState.page) {
    const filteredJobs = getFilteredJobs();
    const total = filteredJobs.length;
    const totalPages = Math.max(
        1,
        Math.ceil(total / jobPageSize)
    );

    renderJobListSummary(total);

    if (!total) {
        jobState.page = 1;
        jobList.innerHTML = jobState.jobs.length
            ? `
                <div class="list-empty">
                    当前筛选条件下暂无岗位，请调整关键词或筛选状态。
                </div>
            `
            : `
                <div class="list-empty">
                    暂无岗位，请在左侧粘贴岗位信息或使用浏览器插件采集。
                </div>
            `;
        renderJobPagination(0, 1);
        return;
    }

    jobState.page = Math.min(
        Math.max(1, page),
        totalPages
    );

    const startIndex =
        (jobState.page - 1) * jobPageSize;
    const pageItems = filteredJobs.slice(
        startIndex,
        startIndex + jobPageSize
    );

    jobList.innerHTML = pageItems
        .map(createJobCard)
        .join("");

    renderJobPagination(total, totalPages);
}

async function loadJobs() {
    jobPagination.hidden = true;
    jobList.innerHTML = `
        <div class="loading-state">
            正在读取岗位……
        </div>
    `;

    try {
        const data = await requestJson("/api/jobs");
        const jobs = extractList(data);

        jobState.jobs = jobs;
        renderJobPage(jobState.page);
    } catch (error) {
        jobPagination.hidden = true;
        if (jobListSummary) {
            jobListSummary.hidden = true;
        }
        jobList.innerHTML = `
            <div class="list-error">
                岗位读取失败：
                ${escapeHtml(error.message)}
            </div>
        `;
    }
}

function showImportMessage(type, message) {
    jobImportMessage.className = `form-message ${type}`;
    jobImportMessage.textContent = message;
}

function clearImportMessage() {
    jobImportMessage.className = "form-message";
    jobImportMessage.textContent = "";
}

async function importJob(event) {
    event.preventDefault();
    clearImportMessage();

    const rawText = jobRawText.value.trim();
    const sourceUrlValue = String(jobSourceUrl?.value ?? "").trim() || null;

    if (rawText.length < 20) {
        showImportMessage(
            "error",
            "岗位原文至少需要输入 20 个字符。"
        );
        return;
    }

    jobImportSubmit.disabled = true;
    jobImportSubmit.textContent = "AI 正在解析岗位……";

    showImportMessage(
        "info",
        "正在调用大模型提取岗位信息，请稍候。"
    );

    try {
        const job = await requestJson(
            "/api/jobs/import-text",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    raw_text: rawText,
                    source_platform: jobSourcePlatform.value,
                    source_url: sourceUrlValue,
                }),
            }
        );

        showImportMessage(
            "success",
            `岗位“${job.title}”已经解析并保存。`
        );

        jobImportForm.reset();

        jobState.page = 1;
        await loadJobs();
    } catch (error) {
        showImportMessage(
            "error",
            `导入失败：${error.message}`
        );
    } finally {
        jobImportSubmit.disabled = false;
        jobImportSubmit.textContent = "使用 AI 解析并保存";
    }
}

function toggleImportPanel() {
    jobState.importCollapsed = !jobState.importCollapsed;
    jobsLayout?.classList.toggle(
        "is-import-collapsed",
        jobState.importCollapsed
    );
    if (toggleImportPanelButton) {
        toggleImportPanelButton.textContent = jobState.importCollapsed
            ? "展开导入区"
            : "收起导入区";
    }
}

jobImportForm.addEventListener("submit", importJob);
reloadJobsButton.addEventListener("click", loadJobs);
toggleImportPanelButton?.addEventListener("click", toggleImportPanel);

jobSearchInput?.addEventListener("input", () => {
    jobState.page = 1;
    renderJobPage(1);
});

jobSourceFilter?.addEventListener("change", () => {
    jobState.page = 1;
    renderJobPage(1);
});

jobStatusFilter?.addEventListener("change", () => {
    jobState.page = 1;
    renderJobPage(1);
});

jobListSummary?.addEventListener("click", (event) => {
    if (!event.target.closest('[data-action="reset-job-filter"]')) {
        return;
    }
    if (jobSearchInput) {
        jobSearchInput.value = "";
    }
    if (jobSourceFilter) {
        jobSourceFilter.value = "";
    }
    if (jobStatusFilter) {
        jobStatusFilter.value = "active_only";
    }
    jobState.page = 1;
    renderJobPage(1);
});

jobPagination.addEventListener("click", (event) => {
    const button = event.target.closest(
        "[data-job-page]"
    );

    if (!button || button.disabled) {
        return;
    }

    const requestedPage = Number(
        button.dataset.jobPage
    );

    if (
        !Number.isInteger(requestedPage)
        || requestedPage < 1
    ) {
        return;
    }

    renderJobPage(requestedPage);

    document
        .querySelector("#job-list-panel")
        ?.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
});

jobList.addEventListener("click", async (event) => {
    const analyzeButton = event.target.closest(".analyze-job");
    if (analyzeButton) {
        sessionStorage.setItem(
            "selectedJobId",
            analyzeButton.dataset.jobId
        );
        window.location.href = "/ui/matches";
        return;
    }

    const actionButton = event.target.closest("[data-job-action]");
    if (!actionButton) {
        return;
    }

    const jobId = Number(actionButton.dataset.jobId);
    const job = jobState.jobs.find((item) => item.id === jobId);
    if (!job) {
        return;
    }

    const action = actionButton.dataset.jobAction;
    if (action === "toggle-details") {
        if (jobState.expandedIds.has(jobId)) {
            jobState.expandedIds.delete(jobId);
        } else {
            jobState.expandedIds.add(jobId);
        }
        renderJobPage(jobState.page);
        return;
    }

    if (action === "toggle-ignore") {
        const nextStatus = job.status === "ignored" ? "collected" : "ignored";
        actionButton.disabled = true;
        try {
            const updated = await requestJson(`/api/jobs/${jobId}`, {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ status: nextStatus }),
            });
            job.status = updated.status;
            renderJobPage(jobState.page);
        } catch (error) {
            window.alert(`状态更新失败：${error.message}`);
        } finally {
            actionButton.disabled = false;
        }
        return;
    }

    if (action === "delete") {
        if (
            !window.confirm(
                `确定删除岗位“${job.title}（${job.company}）”吗？关联的匹配分析记录也会一并清除。`
            )
        ) {
            return;
        }
        actionButton.disabled = true;
        try {
            const response = await fetch(`/api/jobs/${jobId}`, {
                method: "DELETE",
            });
            if (!response.ok) {
                let detail = `删除失败：HTTP ${response.status}`;
                try {
                    const data = await response.json();
                    if (data?.detail) {
                        detail = data.detail;
                    }
                } catch {
                    // ignore json error
                }
                throw new Error(detail);
            }
            jobState.expandedIds.delete(jobId);
            jobState.jobs = jobState.jobs.filter((item) => item.id !== jobId);
            renderJobPage(jobState.page);
        } catch (error) {
            window.alert(error.message);
        } finally {
            actionButton.disabled = false;
        }
    }
});

loadJobs();
