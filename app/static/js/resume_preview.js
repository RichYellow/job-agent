/**
 * 简历可视化排版工作台模块：模板切换、主题色与对比度校验、证件照裁剪、模块拖拽排序与实时预览。
 */
(() => {
    const resumePreviewModal = document.querySelector("#resume-preview-modal");
    const resumePreviewTitle = document.querySelector("#resume-preview-title");
    const resumePreviewSubtitle = document.querySelector("#resume-preview-subtitle");
    const resumePreviewTabs = document.querySelector("#resume-preview-tabs");
    const resumePreviewFrame = document.querySelector("#resume-preview-frame");
    const resumePreviewLoading = document.querySelector("#resume-preview-loading");
    const previewDownloadRawLink = document.querySelector("#preview-download-raw");
    const previewDownloadHighlightedButton = document.querySelector("#preview-download-highlighted");
    const previewSaveStatus = document.querySelector("#preview-save-status");
    const accentColorPresetsContainer = document.querySelector("#accent-color-presets");
    const customAccentPicker = document.querySelector("#custom-accent-picker");
    const accentColorHexLabel = document.querySelector("#accent-color-hex");
    const resetAccentColorButton = document.querySelector("#reset-accent-color");
    const accentContrastWarning = document.querySelector("#accent-contrast-warning");
    const accentContrastText = document.querySelector("#accent-contrast-text");
    const darkenAccentColorButton = document.querySelector("#darken-accent-color");
    const toggleResumePhotoInput = document.querySelector("#toggle-resume-photo");
    const workbenchPhotoThumb = document.querySelector("#workbench-photo-thumb");
    const resumePhotoInput = document.querySelector("#resume-photo-input");
    const uploadResumePhotoButton = document.querySelector("#upload-resume-photo");
    const removeResumePhotoButton = document.querySelector("#remove-resume-photo");
    const photoShapeButtons = document.querySelectorAll(".photo-shape-btn");
    const sectionOrderList = document.querySelector("#section-order-list");
    const resetSectionOrderButton = document.querySelector("#reset-section-order");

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

    const hooks = {
        getResumeById: () => null,
        onResumeUpdated: () => {},
        syncCardTemplate: () => {},
        onDownloadHighlightedPdf: () => {},
    };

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

    function readSavedTemplates() {
        try {
            const raw = window.localStorage.getItem(RESUME_TEMPLATE_STORAGE_KEY);
            const parsed = raw ? JSON.parse(raw) : {};
            return parsed && typeof parsed === "object" ? parsed : {};
        } catch {
            return {};
        }
    }

    function getDefaultSectionOrderForResume(resume) {
        const hasWork =
            Array.isArray(resume?.work_experience) && resume.work_experience.length > 0;
        return hasWork
            ? ["work_experience", "project_experience", "skills", "education", "summary"]
            : ["education", "project_experience", "skills", "summary", "work_experience"];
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
            savedLocal[String(resume?.id)] ?? savedLocal.default ?? "professional";

        const candidateTemplate = persisted?.template ?? fallbackTemplate;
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
            photo_shape: persisted?.photo_shape === "rect" ? "rect" : "rounded",
            photo_data_url: persisted?.photo_data_url ?? null,
        };
    }

    function getSelectedTemplate(resumeId) {
        const resume = hooks.getResumeById(String(resumeId));
        if (resume?.layout_settings?.template) {
            return resume.layout_settings.template;
        }

        const saved = readSavedTemplates();
        const candidate = saved[String(resumeId)] ?? saved.default ?? "professional";
        const isValid = RESUME_TEMPLATE_OPTIONS.some((item) => item.id === candidate);
        return isValid ? candidate : "professional";
    }

    function setSelectedTemplate(resumeId, templateId) {
        const isValid = RESUME_TEMPLATE_OPTIONS.some((item) => item.id === templateId);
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
        return 1.05 / (luminance + 0.05);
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

        hooks.onResumeUpdated(updatedResume);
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
        hooks.syncCardTemplate(resumeId, snapshot.template);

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
                        setSaveStatus("error", `保存失败：${error.message}`);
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
        const { show_photo, photo_shape, photo_data_url } = previewState.settings;
        const hasPhoto = Boolean(photo_data_url);

        if (toggleResumePhotoInput) {
            toggleResumePhotoInput.checked = Boolean(show_photo && hasPhoto);
            toggleResumePhotoInput.disabled = !hasPhoto;
        }

        if (workbenchPhotoThumb) {
            workbenchPhotoThumb.classList.toggle("is-empty", !hasPhoto);
            workbenchPhotoThumb.classList.toggle("is-rect", photo_shape === "rect");
            workbenchPhotoThumb.innerHTML = hasPhoto
                ? `<img src="${photo_data_url}" alt="证件照缩略图">`
                : "<span>1 寸</span>";
        }

        if (uploadResumePhotoButton) {
            uploadResumePhotoButton.textContent = hasPhoto ? "更换照片" : "上传照片";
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

        const resume = hooks.getResumeById(String(previewState.resumeId));
        const currentOrder = normalizeSectionOrder(
            previewState.settings.section_order,
            resume
        );

        sectionOrderList.innerHTML = currentOrder
            .map((sectionKey, index) => {
                const meta = RESUME_SECTION_META[sectionKey];
                const hasContent = resumeHasSectionContent(resume, sectionKey);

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
                                ${index === currentOrder.length - 1 ? "disabled" : ""}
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
                    const isActive = card.dataset.previewTemplate === templateId;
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
        const resume = hooks.getResumeById(String(resumeId));

        if (!resume || !resumePreviewModal) {
            return;
        }

        previewState.resumeId = String(resumeId);
        previewState.settings = getResumeLayoutSettings(resume);

        if (resumePreviewTitle) {
            resumePreviewTitle.textContent = `${resume.resume_name} — 排版工作台`;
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
        const resume = hooks.getResumeById(String(previewState.resumeId));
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

    function bindWorkbenchEvents() {
        if (resumePreviewFrame) {
            resumePreviewFrame.addEventListener("load", () => {
                if (resumePreviewLoading) {
                    resumePreviewLoading.hidden = true;
                }
            });
        }

        if (resumePreviewTabs) {
            resumePreviewTabs.addEventListener("click", (event) => {
                const card = event.target.closest(".workbench-template-card");
                if (!card) {
                    return;
                }

                previewState.settings.template = card.dataset.previewTemplate;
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

                previewState.settings.accent_color = swatch.dataset.accentHex;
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
                previewState.settings.show_photo = toggleResumePhotoInput.checked;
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
                    button.dataset.photoShape === "rect" ? "rect" : "rounded";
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
                const delta = moveBtn.dataset.moveDirection === "up" ? -1 : 1;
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
            previewDownloadRawLink.addEventListener("click", async (event) => {
                if (previewState.saveTimer || previewState.pendingSavePromise) {
                    event.preventDefault();
                    try {
                        await flushPendingLayoutSave();
                    } catch {
                        // 忽略异常，继续按最新链接下载
                    }
                    window.location.href = previewDownloadRawLink.href;
                }
            });
        }

        if (previewDownloadHighlightedButton) {
            previewDownloadHighlightedButton.addEventListener("click", async () => {
                if (!previewState.resumeId) {
                    return;
                }
                try {
                    await flushPendingLayoutSave();
                } catch {
                    // 继续执行下载
                }
                hooks.onDownloadHighlightedPdf(
                    previewState.resumeId,
                    previewDownloadHighlightedButton,
                    previewState.settings.template
                );
            });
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
    }

    let initialized = false;

    function init(options = {}) {
        Object.assign(hooks, options);
        if (!initialized) {
            bindWorkbenchEvents();
            initialized = true;
        }
    }

    window.ResumePreviewWorkbench = {
        TEMPLATE_OPTIONS: RESUME_TEMPLATE_OPTIONS,
        init,
        getResumeLayoutSettings,
        getSelectedTemplate,
        setSelectedTemplate,
        buildResumePdfUrl,
        persistResumeLayoutSettings,
        openResumePreview,
        closeResumePreview,
    };
})();
