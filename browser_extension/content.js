(function initializeJobPilotContent() {
    if (globalThis.__jobPilotContentLoaded) {
        return;
    }
    globalThis.__jobPilotContentLoaded = true;

    let activeTaskId = null;
    let stopSubmissionObserver = null;

    function base64ToBytes(base64) {
        const binary = atob(base64);
        return Uint8Array.from(binary, (character) => character.charCodeAt(0));
    }

    async function loadFile(url, fileName) {
        const response = await chrome.runtime.sendMessage({
            type: "fetch_file",
            url,
        });
        if (!response?.ok) {
            throw new Error(response?.error || "简历文件下载失败");
        }
        return new File(
            [base64ToBytes(response.base64)],
            fileName,
            {type: response.contentType || "application/pdf"},
        );
    }

    async function emit(messageType, taskId, payload) {
        const response = await chrome.runtime.sendMessage({
            type: "content_event",
            messageType,
            taskId,
            payload,
        });
        if (!response?.ok) {
            throw new Error(response?.error || "浏览器事件发送失败");
        }
    }

    async function handleCommand(envelope) {
        if (!JobPilotMockAdapter.supports(window.location.href)) {
            await emit("tab_unavailable", envelope.task_id, {
                reason: "unsupported_navigation",
            });
            return;
        }
        if (envelope.message_type === "inspect_form") {
            await emit("form_inspected", envelope.task_id, {
                fields: JobPilotMockAdapter.inspect(document),
            });
            return;
        }
        if (envelope.message_type === "fill_form") {
            activeTaskId = envelope.task_id;
            const result = await JobPilotMockAdapter.fill(
                document,
                envelope.payload.actions || [],
                loadFile,
            );
            if (stopSubmissionObserver) {
                stopSubmissionObserver();
            }
            stopSubmissionObserver = JobPilotMockAdapter.observeSubmission(
                document,
                () => {
                    emit("submission_confirmed", activeTaskId, {
                        url: window.location.href,
                    }).catch(() => undefined);
                },
            );
            await emit("form_filled", envelope.task_id, {
                filled_fields: result.filled_fields,
                manual_fields: envelope.payload.manual_fields || [],
                errors: result.errors,
            });
        }
    }

    chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
        if (message.type !== "jobpilot_command") {
            return false;
        }
        handleCommand(message.envelope)
            .then(() => sendResponse({ok: true}))
            .catch((error) => {
                emit("task_error", message.envelope.task_id, {
                    code: "content_script_error",
                }).catch(() => undefined);
                sendResponse({ok: false, error: error.message});
            });
        return true;
    });
}());
