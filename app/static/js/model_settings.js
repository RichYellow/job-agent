const modelForm = document.getElementById("model-settings-form");
const modelConfigId = document.getElementById("model-config-id");
const modelConfigName = document.getElementById("model-config-name");
const modelBaseUrl = document.getElementById("model-base-url");
const modelName = document.getElementById("model-name");
const modelTimeoutSeconds = document.getElementById("model-timeout-seconds");
const modelApiKey = document.getElementById("model-api-key");
const toggleApiKeyButton = document.getElementById(
    "toggle-api-key-visibility"
);
const allowPageScreenshots = document.getElementById("allow-page-screenshots");
const modelStatus = document.getElementById("model-config-status");
const modelMessage = document.getElementById("model-settings-message");
const modelSave = document.getElementById("model-save");
const modelTest = document.getElementById("model-test");
const modelCancelEdit = document.getElementById("model-cancel-edit");
const modelDuplicate = document.getElementById("model-duplicate");
const modelCreate = document.getElementById("model-create");
const modelPresetList = document.getElementById("model-preset-list");
const modelConfigList = document.getElementById("model-config-list");
const modelFormMode = document.getElementById("model-form-mode");
const modelFormTitle = document.getElementById("model-form-title");
const modelFormDescription = document.getElementById("model-form-description");
const modelTestResult = document.getElementById("model-test-result");

const MODEL_PROVIDER_PRESETS = {
    deepseek: {
        label: "DeepSeek",
        name: "DeepSeek Chat",
        base_url: "https://api.deepseek.com/v1",
        model_name: "deepseek-chat",
        timeout_seconds: 60,
    },
    openai: {
        label: "OpenAI",
        name: "GPT-4.1 mini",
        base_url: "https://api.openai.com/v1",
        model_name: "gpt-4.1-mini",
        timeout_seconds: 60,
    },
    qwen: {
        label: "通义千问",
        name: "Qwen Plus",
        base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
        model_name: "qwen-plus",
        timeout_seconds: 60,
    },
    zhipu: {
        label: "智谱 GLM",
        name: "GLM-4.5",
        base_url: "https://open.bigmodel.cn/api/paas/v4",
        model_name: "glm-4.5",
        timeout_seconds: 90,
    },
    openrouter: {
        label: "OpenRouter",
        name: "OpenRouter",
        base_url: "https://openrouter.ai/api/v1",
        model_name: "openai/gpt-4.1-mini",
        timeout_seconds: 90,
    },
    ollama: {
        label: "本地 Ollama",
        name: "本地 Ollama",
        base_url: "http://127.0.0.1:11434/v1",
        model_name: "qwen2.5:14b",
        timeout_seconds: 120,
    },
};

let modelConfigs = [];
let editingConfigId = null;
let consentedEndpointOrigin = null;


function endpointOrigin(value) {
    try {
        return new URL(value).origin;
    } catch {
        return null;
    }
}


function escapeModelHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}


async function requestModelJson(url, options = {}) {
    const response = await fetch(url, options);
    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }
    if (!response.ok) {
        const error = new Error(
            data?.detail ?? `请求失败，状态码：${response.status}`
        );
        error.status = response.status;
        throw error;
    }
    return data;
}


function showModelMessage(message, type) {
    modelMessage.textContent = message;
    modelMessage.className = `form-message ${type}`;
}


function clearModelMessage() {
    modelMessage.textContent = "";
    modelMessage.className = "form-message";
}


function buildTestErrorHint(error) {
    const message = String(error?.message ?? "").toLowerCase();
    const status = error?.status;
    if (status === 401 || status === 403 || message.includes("401") || message.includes("key")) {
        return "排查建议：请确认 API Key 是否填写正确、未过期且具备调用该模型的权限。";
    }
    if (status === 404 || message.includes("404") || message.includes("model")) {
        return "排查建议：请检查 API Base URL 是否包含正确后缀（通常为 /v1），以及模型名称拼写是否正确。";
    }
    if (status === 504 || message.includes("timeout") || message.includes("超时")) {
        return "排查建议：接口响应超时，可尝试将“请求超时（秒）”调大至 120–180 秒或检查本地网络代理。";
    }
    return "排查建议：请核对网络连通性、API Base URL 与服务商额度状态。";
}


