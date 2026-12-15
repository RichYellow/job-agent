const matchForm = document.querySelector("#match-form");
const matchResumeSelect = document.querySelector(
    "#match-resume-id"
);
const matchJobSelect = document.querySelector(
    "#match-job-id"
);
const matchSubmitButton = document.querySelector(
    "#match-submit"
);
const matchFormMessage = document.querySelector(
    "#match-form-message"
);
const matchResultSection = document.querySelector(
    "#match-result-section"
);
const tailoredResumeSection = document.querySelector(
    "#tailored-resume-section"
);
const matchHistoryList = document.querySelector(
    "#match-history-list"
);
const matchHistoryPagination = document.querySelector(
    "#match-history-pagination"
);
const reloadMatchesButton = document.querySelector(
    "#reload-matches"
);
const matchSortButtons = Array.from(
    document.querySelectorAll("[data-match-sort]")
);
const matchTabButtons = Array.from(
    document.querySelectorAll("[data-match-tab]")
);
const matchTabPanels = {
    library: document.querySelector("#match-tab-library"),
    assistant: document.querySelector("#match-tab-assistant"),
};

let resumesById = new Map();
let jobsById = new Map();
let matchesById = new Map();
let currentTailoredResume = null;
let currentMatchId = null;
const matchHistoryPageSize = 5;
const matchHistoryState = {
    matches: [],
    page: 1,
    sort: "latest",
};

function showMatchMessage(type, message) {
    matchFormMessage.className = `form-message ${type}`;
    matchFormMessage.textContent = message;
}

function clearMatchMessage() {
    matchFormMessage.className = "form-message";
    matchFormMessage.textContent = "";
}

function recommendationLabel(value) {
    const labels = {
        strong_match: "高度匹配",
        good_match: "较为匹配",
        moderate_match: "中等匹配",
        weak_match: "匹配较弱",
        not_recommended: "暂不推荐",
    };

    return labels[value] ?? value ?? "待评估";
}

function renderListItems(items, emptyText) {
    if (!Array.isArray(items) || !items.length) {
        return `
            <li>${escapeHtml(emptyText)}</li>
        `;
    }

    return items
        .map(
            (item) => `
                <li>${escapeHtml(item)}</li>
            `
        )
        .join("");
}

function wasReplacedAfterMatch(resource, match) {
    if (!resource) {
        return true;
    }

    const resourceCreatedAt = Date.parse(resource.created_at);
    const matchCreatedAt = Date.parse(match.created_at);

    return (
        Number.isFinite(resourceCreatedAt)
        && Number.isFinite(matchCreatedAt)
        && resourceCreatedAt > matchCreatedAt
    );
}

function getResumeName(match) {
    const resume = resumesById.get(String(match.resume_id));
    const snapshot = match.resume_name_snapshot;

    if (wasReplacedAfterMatch(resume, match)) {
        return snapshot
            ? `简历已删除（${snapshot}）`
            : `简历 #${match.resume_id}（已删除）`;
    }

    return snapshot || resume.resume_name;
}

function getJobName(match) {
    const job = jobsById.get(String(match.job_id));
    const title = match.job_title_snapshot;
    const company = match.job_company_snapshot;

    if (wasReplacedAfterMatch(job, match)) {
        const snapshotName = title
            ? `${title}${company ? ` · ${company}` : ""}`
            : null;
        return snapshotName
            ? `岗位已删除（${snapshotName}）`
            : `岗位 #${match.job_id}（已删除）`;
    }

    return `${title || job.title} · ${company || job.company}`;
}

function getJobSourceLabel(match) {
    return match.job_source_site || "未知网站";
}

function getJobSourceClass(match) {
    const label = getJobSourceLabel(match);
    if (label === "BOSS直聘") {
        return "history-source-boss";
    }
    if (label === "前程无忧") {
        return "history-source-51job";
    }
    return "history-source-other";
}

function getJobSourceUrl(match) {
    return String(match.job_source_url || "").trim();
}

async function copyTextToClipboard(value) {
    if (navigator.clipboard?.writeText) {
        try {
            await navigator.clipboard.writeText(value);
            return;
        } catch {
            // Fall through to the legacy copy path.
        }
    }

    const textarea = document.createElement("textarea");
    textarea.value = value;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.left = "-9999px";
    textarea.style.top = "0";
    document.body.append(textarea);
    textarea.select();
    textarea.setSelectionRange(0, textarea.value.length);
    const copied = document.execCommand("copy");
    textarea.remove();
    if (!copied) {
        throw new Error("浏览器未允许复制");
    }
}

