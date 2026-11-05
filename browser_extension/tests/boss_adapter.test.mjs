import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const { JobPilotBossAdapter } = require("../adapters/boss.js");


class FakeElement {
    constructor(text = "", options = {}) {
        this.innerText = text;
        this.textContent = text;
        this.value = options.value || "";
        this.hidden = Boolean(options.hidden);
        this.disabled = Boolean(options.disabled);
        this.isContentEditable = Boolean(options.contentEditable);
        this.events = [];
        this.clickCount = 0;
        this.dataset = options.dataset || {};
        this.attributes = options.attributes || {};
        this.selectorMap = options.selectorMap || new Map();
    }

    querySelectorAll(selector) {
        return this.selectorMap.get(selector) || [];
    }

    getAttribute(name) {
        return this.attributes[name] ?? null;
    }

    getBoundingClientRect() {
        return this.hidden
            ? {width: 0, height: 0}
            : {width: 100, height: 20};
    }

    dispatchEvent(event) {
        this.events.push(event.type);
        return true;
    }

    click() {
        this.clickCount += 1;
    }
}


class FakeDocument extends FakeElement {
    constructor(selectorMap = new Map(), url = "https://www.zhipin.com/job_detail/abc123.html") {
        super("", {selectorMap});
        this.documentElement = {};
        this.location = {href: url};
    }
}


function completeDocument() {
    const root = new FakeElement("", {selectorMap: new Map([
        [".job-name", [new FakeElement("AI\u0000 Agent 开发工程师")]],
        [".company-info .name", [new FakeElement("示例科技")]],
        [".job-salary", [new FakeElement("20-30K")]],
        [".job-location", [new FakeElement("杭州")]],
        [".job-experience", [new FakeElement("3-5年")]],
        [".job-degree", [new FakeElement("本科")]],
        [".job-type", [new FakeElement("全职")]],
        [".job-sec-text", [new FakeElement("负责智能体产品开发。")]],
        [".job-keyword-list li", [new FakeElement("Python"), new FakeElement("LLM")]],
    ])});
    return new FakeDocument(new Map([
        [".job-detail-container", [root]],
    ]));
}


test("supports only confirmed HTTPS BOSS job-detail pages", () => {
    assert.equal(JobPilotBossAdapter.supports("https://www.zhipin.com/job_detail/abc123.html"), true);
    for (const url of [
        "http://www.zhipin.com/job_detail/abc123.html",
        "https://zhipin.com/job_detail/abc123.html",
        "https://www.zhipin.com/",
        "https://www.zhipin.com/web/geek/job",
        "https://www.zhipin.com/web/user/?ka=header-login",
        "https://www.zhipin.com/job_detail/abc123.html/captcha",
        "https://www.zhipin.com.evil.example/job_detail/abc123.html",
    ]) {
        assert.equal(JobPilotBossAdapter.supports(url), false, url);
    }
});


test("page identity changes with external ID or visible title", () => {
    const first = completeDocument();
    const changedTitle = completeDocument();
    changedTitle.querySelectorAll(".job-detail-container")[0]
        .selectorMap.set(".job-name", [new FakeElement("Python 开发工程师")]);

    assert.match(JobPilotBossAdapter.pageIdentity(first, first.location.href), /^boss:abc123\|/);
    assert.notEqual(
        JobPilotBossAdapter.pageIdentity(first, first.location.href),
        JobPilotBossAdapter.pageIdentity(changedTitle, changedTitle.location.href),
    );
    assert.notEqual(
        JobPilotBossAdapter.pageIdentity(first, first.location.href),
        JobPilotBossAdapter.pageIdentity(first, "https://www.zhipin.com/job_detail/xyz789.html"),
    );
});


test("inspect returns a sanitized normalized visible snapshot", () => {
    const document = completeDocument();
    const result = JobPilotBossAdapter.inspect(document, document.location.href);

    assert.equal(result.ok, true);
    assert.equal(result.snapshot.adapter_key, "boss");
    assert.equal(result.snapshot.external_id, "abc123");
    assert.equal(result.snapshot.title, "AI Agent 开发工程师");
    assert.equal(result.snapshot.company, "示例科技");
    assert.equal(result.snapshot.salary_min, 20);
    assert.equal(result.snapshot.salary_max, 30);
    assert.deepEqual(result.snapshot.requirements, ["Python", "LLM"]);
    assert.equal(result.snapshot.field_confidence.title, "explicit");
    const serialized = JSON.stringify(result.snapshot).toLowerCase();
    assert.equal(serialized.includes("cookie"), false);
    assert.equal(serialized.includes("<script"), false);
});