function showModelTestResult({ type, title, body, hint = "" }) {
    const hintHtml = hint
        ? `<p class="model-test-result-hint">${escapeModelHtml(hint)}</p>`
        : "";
    modelTestResult.innerHTML = `
        <div class="model-test-result-meta">${escapeModelHtml(title)}</div>
        <div>${escapeModelHtml(body)}</div>
        ${hintHtml}
    `;
    modelTestResult.className = `model-test-result ${type}`;
    modelTestResult.hidden = false;
}


function renderModelStatus(config = null) {
    if (!config) {
        modelStatus.className = "model-config-status incomplete";
        modelStatus.textContent = "新配置尚未保存，填写完成后点击“保存模型”。";
        return;
    }
    const keyText = config.api_key_configured
        ? "API Key 已配置"
        : "API Key 未配置";
    const modelText = config.model_configured
        ? "模型已配置"
        : "模型未配置";
    const activeText = config.is_active ? " · 当前生效模型" : "";
    modelStatus.className = `model-config-status ${
        config.configured ? "configured" : "incomplete"
    }`;
    modelStatus.textContent = `${keyText} · ${modelText}${activeText}`;
}


function renderModelConfigList() {
    if (!modelConfigs.length) {
        modelConfigList.innerHTML = `
            <div class="list-empty">
                暂无模型配置，请点击“新增模型”创建。
            </div>
        `;
        return;
    }

    modelConfigList.innerHTML = modelConfigs.map((config) => {
        const isEditing = editingConfigId === config.id;
        return `
            <article
                class="model-config-card ${config.is_active ? "is-active" : ""} ${isEditing ? "is-editing" : ""}"
                data-config-id="${config.id}"
            >
                <div class="model-config-card-heading">
                    <div>
                        <div class="model-config-card-title">
                            <strong>${escapeModelHtml(config.name)}</strong>
                            ${
                                config.is_active
                                    ? '<span class="model-active-badge">当前使用</span>'
                                    : ""
                            }
                            ${
                                isEditing
                                    ? '<span class="model-editing-badge">正在编辑</span>'
                                    : ""
                            }
                        </div>
                        <p>${escapeModelHtml(config.model_name)}</p>
                        <span>${escapeModelHtml(config.base_url)} · 超时 ${escapeModelHtml(config.timeout_seconds)} 秒</span>
                    </div>
                    <span class="model-config-health ${
                        config.configured ? "configured" : "incomplete"
                    }">
                        ${
                            config.configured
                                ? "配置完整"
                                : "配置不完整"
                        }
                    </span>
                </div>
                <div class="model-config-card-actions">
                    <button class="button button-secondary" type="button" data-config-action="edit">编辑</button>
                    <button class="button button-secondary" type="button" data-config-action="test">测试</button>
                    ${
                        config.is_active
                            ? ""
                            : '<button class="button button-primary" type="button" data-config-action="activate">设为当前</button>'
                    }
                    <button
                        class="button button-danger"
                        type="button"
                        data-config-action="delete"
                        ${modelConfigs.length <= 1 ? "disabled" : ""}
                    >删除</button>
                </div>
            </article>
        `;
    }).join("");
}


function resetApiKeyVisibility() {
    modelApiKey.type = "password";
    if (toggleApiKeyButton) {
        toggleApiKeyButton.textContent = "显示";
    }
}


