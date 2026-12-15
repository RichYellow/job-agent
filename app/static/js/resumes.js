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

const resumePreviewModal = document.querySelector(
    "#resume-preview-modal"
);
const resumePreviewTitle = document.querySelector(
    "#resume-preview-title"
);
const resumePreviewSubtitle = document.querySelector(
    "#resume-preview-subtitle"
);
const resumePreviewTabs = document.querySelector(
    "#resume-preview-tabs"
);
const resumePreviewFrame = document.querySelector(
    "#resume-preview-frame"
);
const resumePreviewLoading = document.querySelector(
    "#resume-preview-loading"
);
const previewDownloadRawLink = document.querySelector(
    "#preview-download-raw"
);
const previewDownloadHighlightedButton = document.querySelector(
    "#preview-download-highlighted"
);
const previewSaveStatus = document.querySelector(
    "#preview-save-status"
);
const accentColorPresetsContainer = document.querySelector(
    "#accent-color-presets"
);
const customAccentPicker = document.querySelector(
    "#custom-accent-picker"
);
const accentColorHexLabel = document.querySelector(
    "#accent-color-hex"
);
const resetAccentColorButton = document.querySelector(
    "#reset-accent-color"
);
const accentContrastWarning = document.querySelector(
    "#accent-contrast-warning"
);
const accentContrastText = document.querySelector(
    "#accent-contrast-text"
);
const darkenAccentColorButton = document.querySelector(
    "#darken-accent-color"
);
const toggleResumePhotoInput = document.querySelector(
    "#toggle-resume-photo"
);
const workbenchPhotoThumb = document.querySelector(
    "#workbench-photo-thumb"
);
const resumePhotoInput = document.querySelector(
    "#resume-photo-input"
);
const uploadResumePhotoButton = document.querySelector(
    "#upload-resume-photo"
);
const removeResumePhotoButton = document.querySelector(
    "#remove-resume-photo"
);
const photoShapeButtons = document.querySelectorAll(
    ".photo-shape-btn"
);
const sectionOrderList = document.querySelector(
    "#section-order-list"
);
const resetSectionOrderButton = document.querySelector(
    "#reset-section-order"
);

const RESUME_TEMPLATE_OPTIONS = [
    {
        id: "professional",
        label: "经典专业",
        description: "居中抬头 · 单栏高密度 · Jake's Resume 风格",
        defaultAccent: "#1b365d",
    },
    {
        id: "modern",
        label: "现代商务",
        description: "左对齐微图标 · 藏青竖条标题 · 超级简历现代风",
        defaultAccent: "#1d4e68",
    },
    {
        id: "minimal",
        label: "极简网格",
        description: "纯黑白留白 · 瑞士左栏标题网格 · RenderCV 极简风",
        defaultAccent: "#111111",
    },
];

const ACCENT_COLOR_PRESETS = [
    { hex: "#1b365d", name: "墨蓝" },
    { hex: "#1d4e68", name: "藏青" },
    { hex: "#1f513f", name: "松柏绿" },
    { hex: "#6b2737", name: "绛红" },
    { hex: "#374151", name: "岩灰" },
    { hex: "#111827", name: "极简黑" },
];

const RESUME_SECTION_META = {
    work_experience: { label: "工作经历" },
    project_experience: { label: "项目经历" },
    education: { label: "教育经历" },
    skills: { label: "专业技能" },
    summary: { label: "个人概述" },
};

const ALL_SECTION_KEYS = [
    "work_experience",
    "project_experience",
    "education",
    "skills",
    "summary",
];

const RESUME_TEMPLATE_STORAGE_KEY = "jobpilot_resume_templates";

function readSavedTemplates() {
    try {
        const raw = window.localStorage.getItem(
            RESUME_TEMPLATE_STORAGE_KEY
        );
        const parsed = raw ? JSON.parse(raw) : {};
        return parsed && typeof parsed === "object" ? parsed : {};
    } catch {
        return {};
    }
}

function getDefaultSectionOrderForResume(resume) {
    const hasWork =
        Array.isArray(resume?.work_experience)
        && resume.work_experience.length > 0;

    return hasWork
        ? [
              "work_experience",
              "project_experience",
              "skills",
              "education",
              "summary",
          ]
        : [
              "education",
              "project_experience",
              "skills",
              "summary",
              "work_experience",
          ];
}

