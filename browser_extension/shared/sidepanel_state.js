(function exposeSidePanelState(root, factory) {
    const api = factory();
    root.JobPilotSidePanelState = api;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildSidePanelState() {
    "use strict";

    function deriveSidePanelState({connection, tab, task}) {
        if (!connection?.connected) {
            return "disconnected";
        }
        if (
            !tab ||
            (tab.collector_key !== "universal" && tab.adapter_key !== "boss")
        ) {
            return "unsupported_page";
        }
        if (!task) {
            return "ready";
        }
        if (task.status === "succeeded" && task.current_step === "submission_confirmed") {
            return "confirmed";
        }
        if (["failed", "cancelled"].includes(task.status)) {
            return "error";
        }
        if (task.status === "running") {
            if (task.current_step === "inspect_job") {
                return "reading";
            }
            if (["collect_job_page", "collecting_page"].includes(task.current_step)) {
                return "collecting_page";
            }
            if (task.current_step === "capturing_viewport") {
                return "capturing_viewport";
            }
            if (task.current_step === "extracting_job") {
                return "extracting_job";
            }
            if (task.current_step === "fill_message") {
                return "waiting_user";
            }
            return "analyzing";
        }
        if (task.status === "waiting_user") {
            if (task.current_step === "analysis_ready") {
                return "recommended";
            }
            if (task.current_step === "not_recommended") {
                return "not_recommended";
            }
            if (task.current_step === "needs_confirmation") {
                return "needs_confirmation";
            }
            if (task.current_step === "needs_job_confirmation") {
                return "needs_job_confirmation";
            }
            if (task.current_step === "not_a_job_page") {
                return "not_a_job_page";
            }
            if (task.current_step === "session_auth_required") {
                return "session_auth_required";
            }
            if (task.current_step === "vision_unavailable") {
                return "vision_unavailable";
            }
            if (task.current_step === "analysis_error") {
                return "analysis_error";
            }
            if (task.current_step === "collection_error") {
                return "collection_error";
            }
            if (task.current_step === "page_changed") {
                return "page_changed";
            }
            if (task.current_step === "review_before_submit") {
                return "filled";
            }
            return "waiting_user";
        }
        return "ready";
    }

    function availableActions(state, task) {
        if (state === "ready") {
            return ["analyze"];
        }
        if (state === "needs_job_confirmation") {
            return ["confirm_job"];
        }
        if (["vision_unavailable", "analysis_error", "not_a_job_page", "collection_error", "page_changed"].includes(state)) {
            return ["retry_analysis"];
        }
        if (["not_recommended", "needs_confirmation"].includes(state)) {
            return ["generate_message"];
        }
        if (
            state === "recommended" &&
            task?.draft?.analysis?.message_draft
        ) {
            return [task?.adapter_key ? "fill_message" : "copy_message"];
        }
        if (
            state === "waiting_user" &&
            task?.current_step === "composer_unavailable" &&
            task?.draft?.analysis?.message_draft &&
            (
                task.draft.analysis.recommended ||
                task.draft.analysis.overridden_by_user
            )
        ) {
            return [task?.adapter_key ? "fill_message" : "copy_message"];
        }
        return [];
    }

    function jobDetailsForPanel(task, panelState) {
        const proposed = task?.draft?.proposed_job;
        const summary = task?.draft?.job_summary;
        const job = proposed || summary || null;
        if (!job) {
            return {job: null, editable: false};
        }
        return {
            job,
            editable: panelState === "needs_job_confirmation" && Boolean(proposed),
        };
    }

    return {availableActions, deriveSidePanelState, jobDetailsForPanel};
}));
