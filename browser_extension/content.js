(function initializeJobPilotContent() {
    if (globalThis.__jobPilotContentLoaded) {
        return;
    }
    globalThis.__jobPilotContentLoaded = true;

    let activeTaskId = null;
    let stopSubmissionObserver = null;
    let stopPageObserver = null;
    let activePageIdentity = null;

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

    async function requestJobExtraction(envelope, collector, evidence) {
        const response = await chrome.runtime.sendMessage({
            type: "extract_job_page",
            taskId: envelope.task_id,
            tabSessionId: envelope.tab_session_id,
            pageIdentity: collector.pageIdentity(evidence),
            evidence,
        });
        if (!response?.ok) {
            const error = new Error(response?.error || "岗位页面提取失败");
            error.code = response?.error_code || "extraction_failed";
            throw error;
        }
    }

    function selectedAdapter() {
        if (
            typeof JobPilotBossAdapter !== "undefined" &&
            JobPilotBossAdapter.supports(window.location.href)
        ) {
            return {key: "boss", adapter: JobPilotBossAdapter};
        }
        if (
            typeof JobPilotMockAdapter !== "undefined" &&
            JobPilotMockAdapter.supports(window.location.href)
        ) {
            return {key: "mock", adapter: JobPilotMockAdapter};
        }
        return null;
    }

    function selectedCollector() {
        if (
            typeof JobPilotUniversalCollector !== "undefined" &&
            JobPilotUniversalCollector.supports(window.location.href)
        ) {
            return JobPilotUniversalCollector;
        }
        return null;
    }

    function trackBossPage(taskId, adapter) {
        if (stopPageObserver) {
            stopPageObserver();
        }
        activePageIdentity = adapter.pageIdentity(document, window.location.href);
        let reported = false;
        const observer = new MutationObserver(() => {
            const nextIdentity = adapter.pageIdentity(document, window.location.href);
            if (!reported && nextIdentity !== activePageIdentity) {
                reported = true;
                emit("page_changed", taskId, {
                    previous_page_identity: activePageIdentity,
                    page_identity: nextIdentity,
                    url: window.location.href,
                }).catch(() => undefined);
            }
        });
        observer.observe(document.documentElement, {
            attributes: true,
            childList: true,
            subtree: true,
        });
        stopPageObserver = () => observer.disconnect();
    }

    function trackUniversalPage(taskId, tabSessionId, collector, initialIdentity) {
        if (stopPageObserver) {
            stopPageObserver();
        }
        activePageIdentity = initialIdentity;
        let reported = false;
        let timer = null;
        const verify = () => {
            timer = null;
            if (reported) {
                return;
            }
            const evidence = collector.collect(document, window.location.href);
            const nextIdentity = collector.pageIdentity(evidence);
            if (nextIdentity !== activePageIdentity) {
                reported = true;
                chrome.runtime.sendMessage({
                    type: "job_page_identity_changed",
                    taskId,
                    tabSessionId,
                    previousPageIdentity: activePageIdentity,
                    pageIdentity: nextIdentity,
                    url: window.location.href,
                }).catch(() => undefined);
            }
        };
        const observer = new MutationObserver(() => {
            if (!reported && timer === null) {
                timer = setTimeout(verify, 150);
            }
        });
        observer.observe(document.documentElement, {
            attributes: true,
            childList: true,
            subtree: true,
        });
        stopPageObserver = () => {
            observer.disconnect();
            if (timer !== null) {
                clearTimeout(timer);
            }
        };
    }

    async function handleCommand(envelope) {
        if (envelope.message_type === "collect_job_page") {
            const collector = selectedCollector();
            if (!collector) {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: "unsupported_navigation",
                });
                return;
            }
            const evidence = collector.collect(
                document,
                window.location.href,
            );
            const pageIdentity = collector.pageIdentity(evidence);
            const operationAdapter = selectedAdapter();
            if (operationAdapter?.key !== "boss") {
                trackUniversalPage(
                    envelope.task_id,
                    envelope.tab_session_id,
                    collector,
                    pageIdentity,
                );
            }
            await requestJobExtraction(envelope, collector, evidence);
            return;
        }
        const selected = selectedAdapter();
        if (!selected) {
            await emit("tab_unavailable", envelope.task_id, {
                reason: "unsupported_navigation",
            });
            return;
        }
        if (envelope.message_type === "inspect_form") {
            if (selected.key !== "mock") {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: "adapter_mismatch",
                });
                return;
            }
            await emit("form_inspected", envelope.task_id, {
                fields: selected.adapter.inspect(document),
            });
            return;
        }
        if (envelope.message_type === "fill_form") {
            if (selected.key !== "mock") {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: "adapter_mismatch",
                });
                return;
            }
            activeTaskId = envelope.task_id;
            const result = await selected.adapter.fill(
                document,
                envelope.payload.actions || [],
                loadFile,
            );
            if (stopSubmissionObserver) {
                stopSubmissionObserver();
            }
            stopSubmissionObserver = selected.adapter.observeSubmission(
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
            return;
        }
        if (envelope.message_type === "inspect_job") {
            if (selected.key !== "boss") {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: "adapter_mismatch",
                });
                return;
            }
            const result = selected.adapter.inspect(
                document,
                window.location.href,
            );
            if (!result.ok) {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: result.waiting_reason,
                    url: window.location.href,
                });
                return;
            }
            activeTaskId = envelope.task_id;
            const pageIdentity = selected.adapter.pageIdentity(
                document,
                window.location.href,
            );
            trackBossPage(envelope.task_id, selected.adapter);
            await emit("job_inspected", envelope.task_id, {
                url: window.location.href,
                page_identity: pageIdentity,
                snapshot: result.snapshot,
            });
            return;
        }
        if (envelope.message_type === "fill_message") {
            if (selected.key !== "boss") {
                await emit("tab_unavailable", envelope.task_id, {
                    reason: "adapter_mismatch",
                });
                return;
            }
            const pageIdentity = selected.adapter.pageIdentity(
                document,
                window.location.href,
            );
            if (pageIdentity !== envelope.payload.page_identity) {
                await emit("page_changed", envelope.task_id, {
                    page_identity: pageIdentity,
                    url: window.location.href,
                });
                return;
            }
            const message = String(envelope.payload.message || "");
            const result = selected.adapter.fillMessage(document, message);
            if (result.filled) {
                if (stopSubmissionObserver) {
                    stopSubmissionObserver();
                }
                stopSubmissionObserver = selected.adapter.observeSubmission(
                    document,
                    message,
                    () => {
                        emit("submission_confirmed", envelope.task_id, {
                            url: window.location.href,
                            page_identity: pageIdentity,
                        }).catch(() => undefined);
                    },
                );
            }
            await emit("message_filled", envelope.task_id, {
                filled: result.filled,
                reason: result.reason || null,
                page_identity: pageIdentity,
            });
        }
    }

    chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.type === "jobpilot_ping") {
        sendResponse({ok: true});
        return false;
    }
        if (message.type === "jobpilot_verify_identity") {
            const collector = selectedCollector();
            if (!collector) {
                sendResponse({ok: false});
                return false;
            }
            const evidence = collector.collect(document, window.location.href);
            const pageIdentity = collector.pageIdentity(evidence);
            sendResponse({
                ok: true,
                matches: pageIdentity === message.pageIdentity,
                pageIdentity,
                url: window.location.href,
            });
            return false;
        }
        if (message.type !== "jobpilot_command") {
            return false;
        }
        handleCommand(message.envelope)
            .then(() => sendResponse({ok: true}))
            .catch((error) => {
                emit("task_error", message.envelope.task_id, {
                    code: error.code || "content_script_error",
                    message: error.message || null,
                }).catch(() => undefined);
                sendResponse({ok: false, error: error.message});
            });
        return true;
    });
}());