function normalizeSectionOrder(order, resume) {
    const fallback = getDefaultSectionOrderForResume(resume);
    if (!Array.isArray(order) || !order.length) {
        return [...fallback];
    }

    const result = [];
    for (const key of order) {
        if (ALL_SECTION_KEYS.includes(key) && !result.includes(key)) {
            result.push(key);
        }
    }
    for (const key of fallback) {
        if (!result.includes(key)) {
            result.push(key);
        }
    }
    return result;
}

function resumeHasSectionContent(resume, sectionKey) {
    if (!resume) {
        return false;
    }
    const value = resume[sectionKey];
    if (Array.isArray(value)) {
        return value.length > 0;
    }
    return Boolean(value && String(value).trim());
}

function getResumeLayoutSettings(resume) {
    const persisted = resume?.layout_settings;
    const savedLocal = readSavedTemplates();
    const fallbackTemplate =
        savedLocal[String(resume?.id)]
        ?? savedLocal.default
        ?? "professional";

    const candidateTemplate =
        persisted?.template ?? fallbackTemplate;
    const template = RESUME_TEMPLATE_OPTIONS.some(
        (item) => item.id === candidateTemplate
    )
        ? candidateTemplate
        : "professional";

    return {
        template,
        accent_color: persisted?.accent_color ?? null,
        section_order: persisted?.section_order ?? null,
        show_photo: Boolean(persisted?.show_photo),
        photo_shape:
            persisted?.photo_shape === "rect" ? "rect" : "rounded",
        photo_data_url: persisted?.photo_data_url ?? null,
    };
}

function getSelectedTemplate(resumeId) {
    const resume = resumesById.get(String(resumeId));
    if (resume?.layout_settings?.template) {
        return resume.layout_settings.template;
    }

    const saved = readSavedTemplates();
    const candidate =
        saved[String(resumeId)] ?? saved.default ?? "professional";

    const isValid = RESUME_TEMPLATE_OPTIONS.some(
        (item) => item.id === candidate
    );

    return isValid ? candidate : "professional";
}

function setSelectedTemplate(resumeId, templateId) {
    const isValid = RESUME_TEMPLATE_OPTIONS.some(
        (item) => item.id === templateId
    );
    if (!isValid) {
        return;
    }

    try {
        const saved = readSavedTemplates();
        saved[String(resumeId)] = templateId;
        saved.default = templateId;
        window.localStorage.setItem(
            RESUME_TEMPLATE_STORAGE_KEY,
            JSON.stringify(saved)
        );
    } catch {
        // 忽略存储配额或隐私模式异常
    }
}

function buildResumePdfUrl(resumeId, templateId) {
    const safeId = encodeURIComponent(resumeId);
    const safeTemplate = encodeURIComponent(templateId);
    return `/api/resumes/${safeId}/pdf?template=${safeTemplate}`;
}

function buildResumePreviewUrl(resumeId, settings) {
    const safeId = encodeURIComponent(resumeId);
    const params = new URLSearchParams();
    params.set("template", settings.template || "professional");
    if (settings.accent_color) {
        params.set("accent_color", settings.accent_color);
    }
    if (Array.isArray(settings.section_order) && settings.section_order.length) {
        params.set("section_order", settings.section_order.join(","));
    }
    params.set("show_photo", settings.show_photo ? "true" : "false");
    params.set("photo_shape", settings.photo_shape || "rounded");
    params.set("_t", String(Date.now()));
    return `/api/resumes/${safeId}/preview?${params.toString()}`;
}

function hexToRgb(hex) {
    const normalized = String(hex || "").trim();
    if (!/^#[0-9a-fA-F]{6}$/.test(normalized)) {
        return null;
    }
    return {
        r: parseInt(normalized.slice(1, 3), 16),
        g: parseInt(normalized.slice(3, 5), 16),
        b: parseInt(normalized.slice(5, 7), 16),
    };
}

