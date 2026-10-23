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

async function loadJobs() {
    jobList.innerHTML = `
        <div class="loading-state">
            正在读取岗位……
        </div>
    `;

    try {
        const data = await requestJson("/api/jobs");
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