function renderMatchResult(match) {
    const resumeName = getResumeName(match);
    const jobName = getJobName(match);
    const jobSourceUrl = getJobSourceUrl(match);
    currentMatchId = match.id;

    tailoredResumeSection.hidden = true;
    tailoredResumeSection.innerHTML = "";

    matchResultSection.innerHTML = `
        <article class="match-result-card">
            <header class="match-result-header">
                <div class="score-circle">
                    <strong>${escapeHtml(match.score)}</strong>
                    <span>匹配分</span>
                </div>

                <div class="match-result-title">
                    <h2>
                        ${escapeHtml(resumeName)}
                        ×
                        ${escapeHtml(jobName)}
                    </h2>

                    <p>
                        ${escapeHtml(
                            match.summary ?? "暂无分析摘要"
                        )}
                    </p>
                </div>

                <span class="recommendation-badge">
                    ${escapeHtml(
                        recommendationLabel(
                            match.recommendation
                        )
                    )}
                </span>
            </header>

            <div class="match-detail-grid">
                <section class="match-detail match-strengths">
                    <h3>✓ 匹配优势</h3>

                    <ul>
                        ${renderListItems(
                            match.strengths,
                            "暂无明显匹配优势"
                        )}
                    </ul>
                </section>

                <section class="match-detail match-gaps">
                    <h3>△ 能力差距</h3>

                    <ul>
                        ${renderListItems(
                            match.gaps,
                            "暂无明显能力差距"
                        )}
                    </ul>
                </section>

                <section class="match-detail match-suggestions">
                    <h3>✦ 优化建议</h3>

                    <ul>
                        ${renderListItems(
                            match.suggestions,
                            "暂无额外优化建议"
                        )}
                    </ul>
                </section>
            </div>

           <footer class="match-meta">
                <div class="match-meta-info">
                    <span>
                        来源网站：
                        ${escapeHtml(getJobSourceLabel(match))}
                    </span>

                    <span>
                        使用模型：
                        ${escapeHtml(
                            match.model_name ?? "未知模型"
                        )}
                    </span>

                    <span>
                        分析时间：
                        ${escapeHtml(
                            formatDate(match.updated_at)
                        )}
                    </span>
                </div>

                <div class="match-meta-actions">
                    <button
                        class="
                            button
                            button-secondary
                            copy-job-link
                        "
                        type="button"
                        data-match-id="${match.id}"
                        ${jobSourceUrl ? "" : "disabled"}
                        title="${
                            jobSourceUrl
                                ? "复制保存的岗位来源链接"
                                : "该历史记录没有保存岗位链接"
                        }"
                    >
                        复制岗位链接
                    </button>

                    <button
                        class="
                            button
                            button-secondary
                            record-match-application
                        "
                        type="button"
                        data-resume-id="${match.resume_id}"
                        data-job-id="${match.job_id}"
                        data-application-url="${escapeHtml(jobSourceUrl)}"
                    >
                        我已投递，记入台账
                    </button>

                    <button
                        class="
                            button
                            button-primary
                            tailor-resume-button
                        "
                        type="button"
                        data-match-id="${match.id}"
                        data-resume-id="${match.resume_id}"
                        data-job-id="${match.job_id}"
                    >
                        ✦ AI 定制简历
                    </button>
                </div>
            </footer>
        </article>
    `;
}

function formatTailoredPeriod(startDate, endDate) {
    const start = startDate || "时间未填写";
    const end = endDate || "至今";

    return `${start} - ${end}`;
}


function renderTailoredEducation(items) {
    if (!Array.isArray(items) || !items.length) {
        return `
            <div class="tailored-empty">
                暂无教育经历
            </div>
        `;
    }

    return items
        .map(
            (item) => `
                <article class="tailored-entry education-entry">
                    <div class="tailored-entry-heading">
                        <div>
                            <h4>${escapeHtml(item.school)}</h4>

                            <p>
                                ${escapeHtml(
                                    item.major ?? "专业未填写"
                                )}
                                ·
                                ${escapeHtml(
                                    item.degree ?? "学历未填写"
                                )}
                            </p>
                        </div>

                        <span>
                            ${escapeHtml(
                                formatTailoredPeriod(
                                    item.start_date,
                                    item.end_date
                                )
                            )}
                        </span>
                    </div>

                    ${
                        item.description
                            ? `
                                <p class="tailored-entry-description">
                                    ${escapeHtml(item.description)}
                                </p>
                            `
                            : ""
                    }
                </article>
            `
        )
        .join("");
}


