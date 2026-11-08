const resumeForm = document.querySelector("#resume-form");
const resumeFormTitle = document.querySelector(
    "#resume-form-title"
);
const resumeIdInput = document.querySelector("#resume-id");
const resumeNameInput = document.querySelector("#resume-name");
const resumeFullNameInput = document.querySelector(
    "#resume-full-name"
);
const resumePhoneInput = document.querySelector("#resume-phone");
const resumeEmailInput = document.querySelector("#resume-email");
const resumeLocationInput = document.querySelector(
    "#resume-location"
);
const resumeTargetPositionInput = document.querySelector(
    "#resume-target-position"
);
const resumeSkillsInput = document.querySelector("#resume-skills");
const resumeSummaryInput = document.querySelector(
    "#resume-summary"
);
const resumeIsDefaultInput = document.querySelector(
    "#resume-is-default"
);

const resumeFormMessage = document.querySelector(
    "#resume-form-message"
);
const resumeSubmitButton = document.querySelector(
    "#resume-submit"
);
const resetResumeFormButton = document.querySelector(
    "#reset-resume-form"
);
const createResumeButton = document.querySelector(
    "#create-resume-button"
);
const reloadResumesButton = document.querySelector(
    "#reload-resumes"
);
const resumeList = document.querySelector("#resume-list");
const resumePagination = document.querySelector(
    "#resume-pagination"
);

const educationList = document.getElementById(
    "education-list"
);
const educationCount = document.getElementById(
    "education-count"
);
const addEducationButton = document.getElementById(
    "add-education"
);

const workExperienceList = document.getElementById(
    "work-experience-list"
);
const workExperienceCount = document.getElementById(
    "work-experience-count"
);
const addWorkExperienceButton = document.getElementById(
    "add-work-experience"
);

const projectExperienceList = document.getElementById(
    "project-experience-list"
);

const projectExperienceCount = document.getElementById(
    "project-experience-count"
);

const addProjectExperienceButton = document.getElementById(
    "add-project-experience"
);

const resumeImportCard = document.querySelector(
    ".resume-import-card"
);
const resumeFileInput = document.querySelector(
    "#resume-file-input"
);
const resumeFileTrigger = document.querySelector(
    "#resume-file-trigger"
);
const resumeFileName = document.querySelector(
    "#resume-file-name"
);
const resumeImportMessage = document.querySelector(
    "#resume-import-message"
);
const resumeImportProgress = document.querySelector(
    "#resume-import-progress"
);
const resumeProgressTitle = document.querySelector(
    "#resume-progress-title"
);
const resumeProgressDescription = document.querySelector(
    "#resume-progress-description"
);
const resumeProgressTime = document.querySelector(
    "#resume-progress-time"
);
const resumeProgressBar = document.querySelector(
    "#resume-progress-bar"
);
const resumeProgressSteps = document.querySelectorAll(
    "[data-progress-step]"
);

let resumeProgressTimer = null;
let resumeProgressStartedAt = null;
let importedResumeDetails = null;

let resumesById = new Map();
const resumePageSize = 2;
const resumeState = {
    resumes: [],
    page: 1,
};

function nullableValue(value) {
    const normalized = value.trim();

    return normalized || null;
}

function parseSkills(value) {
    return value
        .split(/[,，]/)
        .map((skill) => skill.trim())
        .filter(Boolean);
}

function createEducationEditor(item, index) {
    return `
        <article
            class="experience-editor-card education-editor-card"
            data-education-index="${index}"
        >
            <div class="experience-editor-header">
                <div class="experience-editor-title">
                    <span class="experience-index">
                        ${index + 1}
                    </span>

                    教育经历
                </div>

                <button
                    class="remove-experience-button
                           remove-education"
                    type="button"
                    data-education-index="${index}"
                >
                    删除
                </button>
            </div>

            <div class="experience-fields">
                <label class="field">
                    <span>学校名称</span>

                    <input
                        type="text"
                        data-education-field="school"
                        value="${escapeHtml(item.school ?? "")}"
                        placeholder="例如：重庆理工大学"
                    >
                </label>

                <label class="field">
                    <span>专业</span>

                    <input
                        type="text"
                        data-education-field="major"
                        value="${escapeHtml(item.major ?? "")}"
                        placeholder="例如：数据科学与大数据技术"
                    >
                </label>

                <label class="field">
                    <span>学历</span>

                    <input
                        type="text"
                        data-education-field="degree"
                        value="${escapeHtml(item.degree ?? "")}"
                        placeholder="例如：本科"
                    >
                </label>

                <label class="field">
                    <span>开始时间</span>

                    <input
                        type="text"
                        data-education-field="start_date"
                        value="${escapeHtml(
                            item.start_date ?? ""
                        )}"
                        placeholder="例如：2021年9月"
                    >
                </label>

                <label class="field">
                    <span>结束时间</span>

                    <input
                        type="text"
                        data-education-field="end_date"
                        value="${escapeHtml(
                            item.end_date ?? ""
                        )}"
                        placeholder="例如：2025年6月"
                    >
                </label>

                <label class="field field-full">
                    <span>教育说明</span>

                    <textarea
                        data-education-field="description"
                        placeholder="GPA、专业排名、荣誉奖项等"
                    >${escapeHtml(
                        item.description ?? ""
                    )}</textarea>
                </label>
            </div>
        </article>
    `;
}