test("inspect prefers the outer job container when a detail box is nested inside", () => {
    const document = completeDocument();
    document.selectorMap.set(".job-detail-box", [new FakeElement("职位描述卡片")]);

    const result = JobPilotBossAdapter.inspect(document, document.location.href);

    assert.equal(result.ok, true);
    assert.equal(result.snapshot.title, "AI Agent 开发工程师");
    assert.equal(result.snapshot.company, "示例科技");
});


test("inspect reads the company from the current BOSS tracking link", () => {
    const document = completeDocument();
    const root = document.querySelectorAll(".job-detail-container")[0];
    root.selectorMap.set(".company-info .name", []);
    root.selectorMap.set(
        "a[ka='job-detail-company_custompage']",
        [new FakeElement("示例科技")],
    );

    const result = JobPilotBossAdapter.inspect(document, document.location.href);

    assert.equal(result.ok, true);
    assert.equal(result.snapshot.company, "示例科技");
});


test("inspect marks optional missing fields and rejects ambiguous critical fields", () => {
    const document = completeDocument();
    const root = document.querySelectorAll(".job-detail-container")[0];
    root.selectorMap.set(".job-salary", []);
    root.selectorMap.set(".job-experience", []);
    root.selectorMap.set(".job-degree", []);
    let result = JobPilotBossAdapter.inspect(document, document.location.href);
    assert.equal(result.snapshot.salary_text, null);
    assert.equal(result.snapshot.experience_level, null);
    assert.equal(result.snapshot.education_level, null);
    assert.equal(result.snapshot.field_confidence.salary_text, "missing");

    root.selectorMap.set(".job-name", [new FakeElement("岗位一"), new FakeElement("岗位二")]);
    result = JobPilotBossAdapter.inspect(document, document.location.href);
    assert.deepEqual(result, {ok: false, waiting_reason: "job_fields_unavailable"});
});


test("inspect reports login and captcha blockers", () => {
    const login = completeDocument();
    login.selectorMap.set(".login-wrap", [new FakeElement("登录")]);
    assert.deepEqual(JobPilotBossAdapter.inspect(login, login.location.href), {
        ok: false,
        waiting_reason: "login_required",
    });

    const captcha = completeDocument();
    captcha.selectorMap.set(".verify-wrap", [new FakeElement("请完成验证")]);
    assert.deepEqual(JobPilotBossAdapter.inspect(captcha, captcha.location.href), {
        ok: false,
        waiting_reason: "captcha_required",
    });
});


test("fillMessage requires one visible editable composer and never clicks", () => {
    const composer = new FakeElement("", {value: "old"});
    const sendButton = new FakeElement("发送");
    const document = new FakeDocument(new Map([
        ["textarea.chat-input", [composer]],
        ["button.send-message", [sendButton]],
    ]));

    assert.deepEqual(JobPilotBossAdapter.fillMessage(document, "精确消息"), {
        filled: true,
    });
    assert.equal(composer.value, "精确消息");
    assert.deepEqual(composer.events, ["input", "change"]);
    assert.equal(sendButton.clickCount, 0);

    assert.deepEqual(
        JobPilotBossAdapter.fillMessage(new FakeDocument(), "消息"),
        {filled: false, reason: "composer_unavailable"},
    );
    for (const unsafe of [
        new FakeElement("", {hidden: true}),
        new FakeElement("", {disabled: true}),
    ]) {
        assert.deepEqual(
            JobPilotBossAdapter.fillMessage(
                new FakeDocument(new Map([["textarea.chat-input", [unsafe]]])),
                "消息",
            ),
            {filled: false, reason: "composer_unavailable"},
        );
    }

    document.selectorMap.set("textarea.chat-input", [composer, new FakeElement("")]);
    assert.deepEqual(JobPilotBossAdapter.fillMessage(document, "不能填"), {
        filled: false,
        reason: "composer_unavailable",
    });
});


test("observeSubmission requires new unique sent evidence and cleared composer", () => {
    const composer = new FakeElement("", {value: "待发送消息"});
    const document = new FakeDocument(new Map([
        ["textarea.chat-input", [composer]],
        [".message-item.item-myself .text", []],
    ]));
    let observerCallback;
    const createObserver = (callback) => {
        observerCallback = callback;
        return {observe() {}, disconnect() {}};
    };
    let calls = 0;
    JobPilotBossAdapter.observeSubmission(
        document,
        "待发送消息",
        () => { calls += 1; },
        createObserver,
    );

    document.selectorMap.set(
        ".message-item.item-myself .text",
        [new FakeElement("待发送消息")],
    );
    observerCallback();
    assert.equal(calls, 0, "draft still present is not success");
    composer.value = "";
    observerCallback();
    observerCallback();
    assert.equal(calls, 1);
});