function fillModelForm(config = null) {
    editingConfigId = config?.id ?? null;
    modelConfigId.value = editingConfigId ?? "";
    modelConfigName.value = config?.name ?? "";
    modelBaseUrl.value = config?.base_url ?? "";
    modelName.value = config?.model_name ?? "";
    modelTimeoutSeconds.value = config?.timeout_seconds ?? 60;
    modelApiKey.value = "";
    modelApiKey.placeholder = config?.api_key_configured
        ? "留空表示保持当前密钥不变"
        : "请输入 API Key";
    resetApiKeyVisibility();
    allowPageScreenshots.checked = Boolean(config?.allow_page_screenshots);
    consentedEndpointOrigin = config?.allow_page_screenshots
        ? endpointOrigin(config.base_url)
        : null;

    const isEditing = Boolean(config);
    modelFormMode.textContent = isEditing ? "编辑模型" : "新增模型";
    modelFormTitle.textContent = isEditing
        ? `编辑：${config.name}`
        : "新增模型配置";
    modelFormDescription.textContent = isEditing
        ? "修改并保存后即可在下方测试连通性，或在左侧设为当前模型。"
        : "可先选择上方快捷服务商预设，再补充模型名称与 API Key。";
    modelSave.textContent = isEditing ? "保存修改" : "保存模型";
    modelTest.disabled = !isEditing;
    modelCancelEdit.hidden = !isEditing;
    if (modelDuplicate) {
        modelDuplicate.hidden = !isEditing;
    }
    clearModelMessage();
    renderModelStatus(config);
    renderModelConfigList();
}


function applyProviderPreset(presetKey) {
    const preset = MODEL_PROVIDER_PRESETS[presetKey];
    if (!preset) {
        return;
    }
    modelBaseUrl.value = preset.base_url;
    modelName.placeholder = `例如 ${preset.model_name}`;
    if (!editingConfigId || !modelName.value.trim()) {
        modelName.value = preset.model_name;
    }
    if (!editingConfigId && !modelConfigName.value.trim()) {
        modelConfigName.value = preset.name;
    }
    if (!editingConfigId) {
        modelTimeoutSeconds.value = preset.timeout_seconds;
    }
    if (
        consentedEndpointOrigin
        && endpointOrigin(modelBaseUrl.value.trim()) !== consentedEndpointOrigin
    ) {
        allowPageScreenshots.checked = false;
    }
    showModelMessage(
        `已填充 ${preset.label} 常用接口地址，请核对模型名称与 API Key。`,
        "info"
    );
}


function duplicateCurrentConfig() {
    const source = modelConfigs.find((item) => item.id === editingConfigId);
    if (!source) {
        return;
    }
    fillModelForm(null);
    modelConfigName.value = `${source.name}（副本）`;
    modelBaseUrl.value = source.base_url ?? "";
    modelName.value = source.model_name ?? "";
    modelTimeoutSeconds.value = source.timeout_seconds ?? 60;
    modelTestResult.hidden = true;
    showModelMessage(
        "已复制基础参数到新配置，请修改配置名称/模型并重新输入 API Key 后保存。",
        "info"
    );
    modelConfigName.focus();
}


async function loadModelConfigs(selectConfigId = null) {
    try {
        modelConfigs = await requestModelJson("/api/model-configs");
        const targetId = selectConfigId
            ?? editingConfigId
            ?? modelConfigs.find((config) => config.is_active)?.id
            ?? modelConfigs[0]?.id;
        const target = modelConfigs.find(
            (config) => config.id === targetId
        );
        if (target) {
            fillModelForm(target);
        } else {
            fillModelForm();
        }
    } catch (error) {
        modelConfigList.innerHTML = `
            <div class="list-error">
                ${escapeModelHtml(error.message)}
            </div>
        `;
    }
}


async function testModelConfig(config) {
    if (!config) {
        showModelMessage("请先保存模型配置再测试。", "error");
        return;
    }
    if (editingConfigId !== config.id) {
        fillModelForm(config);
    }
    modelTest.disabled = true;
    const originalText = modelTest.textContent;
    modelTest.textContent = "正在测试……";
    const startedAt = Date.now();
    try {
        const result = await requestModelJson(
            `/api/model-configs/${config.id}/test`,
            {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    message: "你好，请回复：JobPilot 模型连接成功。",
                }),
            }
        );
        const elapsedMs = Math.max(1, Date.now() - startedAt);
        showModelTestResult({
            type: "success",
            title: `连接成功 · ${config.name}（${result.model}）· 耗时 ${elapsedMs} ms`,
            body: result.reply,
        });
    } catch (error) {
        const elapsedMs = Math.max(1, Date.now() - startedAt);
        showModelTestResult({
            type: "error",
            title: `连接失败 · ${config.name} · 耗时 ${elapsedMs} ms`,
            body: error.message,
            hint: buildTestErrorHint(error),
        });
    } finally {
        modelTest.disabled = !editingConfigId;
        modelTest.textContent = originalText;
    }
}