function renderEducationEditors(items = []) {
    const educationItems = Array.isArray(items)
        ? items
        : [];

    educationCount.textContent =
        `${educationItems.length} 项`;

    if (!educationItems.length) {
        educationList.innerHTML = `
            <div class="experience-empty">
                暂无教育经历，可以手动添加，
                也可以通过 AI 简历导入自动识别。
            </div>
        `;
        return;
    }

    educationList.innerHTML = educationItems
        .map(createEducationEditor)
        .join("");
}

function nullableEditorValue(value) {
    const normalized = value.trim();

    return normalized || null;
}

function collectEducationEntries() {
    const cards = educationList.querySelectorAll(
        ".education-editor-card"
    );

    return Array.from(cards)
        .map((card) => {
            const getValue = (fieldName) => {
                const input = card.querySelector(
                    `[data-education-field="${fieldName}"]`
                );

                return input?.value ?? "";
            };

            return {
                school: getValue("school").trim(),
                major: nullableEditorValue(
                    getValue("major")
                ),
                degree: nullableEditorValue(
                    getValue("degree")
                ),
                start_date: nullableEditorValue(
                    getValue("start_date")
                ),
                end_date: nullableEditorValue(
                    getValue("end_date")
                ),
                description: nullableEditorValue(
                    getValue("description")
                ),
            };
        })
        .filter((item) => {
            return (
                item.school ||
                item.major ||
                item.degree ||
                item.description
            );
        });
}

function createWorkExperienceEditor(item = {}, index = 0) {
    const card = document.createElement("article");
    card.className = "experience-editor-card";

    card.innerHTML = `
        <div class="experience-editor-header">
            <strong class="experience-editor-title">
                工作经历 ${index + 1}
            </strong>

            <button
                type="button"
                class="remove-experience-button"
                data-action="remove-work-experience"
            >
                删除
            </button>
        </div>

        <div class="experience-fields">
            <label>
                公司
                <input
                    type="text"
                    data-field="company"
                    value="${escapeHtml(item.company ?? "")}"
                    placeholder="例如：某人工智能科技公司"
                >
            </label>

            <label>
                职位
                <input
                    type="text"
                    data-field="position"
                    value="${escapeHtml(item.position ?? "")}"
                    placeholder="例如：Python 开发工程师"
                >
            </label>

            <label>
                开始时间
                <input
                    type="text"
                    data-field="start_date"
                    value="${escapeHtml(item.start_date ?? "")}"
                    placeholder="例如：2024年7月"
                >
            </label>

            <label>
                结束时间
                <input
                    type="text"
                    data-field="end_date"
                    value="${escapeHtml(item.end_date ?? "")}"
                    placeholder="例如：至今"
                >
            </label>

            <label class="field-full">
                工作描述
                <textarea
                    data-field="description"
                    rows="3"
                    placeholder="介绍主要职责和工作内容"
                >${escapeHtml(item.description ?? "")}</textarea>
            </label>

            <label class="field-full">
                工作成果
                <textarea
                    data-field="achievements"
                    rows="3"
                    placeholder="每行填写一项成果"
                >${escapeHtml(
                    Array.isArray(item.achievements)
                        ? item.achievements.join("\n")
                        : ""
                )}</textarea>
            </label>
        </div>
    `;

    return card;
}


function renderWorkExperienceEditors(items = []) {
    workExperienceList.innerHTML = "";

    items.forEach((item, index) => {
        workExperienceList.appendChild(
            createWorkExperienceEditor(item, index)
        );
    });

    if (items.length === 0) {
        workExperienceList.innerHTML = `
            <p class="experience-empty">
                暂无工作经历，可以手动添加。
            </p>
        `;
    }

    workExperienceCount.textContent = `${items.length} 项`;
}


function collectWorkExperienceEntries() {
    const cards = workExperienceList.querySelectorAll(
        ".experience-editor-card"
    );

    return Array.from(cards)
        .map((card) => {
            const getValue = (field) => {
                const element = card.querySelector(
                    `[data-field="${field}"]`
                );

                return element?.value.trim() ?? "";
            };

            const achievements = getValue("achievements")
                .split(/\r?\n/)
                .map((value) => value.trim())
                .filter(Boolean);

            return {
                company: getValue("company"),
                position: getValue("position"),
                start_date: nullableEditorValue(
                    getValue("start_date")
                ),
                end_date: nullableEditorValue(
                    getValue("end_date")
                ),
                description: nullableEditorValue(
                    getValue("description")
                ),
                achievements,
            };
        })
        .filter((item) => item.company || item.position);
}