function rgbToHex({ r, g, b }) {
    const toHex = (value) =>
        Math.max(0, Math.min(255, Math.round(value)))
            .toString(16)
            .padStart(2, "0");
    return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

function getContrastRatioAgainstWhite(hex) {
    const rgb = hexToRgb(hex);
    if (!rgb) {
        return 21;
    }
    const linearize = (channel) => {
        const srgb = channel / 255;
        return srgb <= 0.03928
            ? srgb / 12.92
            : ((srgb + 0.055) / 1.055) ** 2.4;
    };
    const luminance =
        0.2126 * linearize(rgb.r)
        + 0.7152 * linearize(rgb.g)
        + 0.0722 * linearize(rgb.b);
    return (1.05) / (luminance + 0.05);
}

function darkenHexForPrint(hex, minRatio = 4.8) {
    const rgb = hexToRgb(hex);
    if (!rgb) {
        return "#1b365d";
    }
    let factor = 0.92;
    let candidate = hex;
    for (let step = 0; step < 30; step += 1) {
        if (getContrastRatioAgainstWhite(candidate) >= minRatio) {
            return candidate;
        }
        candidate = rgbToHex({
            r: rgb.r * factor,
            g: rgb.g * factor,
            b: rgb.b * factor,
        });
        factor *= 0.9;
    }
    return "#1f2937";
}

function processResumePhotoFile(file) {
    return new Promise((resolve, reject) => {
        if (!file) {
            reject(new Error("未选择图片文件"));
            return;
        }
        if (!/^image\/(jpeg|jpg|png|webp)$/i.test(file.type)) {
            reject(new Error("请上传 JPG、PNG 或 WebP 格式的图片"));
            return;
        }
        if (file.size > 10 * 1024 * 1024) {
            reject(new Error("图片体积不能超过 10 MB"));
            return;
        }

        const reader = new FileReader();
        reader.onerror = () => reject(new Error("读取图片文件失败"));
        reader.onload = () => {
            const image = new Image();
            image.onerror = () =>
                reject(new Error("无法解析该图片，请换一张重试"));
            image.onload = () => {
                // 标准 1 寸 5:7 比例，300x420 兼顾 300dpi 打印清晰度与极小存储体积
                const targetWidth = 300;
                const targetHeight = 420;
                const targetRatio = targetWidth / targetHeight;
                const srcRatio = image.width / image.height;

                let sx = 0;
                let sy = 0;
                let sw = image.width;
                let sh = image.height;

                if (srcRatio > targetRatio) {
                    sw = image.height * targetRatio;
                    sx = (image.width - sw) / 2;
                } else {
                    sh = image.width / targetRatio;
                    // 人像头部偏上，顶部裁切权重设小一些防止裁掉头顶
                    sy = Math.max(0, (image.height - sh) * 0.22);
                }

                const canvas = document.createElement("canvas");
                canvas.width = targetWidth;
                canvas.height = targetHeight;
                const ctx = canvas.getContext("2d");

                if (!ctx) {
                    reject(new Error("浏览器不支持图片裁剪"));
                    return;
                }

                ctx.fillStyle = "#ffffff";
                ctx.fillRect(0, 0, targetWidth, targetHeight);
                ctx.imageSmoothingEnabled = true;
                ctx.imageSmoothingQuality = "high";
                ctx.drawImage(
                    image,
                    sx,
                    sy,
                    sw,
                    sh,
                    0,
                    0,
                    targetWidth,
                    targetHeight
                );

                const dataUrl = canvas.toDataURL("image/jpeg", 0.88);
                resolve(dataUrl);
            };
            image.src = String(reader.result || "");
        };
        reader.readAsDataURL(file);
    });
}

const previewState = {
    resumeId: null,
    settings: {
        template: "professional",
        accent_color: null,
        section_order: null,
        show_photo: false,
        photo_shape: "rounded",
        photo_data_url: null,
    },
    saveTimer: null,
    pendingSavePromise: null,
};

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
                    <i>城市</i>${escapeHtml(
                        resume.location ?? "未填写"
                    )}
                </span>

                <span>
                    <i>邮箱</i>${escapeHtml(
                        resume.email ?? "未填写"
                    )}
                </span>

                <span>
                    <i>电话</i>${escapeHtml(
                        resume.phone ?? "未填写"
                    )}
                </span>
            </div>

            ${(() => {
                const selectedTemplate = getSelectedTemplate(
                    resume.id
                );
                const templateButtons = RESUME_TEMPLATE_OPTIONS.map(
                    (option) => `
                        <button
                            class="template-switch-button${
                                option.id === selectedTemplate
                                    ? " is-active"
                                    : ""
                            }"
                            type="button"
                            data-resume-id="${resume.id}"
                            data-template-id="${option.id}"
                            title="${escapeHtml(option.description)}"
                        >
                            ${escapeHtml(option.label)}
                        </button>
                    `
                ).join("");

                return `
                    <div class="resume-template-bar">
                        <span class="resume-template-label">
                            导出模板
                        </span>

                        <div
                            class="template-switch-group"
                            role="group"
                            aria-label="选择简历排版模板"
                        >
                            ${templateButtons}
                        </div>
                    </div>
                `;
            })()}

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
                               resume-action-preview
                               preview-resume"
                        type="button"
                        data-resume-id="${resume.id}"
                    >
                        排版与预览
                    </button>

                    <a
                        class="resume-action resume-action-export"
                        href="${buildResumePdfUrl(
                            resume.id,
                            getSelectedTemplate(resume.id)
                        )}"
                        data-raw-pdf-link="${resume.id}"
                        download
                    >
                        原始 PDF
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
                        重点版 PDF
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
        <span>
            第 ${page} / ${totalPages} 页 · 共 ${total} 条
        </span>

        <div class="pagination-actions">
            <button
                class="button button-secondary"
                type="button"
                data-resume-page="${page - 1}"
                ${page <= 1 ? "disabled" : ""}
            >
                上一页
            </button>

            <button
                class="button button-secondary"
                type="button"
                data-resume-page="${page + 1}"
                ${page >= totalPages ? "disabled" : ""}
            >
                下一页
            </button>
        </div>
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
    button,
    templateOverride = null
) {
    const resume = resumesById.get(
        String(resumeId)
    );

    if (!resume) {
        window.alert("没有找到需要导出的简历");
        return;
    }

    const templateId =
        templateOverride || getSelectedTemplate(resumeId);
    const originalText = button.textContent;

    button.disabled = true;
    button.textContent = "生成中…";

    try {
        const response = await fetch(
            `/api/resumes/${encodeURIComponent(
                resumeId
            )}/highlighted-pdf?template=${encodeURIComponent(
                templateId
            )}`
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

function syncCardTemplateSelection(resumeId, templateId) {
    const buttons = resumeList.querySelectorAll(
        `.template-switch-button[data-resume-id="${CSS.escape(
            String(resumeId)
        )}"]`
    );

    buttons.forEach((button) => {
        button.classList.toggle(
            "is-active",
            button.dataset.templateId === templateId
        );
    });

    const rawPdfLink = resumeList.querySelector(
        `[data-raw-pdf-link="${CSS.escape(String(resumeId))}"]`
    );

    if (rawPdfLink) {
        rawPdfLink.href = buildResumePdfUrl(
            resumeId,
            templateId
        );
    }
}

function setSaveStatus(state, text) {
    if (!previewSaveStatus) {
        return;
    }
    previewSaveStatus.classList.remove("is-saving", "is-error");
    if (state === "saving") {
        previewSaveStatus.classList.add("is-saving");
    } else if (state === "error") {
        previewSaveStatus.classList.add("is-error");
    }
    previewSaveStatus.textContent = text;
}

async function persistResumeLayoutSettings(resumeId, settings) {
    const updatedResume = await requestJson(
        `/api/resumes/${encodeURIComponent(resumeId)}`,
        {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                layout_settings: settings,
            }),
        }
    );

    resumesById.set(String(updatedResume.id), updatedResume);
    const listIndex = resumeState.resumes.findIndex(
        (item) => String(item.id) === String(updatedResume.id)
    );
    if (listIndex !== -1) {
        resumeState.resumes[listIndex] = updatedResume;
    }
    return updatedResume;
}

function refreshPreviewIframe() {
    if (!previewState.resumeId || !resumePreviewFrame) {
        return;
    }

    if (resumePreviewLoading) {
        resumePreviewLoading.hidden = false;
    }

    resumePreviewFrame.src = buildResumePreviewUrl(
        previewState.resumeId,
        previewState.settings
    );
}

function scheduleLayoutSaveAndRefresh({ immediate = false } = {}) {
    if (!previewState.resumeId) {
        return;
    }

    const resumeId = previewState.resumeId;
    const snapshot = { ...previewState.settings };

    setSelectedTemplate(resumeId, snapshot.template);
    syncCardTemplateSelection(resumeId, snapshot.template);

    if (previewDownloadRawLink) {
        previewDownloadRawLink.href = buildResumePdfUrl(
            resumeId,
            snapshot.template
        );
    }

    setSaveStatus("saving", "正在保存…");

    if (previewState.saveTimer) {
        window.clearTimeout(previewState.saveTimer);
        previewState.saveTimer = null;
    }

    const runSave = () => {
        const task = persistResumeLayoutSettings(resumeId, snapshot)
            .then(() => {
                if (previewState.resumeId === resumeId) {
                    setSaveStatus("saved", "已自动保存");
                    refreshPreviewIframe();
                }
            })
            .catch((error) => {
                if (previewState.resumeId === resumeId) {
                    setSaveStatus(
                        "error",
                        `保存失败：${error.message}`
                    );
                }
            })
            .finally(() => {
                if (previewState.pendingSavePromise === task) {
                    previewState.pendingSavePromise = null;
                }
            });

        previewState.pendingSavePromise = task;
        return task;
    };

    if (immediate) {
        runSave();
    } else {
        previewState.saveTimer = window.setTimeout(() => {
            previewState.saveTimer = null;
            runSave();
        }, 160);
    }
}

async function flushPendingLayoutSave() {
    if (previewState.saveTimer) {
        window.clearTimeout(previewState.saveTimer);
        previewState.saveTimer = null;
        if (previewState.resumeId) {
            await persistResumeLayoutSettings(
                previewState.resumeId,
                { ...previewState.settings }
            );
            setSaveStatus("saved", "已自动保存");
        }
    }
    if (previewState.pendingSavePromise) {
        await previewState.pendingSavePromise;
    }
}

function renderAccentColorControls() {
    const activeTemplateOption = RESUME_TEMPLATE_OPTIONS.find(
        (item) => item.id === previewState.settings.template
    );
    const activeHex = previewState.settings.accent_color;
    const displayHex =
        activeHex || activeTemplateOption?.defaultAccent || "#1b365d";

    if (accentColorPresetsContainer) {
        accentColorPresetsContainer.innerHTML = ACCENT_COLOR_PRESETS.map(
            (preset) => `
                <button
                    class="color-swatch-btn${
                        activeHex === preset.hex ? " is-active" : ""
                    }"
                    type="button"
                    data-accent-hex="${preset.hex}"
                    title="${escapeHtml(preset.name)} (${preset.hex})"
                    aria-label="选择主题色：${escapeHtml(preset.name)}"
                    style="background:${preset.hex}"
                ></button>
            `
        ).join("");
    }

    if (customAccentPicker) {
        customAccentPicker.value = displayHex;
    }

    if (accentColorHexLabel) {
        accentColorHexLabel.textContent = activeHex
            ? activeHex.toUpperCase()
            : "模板默认";
    }

    if (accentContrastWarning && accentContrastText) {
        if (activeHex) {
            const ratio = getContrastRatioAgainstWhite(activeHex);
            if (ratio < 4.5) {
                accentContrastText.textContent =
                    `对比度 ${ratio.toFixed(1)}:1，打印可能偏浅`;
                accentContrastWarning.hidden = false;
            } else {
                accentContrastWarning.hidden = true;
            }
        } else {
            accentContrastWarning.hidden = true;
        }
    }
}

function renderPhotoControls() {
    const { show_photo, photo_shape, photo_data_url } =
        previewState.settings;
    const hasPhoto = Boolean(photo_data_url);

    if (toggleResumePhotoInput) {
        toggleResumePhotoInput.checked = Boolean(
            show_photo && hasPhoto
        );
        toggleResumePhotoInput.disabled = !hasPhoto;
    }

    if (workbenchPhotoThumb) {
        workbenchPhotoThumb.classList.toggle("is-empty", !hasPhoto);
        workbenchPhotoThumb.classList.toggle(
            "is-rect",
            photo_shape === "rect"
        );
        workbenchPhotoThumb.innerHTML = hasPhoto
            ? `<img src="${photo_data_url}" alt="证件照缩略图">`
            : "<span>1 寸</span>";
    }

    if (uploadResumePhotoButton) {
        uploadResumePhotoButton.textContent = hasPhoto
            ? "更换照片"
            : "上传照片";
    }

    if (removeResumePhotoButton) {
        removeResumePhotoButton.hidden = !hasPhoto;
    }

    photoShapeButtons.forEach((button) => {
        button.classList.toggle(
            "is-active",
            button.dataset.photoShape === photo_shape
        );
    });
}

function renderSectionOrderControls() {
    if (!sectionOrderList) {
        return;
    }

    const resume = resumesById.get(String(previewState.resumeId));
    const currentOrder = normalizeSectionOrder(
        previewState.settings.section_order,
        resume
    );

    sectionOrderList.innerHTML = currentOrder
        .map((sectionKey, index) => {
            const meta = RESUME_SECTION_META[sectionKey];
            const hasContent = resumeHasSectionContent(
                resume,
                sectionKey
            );

            return `
                <li
                    class="section-order-item"
                    data-section-key="${sectionKey}"
                >
                    <button
                        class="section-drag-handle"
                        type="button"
                        aria-label="拖拽调整${escapeHtml(meta.label)}顺序"
                        title="按住拖拽排序"
                    >
                        ⠿
                    </button>

                    <span class="section-order-name">
                        ${escapeHtml(meta.label)}
                        ${
                            hasContent
                                ? ""
                                : '<span class="section-order-empty">（空）</span>'
                        }
                    </span>

                    <div class="section-move-btns">
                        <button
                            class="section-move-btn"
                            type="button"
                            data-move-direction="up"
                            data-section-key="${sectionKey}"
                            aria-label="上移${escapeHtml(meta.label)}"
                            ${index === 0 ? "disabled" : ""}
                        >
                            ↑
                        </button>
                        <button
                            class="section-move-btn"
                            type="button"
                            data-move-direction="down"
                            data-section-key="${sectionKey}"
                            aria-label="下移${escapeHtml(meta.label)}"
                            ${
                                index === currentOrder.length - 1
                                    ? "disabled"
                                    : ""
                            }
                        >
                            ↓
                        </button>
                    </div>
                </li>
            `;
        })
        .join("");
}

function renderTemplateControls() {
    const templateId = previewState.settings.template;
    const activeOption = RESUME_TEMPLATE_OPTIONS.find(
        (item) => item.id === templateId
    );

    if (resumePreviewSubtitle && activeOption) {
        resumePreviewSubtitle.textContent =
            `${activeOption.label} · ${activeOption.description}`;
    }

    if (resumePreviewTabs) {
        resumePreviewTabs
            .querySelectorAll(".workbench-template-card")
            .forEach((card) => {
                const isActive =
                    card.dataset.previewTemplate === templateId;
                card.classList.toggle("is-active", isActive);
                card.setAttribute("aria-checked", String(isActive));
            });
    }
}

function syncAllWorkbenchControls() {
    renderTemplateControls();
    renderAccentColorControls();
    renderPhotoControls();
    renderSectionOrderControls();

    if (previewDownloadRawLink && previewState.resumeId) {
        previewDownloadRawLink.href = buildResumePdfUrl(
            previewState.resumeId,
            previewState.settings.template
        );
    }
}

function openResumePreview(resumeId) {
    const resume = resumesById.get(String(resumeId));

    if (!resume || !resumePreviewModal) {
        return;
    }

    previewState.resumeId = String(resumeId);
    previewState.settings = getResumeLayoutSettings(resume);

    if (resumePreviewTitle) {
        resumePreviewTitle.textContent =
            `${resume.resume_name} — 排版工作台`;
    }

    setSaveStatus("saved", "已同步");
    syncAllWorkbenchControls();

    resumePreviewModal.hidden = false;
    document.body.style.overflow = "hidden";
    refreshPreviewIframe();
}

function closeResumePreview() {
    if (!resumePreviewModal || resumePreviewModal.hidden) {
        return;
    }

    resumePreviewModal.hidden = true;
    document.body.style.overflow = "";

    if (resumePreviewFrame) {
        resumePreviewFrame.removeAttribute("src");
    }
}

function moveSectionByDelta(sectionKey, delta) {
    const resume = resumesById.get(String(previewState.resumeId));
    const currentOrder = normalizeSectionOrder(
        previewState.settings.section_order,
        resume
    );
    const currentIndex = currentOrder.indexOf(sectionKey);
    const targetIndex = currentIndex + delta;

    if (
        currentIndex === -1
        || targetIndex < 0
        || targetIndex >= currentOrder.length
    ) {
        return;
    }

    const [moved] = currentOrder.splice(currentIndex, 1);
    currentOrder.splice(targetIndex, 0, moved);

    previewState.settings.section_order = currentOrder;
    renderSectionOrderControls();
    scheduleLayoutSaveAndRefresh({ immediate: true });
}

function initSectionOrderDrag() {
    if (!sectionOrderList) {
        return;
    }

    let draggingItem = null;
    let activePointerId = null;

    sectionOrderList.addEventListener("pointerdown", (event) => {
        const handle = event.target.closest(".section-drag-handle");
        if (!handle) {
            return;
        }

        const item = handle.closest(".section-order-item");
        if (!item) {
            return;
        }

        event.preventDefault();
        draggingItem = item;
        activePointerId = event.pointerId;
        draggingItem.classList.add("is-dragging");
        handle.setPointerCapture(event.pointerId);
    });

    sectionOrderList.addEventListener("pointermove", (event) => {
        if (!draggingItem || event.pointerId !== activePointerId) {
            return;
        }

        const siblings = Array.from(
            sectionOrderList.querySelectorAll(
                ".section-order-item:not(.is-dragging)"
            )
        );

        let inserted = false;
        for (const sibling of siblings) {
            const rect = sibling.getBoundingClientRect();
            const midpoint = rect.top + rect.height / 2;
            if (event.clientY < midpoint) {
                sectionOrderList.insertBefore(draggingItem, sibling);
                inserted = true;
                break;
            }
        }

        if (!inserted) {
            sectionOrderList.appendChild(draggingItem);
        }
    });

    const finishDrag = (event) => {
        if (!draggingItem || event.pointerId !== activePointerId) {
            return;
        }

        draggingItem.classList.remove("is-dragging");
        draggingItem = null;
        activePointerId = null;

        const newOrder = Array.from(
            sectionOrderList.querySelectorAll(".section-order-item")
        ).map((item) => item.dataset.sectionKey);

        previewState.settings.section_order = newOrder;
        renderSectionOrderControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    };

    sectionOrderList.addEventListener("pointerup", finishDrag);
    sectionOrderList.addEventListener("pointercancel", finishDrag);
}

resumeList.addEventListener("click", (event) => {
    const templateButton = event.target.closest(
        ".template-switch-button"
    );
    const previewButton = event.target.closest(
        ".preview-resume"
    );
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

    if (templateButton) {
        const { resumeId, templateId } = templateButton.dataset;
        setSelectedTemplate(resumeId, templateId);
        syncCardTemplateSelection(resumeId, templateId);

        const resume = resumesById.get(String(resumeId));
        if (resume) {
            const nextSettings = {
                ...getResumeLayoutSettings(resume),
                template: templateId,
            };
            persistResumeLayoutSettings(resumeId, nextSettings).catch(
                () => {}
            );
        }
        return;
    }

    if (previewButton) {
        openResumePreview(previewButton.dataset.resumeId);
        return;
    }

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

if (resumePreviewFrame) {
    resumePreviewFrame.addEventListener("load", () => {
        if (resumePreviewLoading) {
            resumePreviewLoading.hidden = true;
        }
    });
}

if (resumePreviewTabs) {
    resumePreviewTabs.addEventListener("click", (event) => {
        const card = event.target.closest(
            ".workbench-template-card"
        );
        if (!card) {
            return;
        }

        previewState.settings.template =
            card.dataset.previewTemplate;
        renderTemplateControls();
        renderAccentColorControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

if (accentColorPresetsContainer) {
    accentColorPresetsContainer.addEventListener("click", (event) => {
        const swatch = event.target.closest(".color-swatch-btn");
        if (!swatch) {
            return;
        }

        previewState.settings.accent_color =
            swatch.dataset.accentHex;
        renderAccentColorControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

if (customAccentPicker) {
    customAccentPicker.addEventListener("input", () => {
        previewState.settings.accent_color =
            customAccentPicker.value.toLowerCase();
        renderAccentColorControls();
        scheduleLayoutSaveAndRefresh({ immediate: false });
    });
}

if (resetAccentColorButton) {
    resetAccentColorButton.addEventListener("click", () => {
        previewState.settings.accent_color = null;
        renderAccentColorControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

if (darkenAccentColorButton) {
    darkenAccentColorButton.addEventListener("click", () => {
        if (!previewState.settings.accent_color) {
            return;
        }
        previewState.settings.accent_color = darkenHexForPrint(
            previewState.settings.accent_color
        );
        renderAccentColorControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

if (uploadResumePhotoButton && resumePhotoInput) {
    uploadResumePhotoButton.addEventListener("click", () => {
        resumePhotoInput.value = "";
        resumePhotoInput.click();
    });

    resumePhotoInput.addEventListener("change", async () => {
        const [file] = resumePhotoInput.files || [];
        if (!file) {
            return;
        }

        try {
            setSaveStatus("saving", "正在处理证件照…");
            const croppedDataUrl = await processResumePhotoFile(file);
            previewState.settings.photo_data_url = croppedDataUrl;
            previewState.settings.show_photo = true;
            renderPhotoControls();
            scheduleLayoutSaveAndRefresh({ immediate: true });
        } catch (error) {
            setSaveStatus("error", error.message);
            window.alert(error.message);
        }
    });
}

if (toggleResumePhotoInput) {
    toggleResumePhotoInput.addEventListener("change", () => {
        previewState.settings.show_photo =
            toggleResumePhotoInput.checked;
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

if (removeResumePhotoButton) {
    removeResumePhotoButton.addEventListener("click", () => {
        previewState.settings.photo_data_url = null;
        previewState.settings.show_photo = false;
        renderPhotoControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

photoShapeButtons.forEach((button) => {
    button.addEventListener("click", () => {
        previewState.settings.photo_shape =
            button.dataset.photoShape === "rect"
                ? "rect"
                : "rounded";
        renderPhotoControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
});

if (sectionOrderList) {
    sectionOrderList.addEventListener("click", (event) => {
        const moveBtn = event.target.closest(".section-move-btn");
        if (!moveBtn || moveBtn.disabled) {
            return;
        }
        const delta =
            moveBtn.dataset.moveDirection === "up" ? -1 : 1;
        moveSectionByDelta(moveBtn.dataset.sectionKey, delta);
    });
}

if (resetSectionOrderButton) {
    resetSectionOrderButton.addEventListener("click", () => {
        previewState.settings.section_order = null;
        renderSectionOrderControls();
        scheduleLayoutSaveAndRefresh({ immediate: true });
    });
}

initSectionOrderDrag();

if (previewDownloadRawLink) {
    previewDownloadRawLink.addEventListener(
        "click",
        async (event) => {
            if (
                previewState.saveTimer
                || previewState.pendingSavePromise
            ) {
                event.preventDefault();
                try {
                    await flushPendingLayoutSave();
                } catch {
                    // 忽略异常，继续按最新链接下载
                }
                window.location.href = previewDownloadRawLink.href;
            }
        }
    );
}

if (previewDownloadHighlightedButton) {
    previewDownloadHighlightedButton.addEventListener(
        "click",
        async () => {
            if (!previewState.resumeId) {
                return;
            }
            try {
                await flushPendingLayoutSave();
            } catch {
                // 继续执行下载
            }
            downloadResumePdf(
                previewState.resumeId,
                previewDownloadHighlightedButton,
                previewState.settings.template
            );
        }
    );
}

if (resumePreviewModal) {
    resumePreviewModal.addEventListener("click", (event) => {
        if (event.target.closest("[data-close-preview]")) {
            closeResumePreview();
        }
    });
}

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        closeResumePreview();
    }
});

renderEducationEditors([]);
renderWorkExperienceEditors([]);
renderProjectExperienceEditors([]);
loadResumes();

