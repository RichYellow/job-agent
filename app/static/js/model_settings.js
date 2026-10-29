const modelForm = document.getElementById("model-settings-form");
const modelBaseUrl = document.getElementById("model-base-url");
const modelName = document.getElementById("model-name");
const modelApiKey = document.getElementById("model-api-key");
const modelStatus = document.getElementById("model-config-status");
const modelMessage = document.getElementById("model-settings-message");
const modelSave = document.getElementById("model-save");
const modelTest = document.getElementById("model-test");
const modelTestResult = document.getElementById("model-test-result");

async function requestModelJson(url, options = {}) {
    const response = await fetch(url, options);
    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }
    if (!response.ok) {
        throw new Error(data?.detail ?? `请求失败，状态码：${response.status}`);
    }
    return data;
}

function renderModelStatus(config) {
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

async function loadModelConfig() {
    try {
        const config = await requestModelJson("/api/model-config");
        modelBaseUrl.value = config.base_url;
        modelName.value = config.model_name;
        renderModelStatus(config);
    } catch (error) {
        try {
            const status = await requestModelJson("/api/config/status");
            modelBaseUrl.value = status.base_url ?? "";
            modelName.value = status.model ?? "";
            renderModelStatus({
                ...status,
                model_configured: Boolean(status.model_configured),
            });
            modelMessage.textContent = "尚未初始化数据库配置，保存后将自动创建。";
            modelMessage.className = "form-message warning";
        } catch {
            modelMessage.textContent = error.message;
            modelMessage.className = "form-message error";
        }
    }
}

modelForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    modelSave.disabled = true;
    modelMessage.textContent = "";
    const payload = {
        base_url: modelBaseUrl.value.trim(),
        model_name: modelName.value.trim(),
    };
    if (modelApiKey.value.trim()) {
        payload.api_key = modelApiKey.value.trim();
    }
    try {
        const config = await requestModelJson("/api/model-config", {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });
        modelApiKey.value = "";
        renderModelStatus(config);
        modelMessage.textContent = "模型配置已保存";
        modelMessage.className = "form-message success";
    } catch (error) {
        modelMessage.textContent = error.message;
        modelMessage.className = "form-message error";
    } finally {
        modelSave.disabled = false;
    }
});

modelTest.addEventListener("click", async () => {
    modelTest.disabled = true;
    modelTest.textContent = "正在测试……";
    modelTestResult.hidden = true;
    try {
        const result = await requestModelJson("/api/llm/test", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                message: "你好，请回复：JobPilot 模型连接成功。",
            }),
        });
        modelTestResult.textContent = `${result.model}：${result.reply}`;
        modelTestResult.className = "model-test-result success";
        modelTestResult.hidden = false;
    } catch (error) {
        modelTestResult.textContent = error.message;
        modelTestResult.className = "model-test-result error";
        modelTestResult.hidden = false;
    } finally {
        modelTest.disabled = false;
        modelTest.textContent = "测试连接";
    }
});

loadModelConfig();