function createWorkExperienceEditor(item = {}, index = 0) {
    const card = document.createElement("article");
    card.className = "experience-editor-card";

    card.innerHTML = `
        <div class="experience-editor-header">
            <strong class="experience-editor-title">
                工作经历 ${index + 1}
            </strong>

            <button
                type="button"
                class="remove-experience-button"
                data-action="remove-work-experience"
            >
                删除
            </button>
        </div>

        <div class="experience-fields">
            <label>
                公司
                <input
                    type="text"
                    data-field="company"
                    value="${escapeHtml(item.company ?? "")}"
                    placeholder="例如：某人工智能科技公司"
                >
            </label>

            <label>
                职位
                <input
                    type="text"
                    data-field="position"
                    value="${escapeHtml(item.position ?? "")}"
                    placeholder="例如：Python 开发工程师"
                >
            </label>

            <label>
                开始时间
                <input
                    type="text"
                    data-field="start_date"
                    value="${escapeHtml(item.start_date ?? "")}"
                    placeholder="例如：2024年7月"
                >
            </label>

            <label>
                结束时间
                <input
                    type="text"
                    data-field="end_date"
                    value="${escapeHtml(item.end_date ?? "")}"
                    placeholder="例如：至今"
                >
            </label>

            <label class="field-full">
                工作描述
                <textarea
                    data-field="description"
                    rows="3"
                    placeholder="介绍主要职责和工作内容"
                >${escapeHtml(item.description ?? "")}</textarea>
            </label>

            <label class="field-full">
                工作成果
                <textarea
                    data-field="achievements"
                    rows="3"
                    placeholder="每行填写一项成果"
                >${escapeHtml(
                    Array.isArray(item.achievements)
                        ? item.achievements.join("\n")
                        : ""
                )}</textarea>
            </label>
        </div>
    `;

    return card;
}


function renderWorkExperienceEditors(items = []) {
    workExperienceList.innerHTML = "";

    items.forEach((item, index) => {
        workExperienceList.appendChild(
            createWorkExperienceEditor(item, index)
        );
    });

    if (items.length === 0) {
        workExperienceList.innerHTML = `
            <p class="experience-empty">
                暂无工作经历，可以手动添加。
            </p>
        `;
    }

    workExperienceCount.textContent = `${items.length} 项`;
}


function collectWorkExperienceEntries() {
    const cards = workExperienceList.querySelectorAll(
        ".experience-editor-card"
    );

    return Array.from(cards)
        .map((card) => {
            const getValue = (field) => {
                const element = card.querySelector(
                    `[data-field="${field}"]`
                );

                return element?.value.trim() ?? "";
            };

            const achievements = getValue("achievements")
                .split(/\r?\n/)
                .map((value) => value.trim())
                .filter(Boolean);

            return {
                company: getValue("company"),
                position: getValue("position"),
                start_date: nullableEditorValue(
                    getValue("start_date")
                ),
                end_date: nullableEditorValue(
                    getValue("end_date")
                ),
                description: nullableEditorValue(
                    getValue("description")
                ),
                achievements,
            };
        })
        .filter((item) => item.company || item.position);
}

function createProjectExperienceEditor(item = {}, index = 0) {
    const card = document.createElement("article");
    card.className = "experience-editor-card";

    card.innerHTML = `
        <div class="experience-editor-header">
            <strong class="experience-editor-title">
                项目经历 ${index + 1}
            </strong>

            <button
                type="button"
                class="remove-experience-button"
                data-action="remove-project-experience"
            >
                删除
            </button>
        </div>

        <div class="experience-fields">
            <label>
                项目名称
                <input
                    type="text"
                    data-field="name"
                    value="${escapeHtml(item.name ?? "")}"
                    placeholder="例如：JobPilot 智能求职 Agent"
                >
            </label>

            <label>
                担任角色
                <input
                    type="text"
                    data-field="role"
                    value="${escapeHtml(item.role ?? "")}"
                    placeholder="例如：后端开发工程师"
                >
            </label>

            <label>
                开始时间
                <input
                    type="text"
                    data-field="start_date"
                    value="${escapeHtml(item.start_date ?? "")}"
                    placeholder="例如：2026年10月"
                >
            </label>

            <label>
                结束时间
                <input
                    type="text"
                    data-field="end_date"
                    value="${escapeHtml(item.end_date ?? "")}"
                    placeholder="例如：至今"
                >
            </label>

            <label class="field-full">
                项目描述
                <textarea
                    data-field="description"
                    rows="3"
                    placeholder="介绍项目背景、功能和你的主要工作"
                >${escapeHtml(item.description ?? "")}</textarea>
            </label>

            <label class="field-full">
                使用技术
                <input
                    type="text"
                    data-field="technologies"
                    value="${escapeHtml(
                        Array.isArray(item.technologies)
                            ? item.technologies.join(", ")
                            : ""
                    )}"
                    placeholder="Python, FastAPI, SQLAlchemy, LLM"
                >
            </label>

            <label class="field-full">
                项目成果
                <textarea
                    data-field="achievements"
                    rows="3"
                    placeholder="每行填写一项成果"
                >${escapeHtml(
                    Array.isArray(item.achievements)
                        ? item.achievements.join("\n")
                        : ""
                )}</textarea>
            </label>
        </div>
    `;

    return card;
}


function renderProjectExperienceEditors(items = []) {
    projectExperienceList.innerHTML = "";

    items.forEach((item, index) => {
        projectExperienceList.appendChild(
            createProjectExperienceEditor(item, index)
        );
    });

    if (items.length === 0) {
        projectExperienceList.innerHTML = `
            <p class="experience-empty">
                暂无项目经历，可以手动添加。
            </p>
        `;
    }

    projectExperienceCount.textContent = `${items.length} 项`;
}


function collectProjectExperienceEntries() {
    const cards = projectExperienceList.querySelectorAll(
        ".experience-editor-card"
    );

    return Array.from(cards)
        .map((card) => {
            const getValue = (field) => {
                const element = card.querySelector(
                    `[data-field="${field}"]`
                );

                return element?.value.trim() ?? "";
            };

            const technologies = getValue("technologies")
                .split(/[,，]/)
                .map((value) => value.trim())
                .filter(Boolean);

            const achievements = getValue("achievements")
                .split(/\r?\n/)
                .map((value) => value.trim())
                .filter(Boolean);

            return {
                name: getValue("name"),
                role: nullableEditorValue(getValue("role")),
                start_date: nullableEditorValue(
                    getValue("start_date")
                ),
                end_date: nullableEditorValue(
                    getValue("end_date")
                ),
                description: nullableEditorValue(
                    getValue("description")
                ),
                technologies,
                achievements,
            };
        })
        .filter((item) => item.name);
}

