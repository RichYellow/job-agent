import assert from "node:assert/strict";
import {createRequire} from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const {
    matchesAuthorizedSender,
    prepareViewportCapture,
    shouldCaptureEvidence,
} = require("../shared/viewport_capture.js");


function captureHarness({width, height, sizes}) {
    const qualities = [];
    const drawCalls = [];
    class FakeCanvas {
        constructor(canvasWidth, canvasHeight) {
            this.width = canvasWidth;
            this.height = canvasHeight;
        }

        getContext() {
            return {
                drawImage: (...args) => drawCalls.push(args),
            };
        }

        async convertToBlob({type, quality}) {
            qualities.push({type, quality});
            return new Blob([new Uint8Array(sizes.shift())], {type});
        }
    }
    const bitmap = {width, height, closeCalled: false, close() { this.closeCalled = true; }};
    return {
        bitmap,
        drawCalls,
        qualities,
        options: {
            createImageBitmap: async () => bitmap,
            OffscreenCanvas: FakeCanvas,
            fetch: async () => ({blob: async () => new Blob(["source"], {type: "image/png"})}),
        },
    };
}


test("scales the longest viewport edge to at most 1600 pixels", async () => {
    const harness = captureHarness({width: 2400, height: 1200, sizes: [1000]});

    const result = await prepareViewportCapture("data:image/png;base64,AA==", harness.options);

    assert.equal(result.type, "image/jpeg");
    assert.equal(harness.drawCalls[0][3], 1600);
    assert.equal(harness.drawCalls[0][4], 800);
    assert.equal(harness.bitmap.closeCalled, true);
});


test("reduces quality within the byte limit then returns null when still too large", async () => {
    const withinLimit = captureHarness({
        width: 1000,
        height: 800,
        sizes: [2_000_000, 1_000_000],
    });
    const result = await prepareViewportCapture(
        "data:image/png;base64,AA==",
        withinLimit.options,
    );
    assert.equal(result.size, 1_000_000);
    assert.equal(withinLimit.qualities.length, 2);
    assert.ok(withinLimit.qualities[1].quality < withinLimit.qualities[0].quality);

    const tooLarge = captureHarness({
        width: 1000,
        height: 800,
        sizes: [2_000_000, 1_900_000, 1_800_000, 1_700_000],
    });
    assert.equal(
        await prepareViewportCapture("data:image/png;base64,AA==", tooLarge.options),
        null,
    );
});


test("decodes a Base64 image Data URL without fetch", async () => {
    const harness = captureHarness({width: 800, height: 600, sizes: [1000]});
    harness.options.fetch = async () => {
        throw new Error("CSP blocks fetch(data:)");
    };

    const result = await prepareViewportCapture(
        "data:image/png;base64,AA==",
        harness.options,
    );

    assert.equal(result.type, "image/jpeg");
});


test("rejects malformed non-image and non-Base64 Data URLs before bitmap creation", async () => {
    let bitmapCalls = 0;
    const options = {
        fetch: async () => ({
            blob: async () => new Blob(["source"], {type: "image/png"}),
        }),
        createImageBitmap: async () => {
            bitmapCalls += 1;
            return {width: 1, height: 1, close() {}};
        },
        OffscreenCanvas: class {
            getContext() {
                return {drawImage() {}};
            }

            async convertToBlob() {
                return new Blob(["jpeg"], {type: "image/jpeg"});
            }
        },
    };

    for (const dataUrl of [
        "data:image/png;base64,%%%",
        "data:text/plain;base64,QQ==",
        "data:image/png,raw-pixels",
    ]) {
        assert.equal(await prepareViewportCapture(dataUrl, options), null);
    }
    assert.equal(bitmapCalls, 0);
});


test("capture and extraction events stay bound to the authorized tab session", () => {
    assert.equal(shouldCaptureEvidence({requiresScreenshot: false}), false);
    assert.equal(shouldCaptureEvidence({requiresScreenshot: true}), true);
    assert.equal(matchesAuthorizedSender({
        senderTabId: 42,
        authorizedTabId: 42,
        eventTabSessionId: "tab-session-1",
        authorizedTabSessionId: "tab-session-1",
    }), true);
    assert.equal(matchesAuthorizedSender({
        senderTabId: 99,
        authorizedTabId: 42,
        eventTabSessionId: "tab-session-1",
        authorizedTabSessionId: "tab-session-1",
    }), false);
    assert.equal(matchesAuthorizedSender({
        senderTabId: 42,
        authorizedTabId: 42,
        eventTabSessionId: "stale-session",
        authorizedTabSessionId: "tab-session-1",
    }), false);
});
