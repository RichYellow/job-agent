const jobImportForm = document.querySelector("#job-import-form");
const jobRawText = document.querySelector("#job-raw-text");
const jobSourcePlatform = document.querySelector(
    "#job-source-platform"
);
const jobImportMessage = document.querySelector(
    "#job-import-message"
);
const jobImportSubmit = document.querySelector(
    "#job-import-submit"
);
const jobList = document.querySelector("#job-list");
const reloadJobsButton = document.querySelector("#reload-jobs");
const jobPagination = document.querySelector(
    "#job-pagination"
);

const jobPageSize = 2;

const JOB_STATUS_LABELS = {
    collected: "已收集",
    analyzed: "已分析",
};

const jobState = {
    jobs: [],
    page: 1,
};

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

    const statusLabel =
        JOB_STATUS_LABELS[job.status] ?? job.status;

    const statusHtml =
        job.status && job.status !== "collected"
            ? `<span class="job-status">${escapeHtml(
                  statusLabel
              )}</span>`
            : "";

    return `
        <article class="job-card">
            <div class="job-card-header">
                <div>
                    <h4>${escapeHtml(job.title)}</h4>

                    <p class="job-company">
                        ${escapeHtml(job.company)}
                    </p>
                </div>

                ${statusHtml}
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

            <div class="job-card-footer">
                <span class="job-date">
                    导入于 ${escapeHtml(
                        formatDate(job.created_at)
                    )}
                </span>

                <div class="job-actions">
                    <button
                        class="job-action analyze-job"
                        type="button"
                        data-job-id="${job.id}"
                    >
                        智能匹配
                    </button>
                </div>
            </div>
        </article>
    `;
}

function renderJobPagination(totalPages) {
    const total = jobState.jobs.length;

    if (!total) {
        jobPagination.hidden = true;
        jobPagination.innerHTML = "";
        return;
    }

    const page = jobState.page;

    jobPagination.hidden = false;
    jobPagination.innerHTML = `
        <button
            class="button button-secondary"
            type="button"
            data-job-page="${page - 1}"
            ${page <= 1 ? "disabled" : ""}
        >
            上一页
        </button>

        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条
        </span>

        <button
            class="button button-secondary"
            type="button"
            data-job-page="${page + 1}"
            ${page >= totalPages ? "disabled" : ""}
        >
            下一页
        </button>
    `;
}

function renderJobPage(page = jobState.page) {
    const total = jobState.jobs.length;
    const totalPages = Math.max(
        1,
        Math.ceil(total / jobPageSize)
    );

    jobState.page = Math.min(
        Math.max(1, page),
        totalPages
    );

    const startIndex =
        (jobState.page - 1) * jobPageSize;
    const pageItems = jobState.jobs.slice(
        startIndex,
        startIndex + jobPageSize
    );

    jobList.innerHTML = pageItems
        .map(createJobCard)
        .join("");

    renderJobPagination(totalPages);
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

        if (!jobs.length) {
            jobState.jobs = [];
            jobState.page = 1;
            jobList.innerHTML = `
                <div class="list-empty">
                    暂无岗位，请在左侧粘贴岗位信息进行导入。
                </div>
            `;
            renderJobPagination(1);
            return;
        }

        jobState.jobs = jobs;
        renderJobPage(jobState.page);
    } catch (error) {
        jobPagination.hidden = true;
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
                    source_url: null,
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
        jobImportSubmit.textContent = "✦ 使用 AI 解析并保存";
    }
}

jobImportForm.addEventListener("submit", importJob);
reloadJobsButton.addEventListener("click", loadJobs);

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

jobList.addEventListener("click", (event) => {
    const button = event.target.closest(".analyze-job");

    if (!button) {
        return;
    }

    sessionStorage.setItem(
        "selectedJobId",
        button.dataset.jobId
    );

    window.location.href = "/ui/matches";
});

loadJobs();