function showResumeMessage(type, message) {
    resumeFormMessage.className = `form-message ${type}`;
    resumeFormMessage.textContent = message;
}

function clearResumeMessage() {
    resumeFormMessage.className = "form-message";
    resumeFormMessage.textContent = "";
}

function showResumeImportMessage(type, message) {
    resumeImportMessage.className =
        `form-message resume-import-message ${type}`;

    resumeImportMessage.textContent = message;
}

function clearResumeImportMessage() {
    resumeImportMessage.className =
        "form-message resume-import-message";

    resumeImportMessage.textContent = "";
}

function clearResumeProgressTimer() {
    if (resumeProgressTimer !== null) {
        window.clearInterval(resumeProgressTimer);
        resumeProgressTimer = null;
    }
}

function setProgressSteps(activeStep) {
    const stepNames = [
        "upload",
        "extract",
        "ai",
        "complete",
    ];

    const activeIndex = stepNames.indexOf(activeStep);

    resumeProgressSteps.forEach((element) => {
        const stepIndex = stepNames.indexOf(
            element.dataset.progressStep
        );

        element.classList.remove(
            "active",
            "completed",
            "error"
        );

        if (stepIndex < activeIndex) {
            element.classList.add("completed");
        }

        if (stepIndex === activeIndex) {
            element.classList.add("active");
        }
    });
}

function updateResumeProgress() {
    const elapsedSeconds = Math.floor(
        (Date.now() - resumeProgressStartedAt) / 1000
    );

    resumeProgressTime.textContent =
        `${elapsedSeconds} 秒`;

    if (elapsedSeconds < 2) {
        resumeProgressTitle.textContent =
            "正在上传简历";

        resumeProgressDescription.textContent =
            "正在将文件发送到本地服务……";

        resumeProgressBar.style.width = "12%";
        setProgressSteps("upload");
        return;
    }

    if (elapsedSeconds < 5) {
        resumeProgressTitle.textContent =
            "正在提取简历文本";

        resumeProgressDescription.textContent =
            "正在读取 PDF 或 DOCX 中的文字内容……";

        resumeProgressBar.style.width = "28%";
        setProgressSteps("extract");
        return;
    }

    const estimatedProgress = Math.min(
        90,
        38 + (elapsedSeconds - 5) * 0.45
    );

    resumeProgressTitle.textContent =
        "AI 正在分析简历";

    resumeProgressDescription.textContent =
        "正在识别个人信息、技能和经历，请耐心等待……";

    resumeProgressBar.style.width =
        `${estimatedProgress}%`;

    setProgressSteps("ai");
}

function startResumeProgress() {
    clearResumeProgressTimer();

    resumeProgressStartedAt = Date.now();
    resumeImportProgress.hidden = false;

    resumeProgressBar.style.width = "5%";
    resumeProgressBar.classList.add("processing");

    updateResumeProgress();

    resumeProgressTimer = window.setInterval(
        updateResumeProgress,
        1000
    );
}

function completeResumeProgress() {
    clearResumeProgressTimer();

    const elapsedSeconds = Math.floor(
        (Date.now() - resumeProgressStartedAt) / 1000
    );

    resumeProgressTitle.textContent = "简历解析完成";
    resumeProgressDescription.textContent =
        "解析结果已填入下方表单，请检查后保存。";

    resumeProgressTime.textContent =
        `${elapsedSeconds} 秒`;

    resumeProgressBar.style.width = "100%";
    resumeProgressBar.classList.remove("processing");

    resumeProgressSteps.forEach((element) => {
        element.classList.remove("active", "error");
        element.classList.add("completed");
    });
}

function failResumeProgress(message) {
    clearResumeProgressTimer();

    resumeProgressTitle.textContent = "简历解析失败";
    resumeProgressDescription.textContent = message;

    resumeProgressBar.classList.remove("processing");

    const activeStep = document.querySelector(
        ".progress-step.active"
    );

    if (activeStep) {
        activeStep.classList.remove("active");
        activeStep.classList.add("error");
    }
}

function resetResumeFileState() {
    clearResumeProgressTimer();

    importedResumeDetails = null;
    resumeFileInput.value = "";
    resumeFileInput.disabled = false;

    resumeFileName.textContent =
        "支持 PDF、DOCX，最大 10 MB";

    resumeImportCard.classList.remove(
        "dragging",
        "parsing"
    );

    resumeImportProgress.hidden = true;
    resumeProgressBar.style.width = "0";
    resumeProgressBar.classList.remove("processing");

    resumeProgressSteps.forEach((element) => {
        element.classList.remove(
            "active",
            "completed",
            "error"
        );
    });
}

function resetResumeForm() {
    resumeForm.reset();
    resumeIdInput.value = "";

    resumeFormTitle.textContent = "新建简历";
    resumeSubmitButton.textContent = "保存简历";

    clearResumeMessage();
    clearResumeImportMessage();
    resetResumeFileState();
    renderEducationEditors([]);
    renderWorkExperienceEditors([]);
    renderProjectExperienceEditors([]);
}

