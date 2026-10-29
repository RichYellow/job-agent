import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const { JobPilotMockAdapter } = require("../adapters/mock.js");


class FakeElement {
    constructor({name, type = "text", tagName = "INPUT", required = false}) {
        this.name = name;
        this.type = type;
        this.tagName = tagName;
        this.required = required;
        this.value = "";
        this.files = [];
        this.hidden = true;
        this.dataset = {};
        this.events = [];
        this.clickCount = 0;
        this.labels = [{innerText: name}];
        this.options = [];
    }

    dispatchEvent(event) {
        this.events.push(event.type);
        return true;
    }

    click() {
        this.clickCount += 1;
    }
}


class FakeDocument {
    constructor(elements) {
        this.elements = elements;
        this.byId = new Map();
        this.documentElement = {};
        this.submitCount = 0;
    }

    querySelectorAll() {
        return this.elements;
    }

    querySelector(selector) {
        const name = selector.match(/\[name="(.+)"\]/)?.[1];
        return this.elements.find((element) => element.name === name) ?? null;
    }

    getElementById(id) {
        return this.byId.get(id) ?? null;
    }
}


test("adapter only supports the two local mock application URLs", () => {
    assert.equal(
        JobPilotMockAdapter.supports(
            "http://127.0.0.1:8000/ui/mock-application",
        ),
        true,
    );
    assert.equal(
        JobPilotMockAdapter.supports(
            "http://localhost:8000/ui/mock-application",
        ),
        true,
    );
    assert.equal(
        JobPilotMockAdapter.supports("http://127.0.0.1:8000/ui/jobs"),
        false,
    );
    assert.equal(
        JobPilotMockAdapter.supports("https://example.com/apply"),
        false,
    );
});


test("inspect returns stable field descriptors and marks manual fields", () => {
    const document = new FakeDocument([
        new FakeElement({name: "full_name", required: true}),
        new FakeElement({name: "work_authorization", type: "select", tagName: "SELECT", required: true}),
        new FakeElement({name: "resume", type: "file", required: true}),
        new FakeElement({name: "human_confirmation", type: "checkbox", required: true}),
        new FakeElement({name: "unknown_required", required: true}),
    ]);

    const fields = JobPilotMockAdapter.inspect(document);

    assert.deepEqual(
        fields.map((field) => ({
            name: field.name,
            type: field.type,
            required: field.required,
            manual: field.manual,
        })),
        [
            {name: "full_name", type: "text", required: true, manual: false},
            {name: "work_authorization", type: "select", required: true, manual: true},
            {name: "resume", type: "file", required: true, manual: false},
            {name: "human_confirmation", type: "checkbox", required: true, manual: true},
            {name: "unknown_required", type: "text", required: true, manual: true},
        ],
    );
});


test("fill uses input and change events without clicking or submitting", async () => {
    const name = new FakeElement({name: "full_name", required: true});
    const location = new FakeElement({
        name: "location",
        type: "select",
        tagName: "SELECT",
        required: true,
    });
    const submit = new FakeElement({name: "submit", type: "submit"});
    const document = new FakeDocument([name, location, submit]);

    const result = await JobPilotMockAdapter.fill(
        document,
        [
            {field_name: "full_name", action_type: "text", value: "测试用户"},
            {field_name: "location", action_type: "select", value: "重庆"},
        ],
        async () => {
            throw new Error("file loader should not run");
        },
    );

    assert.equal(name.value, "测试用户");
    assert.deepEqual(name.events, ["input", "change"]);
    assert.equal(location.value, "重庆");
    assert.deepEqual(location.events, ["input", "change"]);
    assert.equal(submit.clickCount, 0);
    assert.equal(document.submitCount, 0);
    assert.deepEqual(result, {filled_fields: ["full_name", "location"], errors: []});
});


test("fill reports file download failure without submitting", async () => {
    const resume = new FakeElement({name: "resume", type: "file", required: true});
    const document = new FakeDocument([resume]);

    const result = await JobPilotMockAdapter.fill(
        document,
        [{
            field_name: "resume",
            action_type: "file",
            file_url: "/api/resumes/1/pdf",
            file_name: "resume.pdf",
        }],
        async () => {
            throw new Error("download failed");
        },
    );

    assert.deepEqual(result, {
        filled_fields: [],
        errors: [{field_name: "resume", code: "file_upload_failed"}],
    });
    assert.equal(document.submitCount, 0);
});


test("submission observer reports visible success only once", () => {
    const document = new FakeDocument([]);
    const success = new FakeElement({name: "success"});
    document.byId.set("mock-success", success);
    let observerCallback;
    let disconnected = false;
    const createObserver = (callback) => {
        observerCallback = callback;
        return {
            observe() {},
            disconnect() {
                disconnected = true;
            },
        };
    };
    let calls = 0;

    const stop = JobPilotMockAdapter.observeSubmission(
        document,
        () => {
            calls += 1;
        },
        createObserver,
    );
    observerCallback();
    assert.equal(calls, 0);
    success.hidden = false;
    observerCallback();
    assert.equal(calls, 0);
    success.dataset.submissionStatus = "confirmed";
    observerCallback();
    observerCallback();

    assert.equal(calls, 1);
    stop();
    assert.equal(disconnected, true);
});
