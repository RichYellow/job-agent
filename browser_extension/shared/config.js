(() => {
    const serviceBaseUrl = "http://127.0.0.1:8000".replace(/\/+$/, "");
    globalThis.JobPilotConfig = Object.freeze({
        serviceBaseUrl,
        websocketBaseUrl: serviceBaseUrl.replace(/^http/, "ws"),
    });
})();