function fillResumeForm(resume) {
    importedResumeDetails = null;
    
    resumeIdInput.value = resume.id;
    resumeNameInput.value = resume.resume_name ?? "";
    resumeFullNameInput.value = resume.full_name ?? "";
    resumePhoneInput.value = resume.phone ?? "";
    resumeEmailInput.value = resume.email ?? "";
    resumeLocationInput.value = resume.location ?? "";
    resumeTargetPositionInput.value =
        resume.target_position ?? "";
    resumeSummaryInput.value = resume.summary ?? "";

    resumeSkillsInput.value = Array.isArray(resume.skills)
        ? resume.skills.join(", ")
        : "";

    resumeIsDefaultInput.checked = Boolean(
        resume.is_default
    );

    renderEducationEditors(
        resume.education ?? []
    );

    renderWorkExperienceEditors(
        resume.work_experience ?? []
    );

    renderProjectExperienceEditors(
        resume.project_experience ?? []
    );

    resumeFormTitle.textContent = "编辑简历";
    resumeSubmitButton.textContent = "保存修改";

    clearResumeMessage();

    window.scrollTo({
        top: 0,
        behavior: "smooth",
    });
}

function createResumeCard(resume) {
    const skills = Array.isArray(resume.skills)
        ? resume.skills.slice(0, 6)
        : [];

    const skillsHtml = skills.length
        ? skills
            .map(
                (skill) => `
                    <span class="skill-tag">
                        ${escapeHtml(skill)}
                    </span>
                `
            )
            .join("")
        : `
            <span class="skill-tag">
                暂无技能标签
            </span>
        `;

    const defaultBadge = resume.is_default
        ? `<span class="default-badge">默认简历</span>`
        : "";

    const defaultButton = resume.is_default
        ? ""
        : `
            <button
                class="resume-action resume-action-default
                       set-default-resume"
                type="button"
                data-resume-id="${resume.id}"
            >
                设为默认
            </button>
        `;

    return `
        <article
            class="resume-card
                   ${resume.is_default ? "is-default" : ""}"
        >
            <div class="resume-card-header">
                <div>
                    <h4>
                        ${escapeHtml(resume.resume_name)}
                    </h4>

                    <p class="resume-person">
                        ${escapeHtml(resume.full_name)}
                    </p>
                </div>

                ${defaultBadge}
            </div>

            <p class="resume-target">
                ${escapeHtml(
                    resume.target_position ?? "暂未填写目标岗位"
                )}
            </p>

            <p class="resume-summary">
                ${escapeHtml(
                    resume.summary ?? "暂未填写个人简介"
                )}
            </p>

            <div class="skill-list">
                ${skillsHtml}
            </div>

            <div class="resume-contact">
                <span>
                    📍 ${escapeHtml(
                        resume.location ?? "未填写城市"
                    )}
                </span>

                <span>
                    ✉ ${escapeHtml(
                        resume.email ?? "未填写邮箱"
                    )}
                </span>

                <span>
                    ☎ ${escapeHtml(
                        resume.phone ?? "未填写电话"
                    )}
                </span>
            </div>

            <div class="resume-card-footer">
                <span class="resume-updated-time">
                    更新于 ${escapeHtml(
                        formatDate(resume.updated_at)
                    )}
                </span>

                <div class="resume-actions">
                    ${defaultButton}

                    <a
                        class="resume-action resume-action-export"
                        href="/api/resumes/${resume.id}/pdf"
                        download
                    >
                        导出 PDF
                    </a>

                    <button
                        class="resume-action
                               resume-action-edit
                               edit-resume"
                        type="button"
                        data-resume-id="${resume.id}"
                    >
                        编辑
                    </button>

                    <button
                        class="resume-action
                            resume-action-download
                            download-resume-pdf"
                        type="button"
                        data-resume-id="${resume.id}"
                    >
                        导出 PDF
                    </button>

                    <button
                        class="resume-action
                               resume-action-match
                               match-resume"
                        type="button"
                        data-resume-id="${resume.id}"
                    >
                        智能匹配
                    </button>

                    <button
                        class="resume-action
                               resume-action-delete
                               delete-resume"
                        type="button"
                        data-resume-id="${resume.id}"
                    >
                        删除
                    </button>
                </div>
            </div>
        </article>
    `;
}

function renderResumePagination(totalPages) {
    const total = resumeState.resumes.length;

    if (!total) {
        resumePagination.hidden = true;
        resumePagination.innerHTML = "";
        return;
    }

    const page = resumeState.page;

    resumePagination.hidden = false;
    resumePagination.innerHTML = `
        <button
            class="button button-secondary"
            type="button"
            data-resume-page="${page - 1}"
            ${page <= 1 ? "disabled" : ""}
        >
            上一页
        </button>

        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条 ·
            每页 ${resumePageSize} 条
        </span>

        <button
            class="button button-secondary"
            type="button"
            data-resume-page="${page + 1}"
            ${page >= totalPages ? "disabled" : ""}
        >
            下一页
        </button>
    `;
}

