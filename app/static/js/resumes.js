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

function resetResumeForm() {
    resumeForm.reset();
    resumeIdInput.value = "";

    resumeFormTitle.textContent = "新建简历";
    resumeSubmitButton.textContent = "保存简历";

    clearResumeMessage();
}

function fillResumeForm(resume) {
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
        payload.education = [];
        payload.work_experience = [];
        payload.project_experience = [];
        payload.raw_text = null;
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
            resumeForm.reset();
            resumeIdInput.value = "";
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