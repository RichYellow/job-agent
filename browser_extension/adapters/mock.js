(function exposeMockAdapter(root, factory) {
    const api = factory();
    root.JobPilotMockAdapter = api.JobPilotMockAdapter;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildMockAdapter() {
    "use strict";

    const SUPPORTED_HOSTS = new Set(["127.0.0.1", "localhost"]);
    const AUTO_FIELDS = new Set([
        "full_name",
        "email",
        "phone",
        "location",
        "portfolio",
        "github",
        "resume",
    ]);
    const MANUAL_FIELDS = new Set([
        "work_authorization",
        "sponsorship",
        "background_check",
        "non_compete",
        "declarations",
        "human_confirmation",
        "motivation",
    ]);

    function supports(url) {
        try {
            const parsed = new URL(url);
            return (
                parsed.protocol === "http:" &&
                SUPPORTED_HOSTS.has(parsed.hostname) &&
                parsed.port === "8000" &&
                parsed.pathname.replace(/\/$/, "") === "/ui/mock-application"
            );
        } catch (_error) {
            return false;
        }
    }

    function inspect(document) {
        return Array.from(
            document.querySelectorAll("input, select, textarea"),
        ).map((element) => {
            const name = element.name || "";
            const type = (
                element.type || element.tagName || "text"
            ).toLowerCase();
            const required = Boolean(element.required);
            return {
                name,
                type,
                label: (
                    element.labels?.[0]?.innerText ||
                    element.getAttribute?.("aria-label") ||
                    ""
                ).trim(),
                required,
                manual: (
                    MANUAL_FIELDS.has(name) ||
                    (required && !AUTO_FIELDS.has(name))
                ),
                options: element.tagName === "SELECT"
                    ? Array.from(element.options || []).map((option) => ({
                        value: option.value,
                        label: String(option.textContent || "").trim(),
                    }))
                    : [],
            };
        });
    }

    function findField(document, fieldName) {
        return Array.from(
            document.querySelectorAll("input, select, textarea"),
        ).find((element) => element.name === fieldName) || null;
    }

    function dispatchValueEvents(element) {
        element.dispatchEvent(new Event("input", {bubbles: true}));
        element.dispatchEvent(new Event("change", {bubbles: true}));
    }

    async function fill(document, actions, fileLoader) {
        const filledFields = [];
        const errors = [];
        for (const action of actions) {
            const element = findField(document, action.field_name);
            if (!element || MANUAL_FIELDS.has(action.field_name)) {
                continue;
            }
            if (action.action_type === "file") {
                try {
                    const file = await fileLoader(
                        action.file_url,
                        action.file_name,
                    );
                    if (typeof DataTransfer !== "undefined") {
                        const transfer = new DataTransfer();
                        transfer.items.add(file);
                        element.files = transfer.files;
                    } else {
                        element.files = [file];
                    }
                    dispatchValueEvents(element);
                    filledFields.push(action.field_name);
                } catch (_error) {
                    errors.push({
                        field_name: action.field_name,
                        code: "file_upload_failed",
                    });
                }
                continue;
            }
            if (!["text", "select"].includes(action.action_type)) {
                continue;
            }
            element.value = String(action.value ?? "");
            dispatchValueEvents(element);
            filledFields.push(action.field_name);
        }
        return {
            filled_fields: filledFields,
            errors,
        };
    }

    function observeSubmission(
        document,
        callback,
        createObserver = (handler) => new MutationObserver(handler),
    ) {
        let reported = false;
        const check = () => {
            const success = document.getElementById("mock-success");
            if (
                !reported &&
                success &&
                success.hidden === false &&
                success.dataset?.submissionStatus === "confirmed"
            ) {
                reported = true;
                callback();
            }
        };
        const observer = createObserver(check);
        observer.observe(document.documentElement, {
            attributes: true,
            childList: true,
            subtree: true,
        });
        check();
        return () => observer.disconnect();
    }

    return {
        JobPilotMockAdapter: {
            fill,
            inspect,
            observeSubmission,
            supports,
        },
    };
}));