function renderTailoredWorkExperience(items) {
    if (!Array.isArray(items) || !items.length) {
        return `
            <div class="tailored-empty">
                暂无工作经历
            </div>
        `;
    }

    return items
        .map(
            (item) => `
                <article class="tailored-entry work-entry">
                    <div class="tailored-entry-heading">
                        <div>
                            <h4>${escapeHtml(item.position)}</h4>

                            <p>${escapeHtml(item.company)}</p>
                        </div>

                        <span>
                            ${escapeHtml(
                                formatTailoredPeriod(
                                    item.start_date,
                                    item.end_date
                                )
                            )}
                        </span>
                    </div>

                    ${
                        item.description
                            ? `
                                <p class="tailored-entry-description">
                                    ${escapeHtml(item.description)}
                                </p>
                            `
                            : ""
                    }

                    ${
                        Array.isArray(item.achievements)
                        && item.achievements.length
                            ? `
                                <ul class="tailored-entry-list">
                                    ${item.achievements
                                        .map(
                                            (achievement) => `
                                                <li>
                                                    ${escapeHtml(
                                                        achievement
                                                    )}
                                                </li>
                                            `
                                        )
                                        .join("")}
                                </ul>
                            `
                            : ""
                    }
                </article>
            `
        )
        .join("");
}


function renderTailoredProjectExperience(items) {
    if (!Array.isArray(items) || !items.length) {
        return `
            <div class="tailored-empty">
                暂无项目经历
            </div>
        `;
    }

    return items
        .map(
            (item) => `
                <article class="tailored-entry project-entry">
                    <div class="tailored-entry-heading">
                        <div>
                            <h4>${escapeHtml(item.name)}</h4>

                            <p>
                                ${escapeHtml(
                                    item.role ?? "项目角色未填写"
                                )}
                            </p>
                        </div>

                        <span>
                            ${escapeHtml(
                                formatTailoredPeriod(
                                    item.start_date,
                                    item.end_date
                                )
                            )}
                        </span>
                    </div>

                    ${
                        item.description
                            ? `
                                <p class="tailored-entry-description">
                                    ${escapeHtml(item.description)}
                                </p>
                            `
                            : ""
                    }

                    ${
                        Array.isArray(item.technologies)
                        && item.technologies.length
                            ? `
                                <div class="tailored-technology-list">
                                    ${item.technologies
                                        .map(
                                            (technology) => `
                                                <span>
                                                    ${escapeHtml(
                                                        technology
                                                    )}
                                                </span>
                                            `
                                        )
                                        .join("")}
                                </div>
                            `
                            : ""
                    }

                    ${
                        Array.isArray(item.achievements)
                        && item.achievements.length
                            ? `
                                <ul class="tailored-entry-list">
                                    ${item.achievements
                                        .map(
                                            (achievement) => `
                                                <li>
                                                    ${escapeHtml(
                                                        achievement
                                                    )}
                                                </li>
                                            `
                                        )
                                        .join("")}
                                </ul>
                            `
                            : ""
                    }
                </article>
            `
        )
        .join("");
}

