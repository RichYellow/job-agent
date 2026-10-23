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

const resumeImportCard = document.querySelector(
    ".resume-import-card"
);
const resumeFileInput = document.querySelector(
    "#resume-file-input"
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

async function loadResumes() {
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
            resumeList.innerHTML = `
                <div class="list-empty">
                    暂无简历，请在左侧创建第一份简历。
                </div>
            `;
            return;
        }

        resumeList.innerHTML = resumes
            .map(createResumeCard)
            .join("");
    } catch (error) {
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
    };

    if (isCreating) {
        payload.education =
            importedResumeDetails?.education ?? [];

        payload.work_experience =
            importedResumeDetails?.work_experience ?? [];

        payload.project_experience =
            importedResumeDetails?.project_experience ?? [];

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
            body: JSON.stringify(
                buildResumePayload(isCreating)
            ),
        });

        showResumeMessage(
            "success",
            isCreating
                ? `简历“${resume.resume_name}”创建成功。`
                : `简历“${resume.resume_name}”保存成功。`
        );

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

    resumeNameInput.focus();
});

reloadResumesButton.addEventListener(
    "click",
    loadResumes
);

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

loadResumes();