function renderResumePage(page = resumeState.page) {
    const total = resumeState.resumes.length;
    const totalPages = Math.max(
        1,
        Math.ceil(total / resumePageSize)
    );

    resumeState.page = Math.min(
        Math.max(1, page),
        totalPages
    );

    const startIndex =
        (resumeState.page - 1) * resumePageSize;
    const pageItems = resumeState.resumes.slice(
        startIndex,
        startIndex + resumePageSize
    );

    resumeList.innerHTML = pageItems
        .map(createResumeCard)
        .join("");

    renderResumePagination(totalPages);
}

async function loadResumes() {
    resumePagination.hidden = true;
    resumeList.innerHTML = `
        <div class="loading-state">
            正在读取简历……
        </div>
    `;

    try {
        const data = await requestJson("/api/resumes");
        const resumes = extractList(data);

        resumesById = new Map(
            resumes.map((resume) => [
                String(resume.id),
                resume,
            ])
        );

        if (!resumes.length) {
            resumeState.resumes = [];
            resumeState.page = 1;
            resumeList.innerHTML = `
                <div class="list-empty">
                    暂无简历，请在左侧创建第一份简历。
                </div>
            `;
            renderResumePagination(1);
            return;
        }

        resumeState.resumes = resumes;
        renderResumePage(resumeState.page);
    } catch (error) {
        resumePagination.hidden = true;
        resumeList.innerHTML = `
            <div class="list-error">
                简历读取失败：
                ${escapeHtml(error.message)}
            </div>
        `;
    }
}

function buildResumePayload(isCreating) {
    const payload = {
        resume_name: resumeNameInput.value.trim(),
        full_name: resumeFullNameInput.value.trim(),
        phone: nullableValue(resumePhoneInput.value),
        email: nullableValue(resumeEmailInput.value),
        location: nullableValue(resumeLocationInput.value),
        target_position: nullableValue(
            resumeTargetPositionInput.value
        ),
        summary: nullableValue(resumeSummaryInput.value),
        skills: parseSkills(resumeSkillsInput.value),
        is_default: resumeIsDefaultInput.checked,

        education: collectEducationEntries(),

        work_experience:
            collectWorkExperienceEntries(),

        project_experience:
            collectProjectExperienceEntries(),
    };

    if (isCreating) {
        payload.raw_text =
            importedResumeDetails?.raw_text ?? null;
    }

    return payload;
}

async function saveResume(event) {
    event.preventDefault();
    clearResumeMessage();

    const resumeId = resumeIdInput.value;
    const isCreating = !resumeId;
    const resumeName = resumeNameInput.value.trim();
    const fullName = resumeFullNameInput.value.trim();
    const email = resumeEmailInput.value.trim();

    if (!resumeName || !fullName) {
        showResumeMessage(
            "error",
            "请填写简历名称和姓名后再保存。"
        );
        return;
    }

    if (email && !resumeEmailInput.validity.valid) {
        showResumeMessage(
            "error",
            "请输入有效的电子邮箱地址。"
        );
        return;
    }

    const payload = buildResumePayload(isCreating);

    resumeSubmitButton.disabled = true;
    resumeSubmitButton.textContent = isCreating
        ? "正在创建……"
        : "正在保存……";

    try {
        const endpoint = isCreating
            ? "/api/resumes"
            : `/api/resumes/${resumeId}`;

        const method = isCreating ? "POST" : "PATCH";

        const resume = await requestJson(endpoint, {
            method,
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify(payload),
        });

        showResumeMessage(
            "success",
            isCreating
                ? `简历“${resume.resume_name}”创建成功。`
                : `简历“${resume.resume_name}”保存成功。`
        );

        if (isCreating) {
            resumeState.page = 1;
        }

        await loadResumes();

        if (isCreating) {
            resetResumeForm();

            showResumeMessage(
                "success",
                `简历“${resume.resume_name}”创建成功。`
            );
        } else {
            fillResumeForm(resume);

            showResumeMessage(
                "success",
                `简历“${resume.resume_name}”保存成功。`
            );
        }
    } catch (error) {
        showResumeMessage(
            "error",
            `保存失败：${error.message}`
        );
    } finally {
        resumeSubmitButton.disabled = false;
        resumeSubmitButton.textContent =
            resumeIdInput.value
                ? "保存修改"
                : "保存简历";
    }
}

async function setDefaultResume(resumeId) {
    try {
        await requestJson(`/api/resumes/${resumeId}`, {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                is_default: true,
            }),
        });

        await loadResumes();
    } catch (error) {
        window.alert(
            `设置默认简历失败：${error.message}`
        );
    }
}

function getPdfDownloadFilename(
    response,
    resume
) {
    const disposition = response.headers.get(
        "Content-Disposition"
    ) ?? "";

    const utf8Match = disposition.match(
        /filename\*=UTF-8''([^;]+)/i
    );

    if (utf8Match) {
        try {
            return decodeURIComponent(
                utf8Match[1].trim()
            );
        } catch {
            // 文件名解析失败时使用下面的默认名称
        }
    }

    return `${
        resume?.resume_name || "JobPilot简历"
    }-智能重点版.pdf`;
}