function renderTailoredResumePreview(result) {
    const resume = result.tailored_resume;

    currentTailoredResume = result;
    tailoredResumeSection.hidden = false;

    tailoredResumeSection.innerHTML = `
        <article class="tailored-resume-card">
            <header class="tailored-resume-header">
                <div>
                    <span class="section-label">
                        AI TAILORED RESUME
                    </span>

                    <h2>
                        ${escapeHtml(resume.resume_name)}
                    </h2>

                    <p>
                        面向
                        <strong>
                            ${escapeHtml(
                                resume.target_position
                                ?? "目标岗位"
                            )}
                        </strong>
                        生成的定制简历预览
                    </p>
                </div>

                <span class="tailored-preview-badge">
                    尚未保存
                </span>
            </header>

            <div class="tailored-advice-grid">
                <section class="tailored-advice-card">
                    <h3>✦ 本次优化</h3>

                    <ul>
                        ${renderListItems(
                            result.optimization_notes,
                            "暂无优化说明"
                        )}
                    </ul>
                </section>

                <section class="
                    tailored-advice-card
                    tailored-warning-card
                ">
                    <h3>△ 事实缺口提醒</h3>

                    <ul>
                        ${renderListItems(
                            result.fact_warnings,
                            "未发现需要提醒的事实缺口"
                        )}
                    </ul>
                </section>
            </div>

            <section class="tailored-preview-panel">
                <div class="tailored-person-header">
                    <div>
                        <h2>
                            ${escapeHtml(resume.full_name)}
                        </h2>

                        <p>
                            ${escapeHtml(
                                resume.target_position
                                ?? "暂未填写目标岗位"
                            )}
                        </p>
                    </div>

                    <div class="tailored-contact">
                        <span>
                            ${escapeHtml(
                                resume.phone ?? "未填写电话"
                            )}
                        </span>

                        <span>
                            ${escapeHtml(
                                resume.email ?? "未填写邮箱"
                            )}
                        </span>

                        <span>
                            ${escapeHtml(
                                resume.location ?? "未填写所在地"
                            )}
                        </span>
                    </div>
                </div>

                <div class="tailored-preview-block">
                    <h3>职业概述</h3>

                    <p>
                        ${escapeHtml(
                            resume.summary ?? "暂无职业概述"
                        )}
                    </p>
                </div>

                <div class="tailored-preview-block">
                    <h3>核心技能</h3>

                    <div class="tailored-skill-list">
                        ${(resume.skills ?? [])
                            .map(
                                (skill) => `
                                    <span>
                                        ${escapeHtml(skill)}
                                    </span>
                                `
                            )
                            .join("")}
                    </div>
                </div>

                <div class="
                    tailored-preview-block
                    tailored-education-block
                ">
                    <h3>教育经历</h3>

                    <div class="tailored-entry-container">
                        ${renderTailoredEducation(
                            resume.education
                        )}
                    </div>
                </div>

                <div class="
                    tailored-preview-block
                    tailored-work-block
                ">
                    <h3>工作经历</h3>

                    <div class="tailored-entry-container">
                        ${renderTailoredWorkExperience(
                            resume.work_experience
                        )}
                    </div>
                </div>

                <div class="
                    tailored-preview-block
                    tailored-project-block
                ">
                    <h3>项目经历</h3>

                    <div class="tailored-entry-container">
                        ${renderTailoredProjectExperience(
                            resume.project_experience
                        )}
                    </div>
                </div>
            </section>

            <section class="tailored-cover-letter">
                <h3>针对岗位生成的求职信</h3>

                <p>
                    ${escapeHtml(
                        result.cover_letter
                        ?? "本次没有生成求职信。"
                    )}
                </p>
            </section>

            <footer class="tailored-actions">
                <div>
                    <strong>确认内容真实无误后再保存</strong>

                    <span>
                        保存后将生成一份新简历，不会覆盖原始简历。
                    </span>
                </div>

                <button
                    class="button button-primary save-tailored-resume"
                    type="button"
                >
                    保存为新简历
                </button>
            </footer>

        </article>
    `;

    tailoredResumeSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

function createHistoryItem(match) {
    const resumeName = getResumeName(match);
    const jobName = getJobName(match);
    const sourceLabel = getJobSourceLabel(match);

    return `
        <article class="match-history-item">
            <div class="history-score">
                ${escapeHtml(match.score)}
            </div>

            <div class="history-main">
                <div class="history-title-row">
                    <span class="history-source ${
                        getJobSourceClass(match)
                    }">
                        ${escapeHtml(sourceLabel)}
                    </span>
                    <strong>
                        ${escapeHtml(resumeName)}
                        ×
                        ${escapeHtml(jobName)}
                    </strong>
                </div>

                <span>
                    ${escapeHtml(
                        recommendationLabel(
                            match.recommendation
                        )
                    )}
                    ·
                    ${escapeHtml(
                        formatDate(match.updated_at)
                    )}
                </span>
            </div>

            <div class="history-actions">
                <button
                    class="history-action view-match"
                    type="button"
                    data-match-id="${match.id}"
                >
                    查看详情
                </button>
                <button
                    class="history-action delete-match"
                    type="button"
                    data-match-id="${match.id}"
                >
                    删除
                </button>
            </div>
        </article>
    `;
}

function renderMatchHistoryPagination(totalPages) {
    const total = matchHistoryState.matches.length;

    if (!total) {
        matchHistoryPagination.hidden = true;
        matchHistoryPagination.innerHTML = "";
        return;
    }

    const page = matchHistoryState.page;

    matchHistoryPagination.hidden = false;
    matchHistoryPagination.innerHTML = `
        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条
        </span>

        <div class="pagination-actions">
            <button
                class="button button-secondary"
                type="button"
                data-match-history-page="${page - 1}"
                ${page <= 1 ? "disabled" : ""}
            >
                上一页
            </button>

            <button
                class="button button-secondary"
                type="button"
                data-match-history-page="${page + 1}"
                ${page >= totalPages ? "disabled" : ""}
            >
                下一页
            </button>
        </div>
    `;
}

function matchTimestamp(match) {
    const raw = match?.updated_at || match?.created_at || "";
    const parsed = Date.parse(raw);
    return Number.isFinite(parsed) ? parsed : 0;
}

function getSortedMatches(matches, sortMode = matchHistoryState.sort) {
    return [...matches].sort((left, right) => {
        if (sortMode === "score") {
            const scoreDiff = (right.score ?? -1) - (left.score ?? -1);
            if (scoreDiff !== 0) {
                return scoreDiff;
            }
            const timeDiff = matchTimestamp(right) - matchTimestamp(left);
            if (timeDiff !== 0) {
                return timeDiff;
            }
            return (right.id ?? 0) - (left.id ?? 0);
        }
        const timeDiff = matchTimestamp(right) - matchTimestamp(left);
        if (timeDiff !== 0) {
            return timeDiff;
        }
        const scoreDiff = (right.score ?? -1) - (left.score ?? -1);
        if (scoreDiff !== 0) {
            return scoreDiff;
        }
        return (right.id ?? 0) - (left.id ?? 0);
    });
}

function renderMatchHistoryPage(page = matchHistoryState.page) {
    const sortedMatches = getSortedMatches(matchHistoryState.matches);
    const total = sortedMatches.length;
    const totalPages = Math.max(
        1,
        Math.ceil(total / matchHistoryPageSize)
    );

    matchHistoryState.page = Math.min(
        Math.max(1, page),
        totalPages
    );

    const startIndex =
        (matchHistoryState.page - 1)
        * matchHistoryPageSize;
    const pageItems = sortedMatches.slice(
        startIndex,
        startIndex + matchHistoryPageSize
    );

    matchHistoryList.innerHTML = pageItems
        .map(createHistoryItem)
        .join("");

    renderMatchHistoryPagination(totalPages);
}

async function loadSelectors({preserveSelection = false} = {}) {
    const previousResumeId = preserveSelection
        ? matchResumeSelect.value
        : "";
    const previousJobId = preserveSelection
        ? matchJobSelect.value
        : "";

    if (!preserveSelection) {
        matchResumeSelect.innerHTML = `
            <option value="">正在读取简历……</option>
        `;

        matchJobSelect.innerHTML = `
            <option value="">正在读取岗位……</option>
        `;
    }

    try {
        const [resumeData, jobData] = await Promise.all([
            requestJson("/api/resumes"),
            requestJson("/api/jobs"),
        ]);

        const resumes = extractList(resumeData);
        const jobs = extractList(jobData);

        resumesById = new Map(
            resumes.map((resume) => [
                String(resume.id),
                resume,
            ])
        );

        jobsById = new Map(
            jobs.map((job) => [
                String(job.id),
                job,
            ])
        );

        matchResumeSelect.innerHTML = `
            <option value="">请选择简历</option>
            ${resumes
                .map(
                    (resume) => `
                        <option value="${resume.id}">
                            ${escapeHtml(resume.resume_name)}
                            ${resume.is_default ? "（默认）" : ""}
                        </option>
                    `
                )
                .join("")}
        `;

        matchJobSelect.innerHTML = `
            <option value="">请选择岗位</option>
            ${jobs
                .map(
                    (job) => `
                        <option value="${job.id}">
                            ${escapeHtml(job.title)}
                            ·
                            ${escapeHtml(job.company)}
                        </option>
                    `
                )
                .join("")}
        `;

        const selectedResumeId = preserveSelection
            ? previousResumeId
            : sessionStorage.getItem("selectedResumeId");
        const selectedJobId = preserveSelection
            ? previousJobId
            : sessionStorage.getItem("selectedJobId");

        if (
            selectedResumeId &&
            resumesById.has(selectedResumeId)
        ) {
            matchResumeSelect.value = selectedResumeId;
        } else {
            const defaultResume = resumes.find(
                (resume) => resume.is_default
            );

            if (defaultResume) {
                matchResumeSelect.value = defaultResume.id;
            }
        }

        if (
            selectedJobId &&
            jobsById.has(selectedJobId)
        ) {
            matchJobSelect.value = selectedJobId;
        }

        if (!preserveSelection) {
            sessionStorage.removeItem("selectedResumeId");
            sessionStorage.removeItem("selectedJobId");
        }

        if (!resumes.length || !jobs.length) {
            showMatchMessage(
                "info",
                "开始匹配前，至少需要一份简历和一个岗位。"
            );
        }
    } catch (error) {
        showMatchMessage(
            "error",
            `选项读取失败：${error.message}`
        );
    }
}

async function loadMatchHistory() {
    matchHistoryPagination.hidden = true;
    matchHistoryList.innerHTML = `
        <div class="loading-state">
            正在读取分析记录……
        </div>
    `;

    try {
        const data = await requestJson("/api/job-matches");
        const matches = extractList(data);

        matchesById = new Map(
            matches.map((match) => [
                String(match.id),
                match,
            ])
        );

        if (!matches.length) {
            matchHistoryState.matches = [];
            matchHistoryState.page = 1;
            matchHistoryList.innerHTML = `
                <div class="list-empty">
                    暂无匹配记录，请先创建一次 AI 分析。
                </div>
            `;
            renderMatchHistoryPagination(1);
            return;
        }

        matchHistoryState.matches = matches;
        renderMatchHistoryPage(matchHistoryState.page);
    } catch (error) {
        matchHistoryPagination.hidden = true;
        matchHistoryList.innerHTML = `
            <div class="list-error">
                分析记录读取失败：
                ${escapeHtml(error.message)}
            </div>
        `;
    }
}

async function analyzeMatch(event) {
    event.preventDefault();
    clearMatchMessage();

    const resumeId = Number(matchResumeSelect.value);
    const jobId = Number(matchJobSelect.value);

    if (!resumeId || !jobId) {
        showMatchMessage(
            "error",
            "请选择需要分析的简历和岗位。"
        );
        return;
    }

    matchSubmitButton.disabled = true;
    matchSubmitButton.textContent = "AI 正在分析……";

    showMatchMessage(
        "info",
        "模型正在对比简历与岗位要求，请稍候。"
    );

    try {
        const match = await requestJson(
            "/api/job-matches/analyze",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    resume_id: resumeId,
                    job_id: jobId,
                }),
            }
        );

        renderMatchResult(match);

        showMatchMessage(
            "success",
            `分析完成，当前匹配分为 ${match.score} 分。`
        );

        matchHistoryState.page = 1;
        await loadMatchHistory();
    } catch (error) {
        showMatchMessage(
            "error",
            `分析失败：${error.message}`
        );
    } finally {
        matchSubmitButton.disabled = false;
        matchSubmitButton.textContent = "✦ 开始 AI 匹配";
    }
}

