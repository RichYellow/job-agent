const answerProfileList = document.getElementById(
    "answer-profile-list"
);
const answerProfileMessage = document.getElementById(
    "answer-profile-message"
);

const answerFieldGroups = [
    {
        title: "基础联系方式",
        fields: [
            ["phone", "联系电话", "text", true],
            ["email", "邮箱", "email", true],
            ["location", "所在地", "text", true],
            ["portfolio", "作品集地址", "url", true],
            ["github", "GitHub 地址", "url", true],
        ],
    },
    {
        title: "求职偏好",
        fields: [
            ["expected_salary", "期望薪资", "number", true],
            ["available_date", "可入职日期", "date", true],
            ["relocation", "是否接受搬迁", "boolean", true],
            ["travel", "是否接受出差", "boolean", true],
        ],
    },
    {
        title: "工作资格与合规",
        fields: [
            ["work_authorization", "是否具备工作许可", "boolean", false],
            ["sponsorship", "是否需要签证支持", "boolean", false],
            ["background_check", "是否接受背景调查", "boolean", false],
            ["non_compete", "是否存在竞业限制", "boolean", false],
            ["declarations", "其他法律声明", "textarea", false],
        ],
    },
    {
        title: "开放问题",
        fields: [
            ["motivation", "求职动机", "textarea", false],
            ["strengths", "个人优势", "textarea", false],
        ],
    },
];

let answerProfiles = new Map();

const sensitivityLabels = {
    standard: "普通",
    personal: "个人信息",
    sensitive: "敏感",
    restricted: "逐次确认",
};

function escapeSettingsHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

async function requestSettingsJson(url, options = {}) {
    const response = await fetch(url, options);
    if (!response.ok) {
        let message = "请求失败";
        try {
            const data = await response.json();
            message = data.detail ?? message;
        } catch {
            message = `请求失败，状态码：${response.status}`;
        }
        throw new Error(message);
    }
    return response.status === 204 ? null : response.json();
}

function showAnswerMessage(message, type) {
    answerProfileMessage.textContent = message;
    answerProfileMessage.className =
        `form-message settings-message ${type}`;
}

function renderAnswerInput(fieldKey, inputType, answer) {
    const value = answer?.value_json;
    if (inputType === "boolean") {
        return `
            <select data-answer-input="${fieldKey}">
                <option value="">请选择</option>
                <option value="true" ${value === true ? "selected" : ""}>
                    是
                </option>
                <option value="false" ${value === false ? "selected" : ""}>
                    否
                </option>
            </select>
        `;
    }
    if (inputType === "textarea") {
        return `
            <textarea data-answer-input="${fieldKey}">${
                escapeSettingsHtml(value ?? "")
            }</textarea>
        `;
    }
    return `
        <input
            data-answer-input="${fieldKey}"
            type="${inputType}"
            value="${escapeSettingsHtml(value ?? "")}"
        >
    `;
}

function renderAnswerProfiles() {
    answerProfileList.innerHTML = answerFieldGroups.map((group) => `
        <section class="answer-group">
            <h3>${group.title}</h3>
            <div class="answer-grid">
                ${group.fields.map((field) => {
                    const [key, label, type, canAutoFill] = field;
                    const answer = answerProfiles.get(key);
                    return `
                        <article class="answer-card" data-field-key="${key}">
                            <div class="answer-card-header">
                                <strong>${label}</strong>
                                <span class="answer-sensitivity">
                                    ${
                                        sensitivityLabels[
                                            answer?.sensitivity
                                        ] ?? (
                                            canAutoFill ? "普通" : "敏感"
                                        )
                                    }
                                </span>
                            </div>
                            <label class="field">
                                <span>已确认答案</span>
                                ${renderAnswerInput(key, type, answer)}
                            </label>
                            <label class="answer-auto-fill">
                                <input
                                    type="checkbox"
                                    data-auto-fill="${key}"
                                    ${answer?.auto_fill_allowed ? "checked" : ""}
                                    ${canAutoFill ? "" : "disabled"}
                                >
                                ${
                                    canAutoFill
                                        ? "允许自动填写"
                                        : "敏感字段仅允许人工确认"
                                }
                            </label>
                            <div class="answer-actions">
                                <button
                                    class="button button-primary"
                                    type="button"
                                    data-answer-action="save"
                                >保存</button>
                                <button
                                    class="button button-secondary"
                                    type="button"
                                    data-answer-action="delete"
                                    ${answer ? "" : "disabled"}
                                >删除</button>
                            </div>
                        </article>
                    `;
                }).join("")}
            </div>
        </section>
    `).join("");
}

async function loadAnswerProfiles() {
    try {
        const answers = await requestSettingsJson(
            "/api/answer-profile"
        );
        answerProfiles = new Map(
            answers.map((answer) => [answer.field_key, answer])
        );
        renderAnswerProfiles();
    } catch (error) {
        answerProfileList.innerHTML = `
            <div class="list-error">${escapeSettingsHtml(error.message)}</div>
        `;
    }
}

answerProfileList.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-answer-action]");
    if (!button) {
        return;
    }
    const card = button.closest("[data-field-key]");
    const fieldKey = card?.dataset.fieldKey;
    const input = card?.querySelector("[data-answer-input]");
    if (!fieldKey || !input) {
        return;
    }

    button.disabled = true;
    try {
        if (button.dataset.answerAction === "delete") {
            if (!window.confirm("确定删除这条已确认答案吗？")) {
                return;
            }
            await requestSettingsJson(
                `/api/answer-profile/${fieldKey}`,
                {method: "DELETE"}
            );
            showAnswerMessage("答案已删除", "success");
        } else {
            if (input.value === "") {
                throw new Error("请先填写或选择答案");
            }
            let value = input.value;
            if (input.tagName === "SELECT") {
                value = input.value === "true";
            } else if (input.type === "number") {
                value = Number(input.value);
            }
            const autoFill = card.querySelector(
                "[data-auto-fill]"
            );
            await requestSettingsJson(
                `/api/answer-profile/${fieldKey}`,
                {
                    method: "PUT",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({
                        value,
                        auto_fill_allowed: Boolean(autoFill?.checked),
                    }),
                }
            );
            showAnswerMessage("答案已确认并保存", "success");
        }
        await loadAnswerProfiles();
    } catch (error) {
        showAnswerMessage(error.message, "error");
    } finally {
        button.disabled = false;
    }
});

loadAnswerProfiles();