async function downloadResumePdf(
    resumeId,
    button
) {
    const resume = resumesById.get(
        String(resumeId)
    );

    if (!resume) {
        window.alert("没有找到需要导出的简历");
        return;
    }

    const originalText = button.textContent;

    button.disabled = true;
    button.textContent = "生成中…";

    try {
        const response = await fetch(
            `/api/resumes/${encodeURIComponent(
                resumeId
            )}/highlighted-pdf`
        );

        if (!response.ok) {
            let errorMessage = (
                `生成 PDF 失败（${response.status}）`
            );

            try {
                const errorData = await response.json();

                if (errorData.detail) {
                    errorMessage = errorData.detail;
                }
            } catch {
                // 后端没有返回 JSON 时保留默认错误信息
            }

            throw new Error(errorMessage);
        }

        const pdfBlob = await response.blob();

        if (!pdfBlob.size) {
            throw new Error(
                "后端返回的 PDF 文件为空"
            );
        }

        const filename = getPdfDownloadFilename(
            response,
            resume
        );

        const downloadUrl = URL.createObjectURL(
            pdfBlob
        );

        const downloadLink = document.createElement(
            "a"
        );

        downloadLink.href = downloadUrl;
        downloadLink.download = filename;
        downloadLink.style.display = "none";

        document.body.appendChild(downloadLink);
        downloadLink.click();
        downloadLink.remove();

        window.setTimeout(() => {
            URL.revokeObjectURL(downloadUrl);
        }, 1000);

    } catch (error) {
        window.alert(
            `导出简历失败：${error.message}`
        );
    } finally {
        button.disabled = false;
        button.textContent = originalText;
    }
}

async function deleteResume(resumeId) {
    const resume = resumesById.get(String(resumeId));

    if (!resume) {
        return;
    }

    const confirmed = window.confirm(
        `确定删除简历“${resume.resume_name}”吗？`
    );

    if (!confirmed) {
        return;
    }

    try {
        await requestJson(`/api/resumes/${resumeId}`, {
            method: "DELETE",
        });

        if (resumeIdInput.value === String(resumeId)) {
            resetResumeForm();
        }

        await loadResumes();
    } catch (error) {
        window.alert(
            `删除简历失败：${error.message}`
        );
    }
}

function validateResumeFile(file) {
    const allowedExtensions = [".pdf", ".docx"];
    const filename = file.name.toLowerCase();

    const hasAllowedExtension = allowedExtensions.some(
        (extension) => filename.endsWith(extension)
    );

    if (!hasAllowedExtension) {
        throw new Error(
            "仅支持 PDF 和 DOCX 格式的简历"
        );
    }

    const maximumSize = 10 * 1024 * 1024;

    if (file.size > maximumSize) {
        throw new Error(
            "简历文件不能超过 10 MB"
        );
    }

    if (file.size === 0) {
        throw new Error(
            "选择的简历文件为空"
        );
    }
}