modelBaseUrl.addEventListener("input", () => {
    if (
        consentedEndpointOrigin
        && endpointOrigin(modelBaseUrl.value.trim()) !== consentedEndpointOrigin
    ) {
        allowPageScreenshots.checked = false;
    }
});


toggleApiKeyButton?.addEventListener("click", () => {
    const showing = modelApiKey.type === "text";
    modelApiKey.type = showing ? "password" : "text";
    toggleApiKeyButton.textContent = showing ? "显示" : "隐藏";
});


modelPresetList?.addEventListener("click", (event) => {
    const chip = event.target.closest("[data-preset]");
    if (!chip) {
        return;
    }
    applyProviderPreset(chip.dataset.preset);
});


modelDuplicate?.addEventListener("click", duplicateCurrentConfig);


modelCreate.addEventListener("click", () => {
    fillModelForm();
    modelTestResult.hidden = true;
    modelConfigName.focus();
});


modelCancelEdit.addEventListener("click", () => {
    const active = modelConfigs.find((config) => config.is_active);
    fillModelForm(active ?? modelConfigs[0] ?? null);
    modelTestResult.hidden = true;
});


modelForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearModelMessage();
    modelSave.disabled = true;
    const payload = {
        name: modelConfigName.value.trim(),
        base_url: modelBaseUrl.value.trim(),
        model_name: modelName.value.trim(),
        timeout_seconds: Number(modelTimeoutSeconds.value),
        allow_page_screenshots: allowPageScreenshots.checked,
    };
    if (modelApiKey.value.trim()) {
        payload.api_key = modelApiKey.value.trim();
    }
    try {
        const saved = await requestModelJson(
            editingConfigId
                ? `/api/model-configs/${editingConfigId}`
                : "/api/model-configs",
            {
                method: editingConfigId ? "PUT" : "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(payload),
            }
        );
        await loadModelConfigs(saved.id);
        showModelMessage("模型配置已保存。", "success");
    } catch (error) {
        showModelMessage(error.message, "error");
    } finally {
        modelSave.disabled = false;
    }
});


modelTest.addEventListener("click", () => {
    const config = modelConfigs.find(
        (item) => item.id === editingConfigId
    );
    testModelConfig(config);
});


modelConfigList.addEventListener("click", async (event) => {
    const card = event.target.closest("[data-config-id]");
    if (!card) {
        return;
    }
    const config = modelConfigs.find(
        (item) => item.id === Number(card.dataset.configId)
    );
    if (!config) {
        return;
    }

    const button = event.target.closest("[data-config-action]");
    if (!button) {
        fillModelForm(config);
        modelTestResult.hidden = true;
        return;
    }

    const action = button.dataset.configAction;
    if (action === "edit") {
        fillModelForm(config);
        modelTestResult.hidden = true;
        return;
    }
    if (action === "test") {
        await testModelConfig(config);
        return;
    }

    button.disabled = true;
    try {
        if (action === "activate") {
            await requestModelJson(
                `/api/model-configs/${config.id}/activate`,
                {method: "POST"}
            );
            await loadModelConfigs(config.id);
            showModelMessage(`“${config.name}”已设为当前模型。`, "success");
        } else if (action === "delete") {
            if (!window.confirm(
                `确定删除模型配置“${config.name}”吗？本机保存的对应 API Key 也会移除。`
            )) {
                return;
            }
            await requestModelJson(
                `/api/model-configs/${config.id}`,
                {method: "DELETE"}
            );
            editingConfigId = null;
            modelTestResult.hidden = true;
            await loadModelConfigs();
            showModelMessage("模型配置已删除。", "success");
        }
    } catch (error) {
        showModelMessage(error.message, "error");
    } finally {
        button.disabled = false;
    }
});


loadModelConfigs();