async function refreshMatchHistoryWithCatalog() {
    await loadSelectors({preserveSelection: true});
    await loadMatchHistory();
}

function setMatchHistorySort(sortMode) {
    const nextSort = sortMode === "score" ? "score" : "latest";
    matchHistoryState.sort = nextSort;
    matchSortButtons.forEach((button) => {
        const isActive = button.dataset.matchSort === nextSort;
        button.classList.toggle("is-active", isActive);
        button.setAttribute("aria-pressed", String(isActive));
    });
    if (matchHistoryState.matches.length) {
        renderMatchHistoryPage(1);
    }
}

matchForm.addEventListener("submit", analyzeMatch);

reloadMatchesButton.addEventListener(
    "click",
    refreshMatchHistoryWithCatalog
);

matchSortButtons.forEach((button) => {
    button.addEventListener("click", () => {
        setMatchHistorySort(button.dataset.matchSort);
    });
});

matchHistoryPagination.addEventListener(
    "click",
    (event) => {
        const button = event.target.closest(
            "[data-match-history-page]"
        );

        if (!button || button.disabled) {
            return;
        }

        const requestedPage = Number(
            button.dataset.matchHistoryPage
        );

        if (
            !Number.isInteger(requestedPage)
            || requestedPage < 1
        ) {
            return;
        }

        renderMatchHistoryPage(requestedPage);

        document
            .querySelector(".match-history-panel")
            ?.scrollIntoView({
                behavior: "smooth",
                block: "start",
            });
    }
);