function applyImportedResume(resume) {
    resetResumeForm();

    importedResumeDetails = {
        education: Array.isArray(resume.education)
            ? resume.education
            : [],
        work_experience: Array.isArray(
            resume.work_experience
        )
            ? resume.work_experience
            : [],
        project_experience: Array.isArray(
            resume.project_experience
        )
            ? resume.project_experience
            : [],
        raw_text: resume.raw_text ?? null,
    };

    resumeNameInput.value = resume.resume_name ?? "";
    resumeFullNameInput.value = resume.full_name ?? "";
    resumePhoneInput.value = resume.phone ?? "";
    resumeEmailInput.value = resume.email ?? "";
    resumeLocationInput.value = resume.location ?? "";

    resumeTargetPositionInput.value =
        resume.target_position ?? "";

    resumeSummaryInput.value = resume.summary ?? "";

    resumeSkillsInput.value = Array.isArray(
        resume.skills
    )
        ? resume.skills.join(", ")
        : "";

    resumeIsDefaultInput.checked = Boolean(
        resume.is_default
    );

    renderEducationEditors(
        resume.education ?? []
    );

    renderWorkExperienceEditors(
        resume.work_experience ?? []
    );

    renderProjectExperienceEditors(
        resume.project_experience ?? []
    );

    resumeFormTitle.textContent = "确认 AI 解析结果";
    resumeSubmitButton.textContent = "确认并保存简历";

    showResumeMessage(
        "success",
        "AI 解析完成，请检查并修改信息，确认无误后保存。"
    );

    resumeForm.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

async function importResumeFile(file) {
    clearResumeImportMessage();

    try {
        validateResumeFile(file);
    } catch (error) {
        showResumeImportMessage(
            "error",
            error.message
        );
        return;
    }

    resumeFileName.textContent = file.name;
    resumeFileInput.disabled = true;
    resumeImportCard.classList.add("parsing");

    showResumeImportMessage(
        "info",
        "简历解析任务已经开始，请耐心等待。"
    );

    startResumeProgress();

    const formData = new FormData();
    formData.append("file", file);

    try {
        const resume = await requestJson(
            "/api/resumes/import-file",
            {
                method: "POST",
                body: formData,
            }
        );

        completeResumeProgress();
        applyImportedResume(resume);

        showResumeImportMessage(
            "success",
            `“${file.name}”解析成功，结果已填入下方表单。`
        );
    } catch (error) {
        failResumeProgress(error.message);

        showResumeImportMessage(
            "error",
            `简历解析失败：${error.message}`
        );
    } finally {
        resumeFileInput.disabled = false;
        resumeImportCard.classList.remove("parsing");
    }
}

resumeFileInput.addEventListener("change", () => {
    const [file] = resumeFileInput.files;

    if (file) {
        importResumeFile(file);
    }
});

resumeFileTrigger.addEventListener("click", () => {
    if (typeof resumeFileInput.showPicker === "function") {
        resumeFileInput.showPicker();
        return;
    }

    resumeFileInput.click();
});

resumeImportCard.addEventListener("dragover", (event) => {
    event.preventDefault();
    resumeImportCard.classList.add("dragging");
});

resumeImportCard.addEventListener(
    "dragleave",
    (event) => {
        if (
            !resumeImportCard.contains(
                event.relatedTarget
            )
        ) {
            resumeImportCard.classList.remove(
                "dragging"
            );
        }
    }
);

resumeImportCard.addEventListener("drop", (event) => {
    event.preventDefault();

    resumeImportCard.classList.remove("dragging");

    const [file] = event.dataTransfer.files;

    if (file) {
        importResumeFile(file);
    }
});

resumeForm.addEventListener("submit", saveResume);

resetResumeFormButton.addEventListener(
    "click",
    resetResumeForm
);

createResumeButton.addEventListener("click", () => {
    resetResumeForm();

    window.scrollTo({
        top: 0,
        behavior: "smooth",
    });
});

reloadResumesButton.addEventListener(
    "click",
    loadResumes
);

resumePagination.addEventListener("click", (event) => {
    const button = event.target.closest(
        "[data-resume-page]"
    );

    if (!button || button.disabled) {
        return;
    }

    const requestedPage = Number(
        button.dataset.resumePage
    );

    if (
        !Number.isInteger(requestedPage)
        || requestedPage < 1
    ) {
        return;
    }

    renderResumePage(requestedPage);

    document
        .querySelector("#resume-list-panel")
        ?.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
});

resumeList.addEventListener("click", (event) => {
    const editButton = event.target.closest(".edit-resume");
    const defaultButton = event.target.closest(
        ".set-default-resume"
    );
    const deleteButton = event.target.closest(
        ".delete-resume"
    );
    const matchButton = event.target.closest(
        ".match-resume"
    );
    const downloadButton = event.target.closest(
    ".download-resume-pdf"
    );


    if (downloadButton) {
        downloadResumePdf(
            downloadButton.dataset.resumeId,
            downloadButton
        );

        return;
    }

    if (editButton) {
        const resume = resumesById.get(
            editButton.dataset.resumeId
        );

        if (resume) {
            fillResumeForm(resume);
        }

        return;
    }

    if (defaultButton) {
        setDefaultResume(
            defaultButton.dataset.resumeId
        );
        return;
    }

    if (deleteButton) {
        deleteResume(
            deleteButton.dataset.resumeId
        );
        return;
    }

    if (matchButton) {
        sessionStorage.setItem(
            "selectedResumeId",
            matchButton.dataset.resumeId
        );

        window.location.href = "/ui/matches";
    }
});

addEducationButton.addEventListener("click", () => {
    const educationItems = collectEducationEntries();

    educationItems.push({
        school: "",
        major: null,
        degree: null,
        start_date: null,
        end_date: null,
        description: null,
    });

    renderEducationEditors(educationItems);
});

educationList.addEventListener("click", (event) => {
    const removeButton = event.target.closest(
        ".remove-education"
    );

    if (!removeButton) {
        return;
    }

    const educationItems = collectEducationEntries();
    const index = Number(
        removeButton.dataset.educationIndex
    );

    educationItems.splice(index, 1);
    renderEducationEditors(educationItems);
});

addWorkExperienceButton.addEventListener("click", () => {
    const currentItems = collectWorkExperienceEntries();

    currentItems.push({
        company: "",
        position: "",
        start_date: null,
        end_date: null,
        description: null,
        achievements: [],
    });

    renderWorkExperienceEditors(currentItems);
});


workExperienceList.addEventListener("click", (event) => {
    const removeButton = event.target.closest(
        '[data-action="remove-work-experience"]'
    );

    if (!removeButton) {
        return;
    }

    const card = removeButton.closest(
        ".experience-editor-card"
    );

    card?.remove();

    const remainingItems = collectWorkExperienceEntries();
    renderWorkExperienceEditors(remainingItems);
});

addWorkExperienceButton.addEventListener("click", () => {
    const currentItems = collectWorkExperienceEntries();

    currentItems.push({
        company: "",
        position: "",
        start_date: null,
        end_date: null,
        description: null,
        achievements: [],
    });

    renderWorkExperienceEditors(currentItems);
});


workExperienceList.addEventListener("click", (event) => {
    const removeButton = event.target.closest(
        '[data-action="remove-work-experience"]'
    );

    if (!removeButton) {
        return;
    }

    const card = removeButton.closest(
        ".experience-editor-card"
    );

    card?.remove();

    const remainingItems = collectWorkExperienceEntries();
    renderWorkExperienceEditors(remainingItems);
});

addProjectExperienceButton.addEventListener("click", () => {
    const currentItems = collectProjectExperienceEntries();

    currentItems.push({
        name: "",
        role: null,
        start_date: null,
        end_date: null,
        description: null,
        technologies: [],
        achievements: [],
    });

    renderProjectExperienceEditors(currentItems);
});

projectExperienceList.addEventListener("click", (event) => {
    const removeButton = event.target.closest(
        '[data-action="remove-project-experience"]'
    );

    if (!removeButton) {
        return;
    }

    const card = removeButton.closest(
        ".experience-editor-card"
    );

    card?.remove();

    const remainingItems =
        collectProjectExperienceEntries();

    renderProjectExperienceEditors(remainingItems);
});

renderEducationEditors([]);
renderWorkExperienceEditors([]);
renderProjectExperienceEditors([]);
loadResumes();

