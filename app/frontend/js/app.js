const systemIndicator = document.querySelector("#system-indicator");
const systemStatus = document.querySelector("#system-status");

const dashboardPage = document.querySelector("#dashboard-page");
const jobsPage = document.querySelector("#jobs-page");
const emptyPage = document.querySelector("#empty-page");
const emptyPageTitle = document.querySelector("#empty-page-title");

const pageHeading = document.querySelector(".topbar h1");
const refreshButton = document.querySelector("#refresh-dashboard");
const importJobButton = document.querySelector("#import-job-button");
const startWorkflowButton = document.querySelector(
    "#start-workflow-button"
);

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

const countElements = {
    resumes: document.querySelector("#resume-count"),
    jobs: document.querySelector("#job-count"),
    matches: document.querySelector("#match-count"),
    applications: document.querySelector("#application-count"),
};

const pageNames = {
    dashboard: "求职工作台",
    resumes: "我的简历",
    jobs: "岗位管理",
    matches: "智能匹配",
    applications: "投递记录",
    settings: "模型设置",
};

const apiEndpoints = {
    resumes: "/api/resumes",
    jobs: "/api/jobs",
    matches: "/api/job-matches",
    applications: "/api/job-applications",
};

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

async function fetchJson(url, options = {}) {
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

function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

async function checkSystemStatus() {
    systemIndicator.classList.remove("online", "offline");
    systemStatus.textContent = "正在连接后端";

    try {
        await fetchJson("/api/health");

        systemIndicator.classList.add("online");
        systemStatus.textContent = "后端服务运行正常";
    } catch (error) {
        systemIndicator.classList.add("offline");
        systemStatus.textContent = "后端服务连接失败";

        console.error(error);
    }
}

async function loadDashboardCounts() {
    Object.values(countElements).forEach((element) => {
        element.textContent = "...";
    });

    const tasks = Object.entries(apiEndpoints).map(
        async ([name, endpoint]) => {
            try {
                const data = await fetchJson(endpoint);
                const records = extractList(data);

                countElements[name].textContent = records.length;
            } catch (error) {
                countElements[name].textContent = "!";
                console.error(error);
            }
        }
    );

    await Promise.all(tasks);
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

    const period = job.salary_period === "year"
        ? "/年"
        : "/月";

    return `${range}${period}`;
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

function createJobCard(job) {
    const requirements = Array.isArray(job.requirements)
        ? job.requirements.slice(0, 4)
        : [];

    const requirementHtml = requirements.length
        ? requirements
            .map(
                (requirement) => `
                    <span class="requirement-tag">
                        ${escapeHtml(requirement)}
                    </span>
                `
            )
            .join("")
        : `
            <span class="requirement-tag">
                暂无结构化要求
            </span>
        `;

    return `
        <article class="job-card">
            <div class="job-card-header">
                <div>
                    <h4>${escapeHtml(job.title)}</h4>

                    <p class="job-company">
                        ${escapeHtml(job.company)}
                    </p>
                </div>

                <span class="job-status">
                    ${escapeHtml(job.status ?? "collected")}
                </span>
            </div>

            <div class="job-meta">
                <span>
                    📍 ${escapeHtml(job.location ?? "地点不限")}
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
                    导入于 ${escapeHtml(formatDate(job.created_at))}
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

async function loadJobs() {
    jobList.innerHTML = `
        <div class="loading-state">
            正在读取岗位……
        </div>
    `;

    try {
        const data = await fetchJson("/api/jobs");
        const jobs = extractList(data);

        if (!jobs.length) {
            jobList.innerHTML = `
                <div class="list-empty">
                    暂无岗位，请在左侧粘贴岗位信息进行导入。
                </div>
            `;
            return;
        }

        jobList.innerHTML = jobs
            .map(createJobCard)
            .join("");
    } catch (error) {
        jobList.innerHTML = `
            <div class="list-error">
                岗位读取失败：${escapeHtml(error.message)}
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
        const job = await fetchJson("/api/jobs/import-text", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                raw_text: rawText,
                source_platform: jobSourcePlatform.value,
                source_url: null,
            }),
        });

        showImportMessage(
            "success",
            `岗位“${job.title}”已经解析并保存。`
        );

        jobImportForm.reset();

        await Promise.all([
            loadJobs(),
            loadDashboardCounts(),
        ]);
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

function setActiveNavigation(pageName) {
    document.querySelectorAll(".nav-item").forEach((button) => {
        button.classList.toggle(
            "active",
            button.dataset.page === pageName
        );
    });
}

function hideAllPages() {
    dashboardPage.classList.remove("active");
    jobsPage.classList.remove("active");
    emptyPage.classList.remove("active");
}

function showPage(pageName) {
    const title = pageNames[pageName] ?? "JobPilot";

    setActiveNavigation(pageName);
    pageHeading.textContent = title;
    hideAllPages();

    if (pageName === "dashboard") {
        dashboardPage.classList.add("active");
        refreshButton.style.display = "";
        importJobButton.style.display = "";

        loadDashboardCounts();
        return;
    }

    if (pageName === "jobs") {
        jobsPage.classList.add("active");
        refreshButton.style.display = "none";
        importJobButton.style.display = "none";

        loadJobs();
        return;
    }

    emptyPage.classList.add("active");
    emptyPageTitle.textContent = title;

    refreshButton.style.display = "none";
    importJobButton.style.display = "none";
}

function bindNavigation() {
    document.querySelectorAll("[data-page]").forEach((element) => {
        element.addEventListener("click", () => {
            showPage(element.dataset.page);
        });
    });

    importJobButton.addEventListener("click", () => {
        showPage("jobs");
    });

    startWorkflowButton.addEventListener("click", () => {
        showPage("jobs");
    });

    refreshButton.addEventListener("click", async () => {
        refreshButton.disabled = true;
        refreshButton.textContent = "刷新中……";

        await Promise.all([
            checkSystemStatus(),
            loadDashboardCounts(),
        ]);

        refreshButton.disabled = false;
        refreshButton.textContent = "刷新数据";
    });

    reloadJobsButton.addEventListener("click", loadJobs);
    jobImportForm.addEventListener("submit", importJob);

    jobList.addEventListener("click", (event) => {
        const button = event.target.closest(".analyze-job");

        if (!button) {
            return;
        }

        sessionStorage.setItem(
            "selectedJobId",
            button.dataset.jobId
        );

        showPage("matches");
    });
}

async function initializeApplication() {
    bindNavigation();

    await Promise.all([
        checkSystemStatus(),
        loadDashboardCounts(),
    ]);
}

initializeApplication();