matchHistoryList.addEventListener("click", async (event) => {
    const deleteButton = event.target.closest(".delete-match");

    if (deleteButton) {
        const matchId = deleteButton.dataset.matchId;
        const match = matchesById.get(matchId);

        if (
            !match ||
            !window.confirm(
                "确定删除这条历史分析吗？此操作不可撤销。"
            )
        ) {
            return;
        }

        deleteButton.disabled = true;
        deleteButton.textContent = "删除中……";

        try {
            await requestJson(`/api/job-matches/${matchId}`, {
                method: "DELETE",
            });
            showMatchMessage("success", "历史分析已删除。");

            if (String(currentMatchId) === matchId) {
                currentMatchId = null;
                currentTailoredResume = null;
                tailoredResumeSection.hidden = true;
                tailoredResumeSection.innerHTML = "";
                matchResultSection.innerHTML = `
                    <article class="match-placeholder">
                        <div class="empty-icon">✦</div>
                        <div>
                            <h2>分析结果已删除</h2>
                            <p>可以重新选择简历和岗位创建匹配分析。</p>
                        </div>
                    </article>
                `;
            }

            await loadMatchHistory();
        } catch (error) {
            showMatchMessage(
                "error",
                `删除失败：${error.message}`
            );
            deleteButton.disabled = false;
            deleteButton.textContent = "删除";
        }
        return;
    }

    const button = event.target.closest(".view-match");

    if (!button) {
        return;
    }

    const match = matchesById.get(
        button.dataset.matchId
    );

    if (!match) {
        return;
    }

    renderMatchResult(match);

    matchResultSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
});

function openApplicationLedgerPrefill(
    resumeId,
    jobId,
    applicationUrl = ""
) {
    const params = new URLSearchParams({
        resume_id: String(resumeId),
        job_id: String(jobId),
    });
    if (applicationUrl) {
        params.set("application_url", applicationUrl);
    }
    window.location.href = "/ui/applications?" + params.toString();
}

