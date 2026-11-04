(function exposeViewportCapture(root, factory) {
    const api = factory();
    root.JobPilotViewportCapture = api;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildViewportCapture() {
    "use strict";

    const DEFAULT_MAX_EDGE = 1600;
    const DEFAULT_MAX_BYTES = 1572864;
    const JPEG_QUALITIES = [0.86, 0.72, 0.58, 0.42];

    function matchesAuthorizedSender({
        senderTabId,
        authorizedTabId,
        eventTabSessionId,
        authorizedTabSessionId,
    }) {
        return Boolean(
            senderTabId &&
            senderTabId === authorizedTabId &&
            eventTabSessionId &&
            eventTabSessionId === authorizedTabSessionId
        );
    }

    function shouldCaptureEvidence({requiresScreenshot}) {
        return requiresScreenshot === true;
    }

    async function prepareViewportCapture(dataUrl, options = {}) {
        const maxEdge = options.maxEdge || DEFAULT_MAX_EDGE;
        const maxBytes = options.maxBytes || DEFAULT_MAX_BYTES;
        const fetchImpl = options.fetch || globalThis.fetch;
        const createBitmap = options.createImageBitmap || globalThis.createImageBitmap;
        const Canvas = options.OffscreenCanvas || globalThis.OffscreenCanvas;
        if (!fetchImpl || !createBitmap || !Canvas) {
            return null;
        }

        const sourceBlob = await (await fetchImpl(dataUrl)).blob();
        const bitmap = await createBitmap(sourceBlob);
        try {
            const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
            const width = Math.max(1, Math.round(bitmap.width * scale));
            const height = Math.max(1, Math.round(bitmap.height * scale));
            const canvas = new Canvas(width, height);
            const context = canvas.getContext("2d", {alpha: false});
            if (!context) {
                return null;
            }
            context.drawImage(bitmap, 0, 0, width, height);
            for (const quality of JPEG_QUALITIES) {
                const blob = await canvas.convertToBlob({
                    type: "image/jpeg",
                    quality,
                });
                if (blob.size <= maxBytes) {
                    return blob;
                }
            }
            return null;
        } finally {
            bitmap.close?.();
        }
    }

    return Object.freeze({
        matchesAuthorizedSender,
        prepareViewportCapture,
        shouldCaptureEvidence,
    });
}));
