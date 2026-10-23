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
const matchHistoryList = document.querySelector(
    "#match-history-list"
);
const reloadMatchesButton = document.querySelector(
    "#reload-matches"
);

let resumesById = new Map();
let jobsById = new Map();
let matchesById = new Map();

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

function getResumeName(resumeId) {
    const resume = resumesById.get(String(resumeId));

    return resume?.resume_name ?? `简历 #${resumeId}`;
}

function getJobName(jobId) {
    const job = jobsById.get(String(jobId));

    if (!job) {
        return `岗位 #${jobId}`;
    }

    return `${job.title} · ${job.company}`;
}

function renderMatchResult(match) {
    const resumeName = getResumeName(match.resume_id);
    const jobName = getJobName(match.job_id);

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
            </footer>
        </article>
    `;
}

function createHistoryItem(match) {
    const resumeName = getResumeName(match.resume_id);
    const jobName = getJobName(match.job_id);

    return `
        <article class="match-history-item">
            <div class="history-score">
                ${escapeHtml(match.score)}
            </div>

            <div class="history-main">
                <strong>
                    ${escapeHtml(resumeName)}
                    ×
                    ${escapeHtml(jobName)}
                </strong>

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

            <button
                class="history-action view-match"
                type="button"
                data-match-id="${match.id}"
            >
                查看详情
            </button>
        </article>
    `;
}

async function loadSelectors() {
    matchResumeSelect.innerHTML = `
        <option value="">正在读取简历……</option>
    `;

    matchJobSelect.innerHTML = `
        <option value="">正在读取岗位……</option>
    `;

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

        const selectedResumeId = sessionStorage.getItem(
            "selectedResumeId"
        );
        const selectedJobId = sessionStorage.getItem(
            "selectedJobId"
        );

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

        sessionStorage.removeItem("selectedResumeId");
        sessionStorage.removeItem("selectedJobId");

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
            matchHistoryList.innerHTML = `
                <div class="list-empty">
                    暂无匹配记录，请先创建一次 AI 分析。
                </div>
            `;
            return;
        }

        matchHistoryList.innerHTML = matches
            .map(createHistoryItem)
            .join("");
    } catch (error) {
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

matchForm.addEventListener("submit", analyzeMatch);

reloadMatchesButton.addEventListener(
    "click",
    loadMatchHistory
);

matchHistoryList.addEventListener("click", (event) => {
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

async function initializeMatchPage() {
    await loadSelectors();
    await loadMatchHistory();
}

initializeMatchPage();