function activateMatchTab(tabName, {updateUrl = true, refresh = true} = {}) {
    const target = tabName === "assistant" ? "assistant" : "library";
    matchTabButtons.forEach((button) => {
        const isActive = button.dataset.matchTab === target;
        button.classList.toggle("is-active", isActive);
        button.setAttribute("aria-selected", String(isActive));
    });
    Object.entries(matchTabPanels).forEach(([key, panel]) => {
        if (panel) {
            panel.hidden = key !== target;
        }
    });
    if (updateUrl && window.history?.replaceState) {
        const nextUrl = new URL(window.location.href);
        if (target === "assistant") {
            nextUrl.searchParams.set("tab", "assistant");
        } else {
            nextUrl.searchParams.delete("tab");
        }
        window.history.replaceState({}, "", nextUrl.toString());
    }
    if (!refresh) {
        return;
    }
    if (target === "library") {
        refreshMatchHistoryWithCatalog();
    } else if (typeof window.refreshBrowserAssistantPanel === "function") {
        window.refreshBrowserAssistantPanel();
    }
}

function initialMatchTab() {
    const params = new URLSearchParams(window.location.search);
    if (
        params.get("tab") === "assistant"
        || window.location.hash === "#assistant"
    ) {
        return "assistant";
    }
    return "library";
}

matchTabButtons.forEach((button) => {
    button.addEventListener("click", () => {
        activateMatchTab(button.dataset.matchTab);
    });
});

async function initializeMatchPage() {
    activateMatchTab(initialMatchTab(), {
        updateUrl: false,
        refresh: false,
    });
    await loadSelectors();
    await loadMatchHistory();
}

matchResultSection.addEventListener(
    "click",
    async (event) => {
        const copyButton = event.target.closest(
            ".copy-job-link"
        );

        if (copyButton) {
            const match = matchesById.get(
                copyButton.dataset.matchId
            );
            const sourceUrl = match
                ? getJobSourceUrl(match)
                : "";

            if (!sourceUrl) {
                showMatchMessage(
                    "error",
                    "这条历史记录没有保存岗位链接。"
                );
                return;
            }

            const originalText = copyButton.textContent;
            copyButton.disabled = true;

            try {
                await copyTextToClipboard(sourceUrl);
                copyButton.textContent = "已复制";
                window.setTimeout(() => {
                    copyButton.textContent = originalText;
                }, 1600);
            } catch (error) {
                copyButton.textContent = "复制失败";
                showMatchMessage(
                    "error",
                    `岗位链接复制失败：${error.message}`
                );
                window.setTimeout(() => {
                    copyButton.textContent = originalText;
                }, 1600);
            } finally {
                copyButton.disabled = !sourceUrl;
            }
            return;
        }

        const recordButton = event.target.closest(
            ".record-match-application"
        );

        if (recordButton) {
            const resumeId = Number(recordButton.dataset.resumeId);
            const jobId = Number(recordButton.dataset.jobId);
            const applicationUrl = String(
                recordButton.dataset.applicationUrl || ""
            ).trim();

            if (!resumeId || !jobId) {
                showMatchMessage(
                    "error",
                    "无法读取当前匹配记录对应的简历或岗位。"
                );
                return;
            }

            openApplicationLedgerPrefill(
                resumeId,
                jobId,
                applicationUrl
            );
            return;
        }

        const button = event.target.closest(
            ".tailor-resume-button"
        );

        if (!button) {
            return;
        }

        const matchId = Number(button.dataset.matchId);
        const resumeId = Number(button.dataset.resumeId);
        const jobId = Number(button.dataset.jobId);

        if (!matchId || !resumeId || !jobId) {
            showMatchMessage(
                "error",
                "无法读取当前匹配记录，请刷新页面后重试。"
            );
            return;
        }

        const originalText = button.textContent;

        button.disabled = true;
        button.textContent = "AI 正在定制……";

        const progressStartedAt = Date.now();
        let progressTimer = null;

        currentTailoredResume = null;
        tailoredResumeSection.hidden = false;
        tailoredResumeSection.innerHTML = `
            <article class="tailored-loading-card">
                <div class="tailored-loading-icon">✦</div>

                <div class="tailored-loading-content">
                    <h2>AI 正在生成岗位定制简历</h2>

                    <p class="tailored-loading-status">
                        正在整理简历与岗位数据……
                    </p>

                    <div
                        class="tailored-progress-track"
                        role="progressbar"
                        aria-label="AI 定制简历处理中"
                    >
                        <span></span>
                    </div>

                    <div class="tailored-loading-meta">
                        <span>请保持当前页面开启</span>

                        <span class="tailored-elapsed-time">
                            已等待 0 秒
                        </span>
                    </div>
                </div>
            </article>
        `;

        tailoredResumeSection.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });

        const loadingMessages = [
            "正在整理简历与岗位数据……",
            "大模型正在生成定制内容……",
            "正在等待模型完成较长内容输出……",
            "仍在处理中，请保持页面开启……",
        ];

        progressTimer = window.setInterval(() => {
            const elapsedSeconds = Math.floor(
                (Date.now() - progressStartedAt) / 1000
            );

            const messageIndex = Math.min(
                Math.floor(elapsedSeconds / 12),
                loadingMessages.length - 1
            );

            const statusElement =
                tailoredResumeSection.querySelector(
                    ".tailored-loading-status"
                );

            const elapsedElement =
                tailoredResumeSection.querySelector(
                    ".tailored-elapsed-time"
                );

            if (statusElement) {
                statusElement.textContent =
                    loadingMessages[messageIndex];
            }

            if (elapsedElement) {
                elapsedElement.textContent =
                    `已等待 ${elapsedSeconds} 秒`;
            }
        }, 1000);

        try {
            const result = await requestJson(
                "/api/resumes/tailor",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        resume_id: resumeId,
                        job_id: jobId,
                        job_match_id: matchId,
                    }),
                }
            );

            renderTailoredResumePreview(result);

        } catch (error) {
            tailoredResumeSection.innerHTML = `
                <article class="tailored-error-card">
                    <h2>定制简历生成失败</h2>
                    <p>${escapeHtml(error.message)}</p>
                </article>
            `;
        } finally {
            if (progressTimer !== null) {
                window.clearInterval(progressTimer);
            }

            button.disabled = false;
            button.textContent = originalText;
        }
    }
);

