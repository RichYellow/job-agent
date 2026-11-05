const modelForm = document.getElementById("model-settings-form");
const modelConfigId = document.getElementById("model-config-id");
const modelConfigName = document.getElementById("model-config-name");
const modelBaseUrl = document.getElementById("model-base-url");
const modelName = document.getElementById("model-name");
const modelTimeoutSeconds = document.getElementById("model-timeout-seconds");
const modelApiKey = document.getElementById("model-api-key");
const allowPageScreenshots = document.getElementById("allow-page-screenshots");
const modelStatus = document.getElementById("model-config-status");
const modelMessage = document.getElementById("model-settings-message");
const modelSave = document.getElementById("model-save");
const modelTest = document.getElementById("model-test");
const modelCancelEdit = document.getElementById("model-cancel-edit");
const modelCreate = document.getElementById("model-create");
const modelConfigList = document.getElementById("model-config-list");
const modelFormMode = document.getElementById("model-form-mode");
const modelFormTitle = document.getElementById("model-form-title");
const modelFormDescription = document.getElementById("model-form-description");
const modelTestResult = document.getElementById("model-test-result");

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
        throw new Error(
            data?.detail ?? `请求失败，状态码：${response.status}`
        );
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


function showModelTestResult(message, type) {
    modelTestResult.textContent = message;
    modelTestResult.className = `model-test-result ${type}`;
    modelTestResult.hidden = false;
    modelTestResult.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
    });
}


function renderModelStatus(config = null) {
    if (!config) {
        modelStatus.className = "model-config-status incomplete";
        modelStatus.textContent = "新配置尚未保存";
        return;
    }
    const keyText = config.api_key_configured
        ? "API Key 已配置"
        : "API Key 未配置";
    const modelText = config.model_configured
        ? "模型已配置"
        : "模型未配置";
    modelStatus.className = `model-config-status ${
        config.configured ? "configured" : "incomplete"
    }`;
    modelStatus.textContent = `${keyText} · ${modelText}`;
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

    modelConfigList.innerHTML = modelConfigs.map((config) => `
        <article class="model-config-card ${config.is_active ? "is-active" : ""}" data-config-id="${config.id}">
            <div class="model-config-card-heading">
                <div>
                    <div class="model-config-card-title">
                        <strong>${escapeModelHtml(config.name)}</strong>
                        ${
                            config.is_active
                                ? '<span class="model-active-badge">当前使用</span>'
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
    `).join("");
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
    allowPageScreenshots.checked = Boolean(config?.allow_page_screenshots);
    consentedEndpointOrigin = config?.allow_page_screenshots
        ? endpointOrigin(config.base_url)
        : null;

    const isEditing = Boolean(config);
    modelFormMode.textContent = isEditing ? "EDIT MODEL" : "NEW MODEL";
    modelFormTitle.textContent = isEditing ? "编辑模型配置" : "新增模型配置";
    modelFormDescription.textContent = isEditing
        ? "保存后可以单独测试，也可以将其设为当前模型。"
        : "不同模型可以保存不同的接口地址、模型名称和 API Key。";
    modelSave.textContent = isEditing ? "保存修改" : "保存模型";
    modelTest.disabled = !isEditing;
    modelCancelEdit.hidden = !isEditing;
    clearModelMessage();
    renderModelStatus(config);
}


async function loadModelConfigs(selectConfigId = null) {
    try {
        modelConfigs = await requestModelJson("/api/model-configs");
        renderModelConfigList();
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
    modelTest.disabled = true;
    const originalText = modelTest.textContent;
    modelTest.textContent = "正在测试……";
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
        showModelTestResult(
            `${config.name} · ${result.model}：${result.reply}`,
            "success"
        );
    } catch (error) {
        showModelTestResult(
            `${config.name} 测试失败：${error.message}`,
            "error"
        );
    } finally {
        modelTest.disabled = false;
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


modelCreate.addEventListener("click", () => {
    fillModelForm();
    modelTestResult.hidden = true;
    modelConfigName.focus();
});


modelCancelEdit.addEventListener("click", () => {
    const active = modelConfigs.find((config) => config.is_active);
    fillModelForm(active ?? modelConfigs[0] ?? null);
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
    const button = event.target.closest("[data-config-action]");
    const card = event.target.closest("[data-config-id]");
    if (!button || !card) {
        return;
    }
    const config = modelConfigs.find(
        (item) => item.id === Number(card.dataset.configId)
    );
    if (!config) {
        return;
    }

    const action = button.dataset.configAction;
    if (action === "edit") {
        fillModelForm(config);
        modelForm.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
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