tailoredResumeSection.addEventListener(
    "click",
    async (event) => {
        const openButton = event.target.closest(
            ".open-saved-resume"
        );

        if (openButton) {
            sessionStorage.setItem(
                "selectedResumeId",
                openButton.dataset.resumeId
            );

            window.location.href = "/ui/resumes";
            return;
        }
        
        const applicationButton = event.target.closest(
            ".create-tailored-application"
        );

        if (applicationButton) {
            const resumeId = Number(
                applicationButton.dataset.resumeId
            );

            const jobId = Number(
                applicationButton.dataset.jobId
            );

            if (!resumeId || !jobId) {
                showMatchMessage(
                    "error",
                    "无法读取定制简历或岗位信息。"
                );
                return;
            }

            applicationButton.disabled = true;
            applicationButton.textContent =
                "正在打开投递记录……";
            openApplicationLedgerPrefill(resumeId, jobId);

            return;
        }
        const saveButton = event.target.closest(
            ".save-tailored-resume"
        );

        if (!saveButton) {
            return;
        }

        if (!currentTailoredResume?.tailored_resume) {
            showMatchMessage(
                "error",
                "没有可以保存的定制简历。"
            );
            return;
        }

        const originalText = saveButton.textContent;

        saveButton.disabled = true;
        saveButton.textContent = "正在保存……";

        try {
            const savedResume = await requestJson(
                "/api/resumes",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify(
                        currentTailoredResume.tailored_resume
                    ),
                }
            );

            const badge = tailoredResumeSection.querySelector(
                ".tailored-preview-badge"
            );

            if (badge) {
                badge.textContent = "已保存";
                badge.classList.add(
                    "tailored-preview-badge-saved"
                );
            }

            const actions = tailoredResumeSection.querySelector(
                ".tailored-actions"
            );

            if (actions) {
                actions.innerHTML = `
                    <div>
                        <strong>定制简历保存成功</strong>

                        <span>
                            新简历 ID：${savedResume.id}，
                            投递后可一键记入投递台账。
                        </span>
                    </div>

                    <div class="tailored-action-buttons">
                        <button
                            class="
                                button
                                button-secondary
                                open-saved-resume
                            "
                            type="button"
                            data-resume-id="${savedResume.id}"
                        >
                            前往简历管理
                        </button>

                        <button
                            class="
                                button
                                button-primary
                                create-tailored-application
                            "
                            type="button"
                            data-resume-id="${savedResume.id}"
                            data-job-id="${
                                currentTailoredResume.job_id
                            }"
                        >
                            记入投递台账
                        </button>
                    </div>
                `;
            }

            showMatchMessage(
                "success",
                `定制简历已保存为“${
                    savedResume.resume_name
                }”。`
            );

        } catch (error) {
            showMatchMessage(
                "error",
                `定制简历保存失败：${error.message}`
            );

            saveButton.disabled = false;
            saveButton.textContent = originalText;
        }
    }
);

initializeMatchPage();
