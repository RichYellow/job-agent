import assert from "node:assert/strict";
import {createRequire} from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const {JobPilotUniversalCollector} = require("../shared/universal_collector.js");


class FakeElement {
    constructor(text = "", options = {}) {
        this.innerText = text;
        this.textContent = text;
        this.tagName = (options.tagName || "DIV").toUpperCase();
        this.hidden = Boolean(options.hidden);
        this.value = options.value || "";
        this.attributes = options.attributes || {};
        this.style = options.style || {};
        this.children = options.children || [];
        this.childNodes = options.childNodes || [];
    }

    getAttribute(name) {
        return this.attributes[name] ?? null;
    }

    getBoundingClientRect() {
        return this.hidden ? {width: 0, height: 0} : {width: 100, height: 20};
    }
}


class FakeDocument {
    constructor({title = "招聘", scripts = [], headings = [], elements = []} = {}) {
        this.title = title;
        this.scripts = scripts.map((text) => new FakeElement(text, {tagName: "SCRIPT"}));
        this.headings = headings.map((text) => new FakeElement(text, {tagName: "H1"}));
        this.elements = elements;
        this.documentElement = {clientWidth: 1440, clientHeight: 900};
        this.defaultView = {innerWidth: 1440, innerHeight: 900};
    }

    querySelectorAll(selector) {
        if (selector === "script[type='application/ld+json']") {
            return this.scripts;
        }
        if (selector === "h1, h2, h3") {
            return this.headings;
        }
        if (selector === "body *") {
            return this.elements;
        }
        return [];
    }
}


function posting(overrides = {}) {
    return {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        title: "Python 开发工程师",
        hiringOrganization: {name: "示例科技"},
        description: "负责平台研发、系统设计、稳定性建设与团队协作。".repeat(4),
        url: "https://careers.example.com/jobs/123",
        ...overrides,
    };
}


function job51Posting(overrides = {}) {
    return {
        "@context": "http://schema.org",
        "@type": "JobPosting",
        "@id": "https://jobs.51job.com/beijing-dxq/173749205.html#jobposting",
        url: "https://jobs.51job.com/beijing-dxq/173749205.html",
        title: "AI人工智能实习生-G01174",
        identifier: {
            "@type": "PropertyValue",
            name: "51job",
            value: "173749205",
        },
        hiringOrganization: {
            "@type": "Organization",
            name: "上海福迈迪工程技术有限公司",
        },
        baseSalary: {
            "@type": "MonetaryAmount",
            currency: "CNY",
            value: {
                "@type": "QuantitativeValue",
                minValue: 2000,
                maxValue: 3500,
                unitText: "MONTH",
            },
        },
        educationRequirements: "本科",
        experienceRequirements: "无需经验",
        description: "职位概述\n负责企业内部的 AI 工具开发、流程调研和落地推广。\n任职要求\n熟悉 Python 和主流大模型工具。".repeat(3),
        skills: ["数据分析", "人工智能"],
        ...overrides,
    };
}


test("supports only ordinary HTTPS pages", () => {
    assert.equal(JobPilotUniversalCollector.supports("https://careers.example.com/jobs/123"), true);
    assert.equal(
        JobPilotUniversalCollector.supports(
            "https://jobs.51job.com/beijing-dxq/173749205.html",
        ),
        true,
    );
    for (const url of [
        "http://careers.example.com/jobs/123",
        "file:///tmp/job.html",
        "chrome://extensions",
        "https://user:password@example.com/job",
        "not a url",
    ]) {
        assert.equal(JobPilotUniversalCollector.supports(url), false, url);
    }
});


test("collects a 51job JobPosting without requesting a screenshot", () => {
    const sourceUrl = "https://jobs.51job.com/beijing-dxq/173749205.html?s=home&t=0_0&req=abc";
    const document = new FakeDocument({
        title: "AI人工智能实习生-G01174招聘 | 上海福迈迪工程技术有限公司 | 前程无忧",
        scripts: [JSON.stringify(job51Posting())],
        headings: ["AI人工智能实习生-G01174", "职位描述"],
        elements: [
            new FakeElement("AI人工智能实习生-G01174"),
            new FakeElement("上海福迈迪工程技术有限公司"),
            new FakeElement("负责企业内部 AI 工具开发"),
        ],
    });

    const evidence = JobPilotUniversalCollector.collect(document, sourceUrl);

    assert.equal(evidence.job_postings.length, 1);
    assert.equal(evidence.job_postings[0].identifier.value, "173749205");
    assert.equal(evidence.job_postings[0].baseSalary.value.minValue, 2000);
    assert.equal(evidence.site_job, null);
    assert.equal(JobPilotUniversalCollector.requiresScreenshot(evidence), false);
    assert.equal(
        JobPilotUniversalCollector.pageIdentity(evidence),
        "universal:1659868e",
    );
    assert.match(evidence.source_url, /^https:\/\/jobs\.51job\.com\//);
    assert.equal(evidence.source_url.includes("req=abc"), false);
    assert.equal(evidence.source_url.includes("s=home"), false);
    assert.equal(evidence.source_url.includes("t=0_0"), false);
});


test("uses the 51job DOM fallback when JSON-LD is unavailable", () => {
    const sourceUrl = "https://jobs.51job.com/beijing-dxq/173749205.html";
    const document = new FakeDocument({
        title: "AI人工智能实习生-G01174招聘 | 前程无忧",
    });
    const title = new FakeElement("AI人工智能实习生-G01174", {tagName: "H1"});
    const company = new FakeElement("上海福迈迪工程技术有限公司");
    const description = new FakeElement(
        "职位概述 负责企业内部 AI 工具开发。任职要求 • 熟悉 Python • 本科及以上学历",
    );
    const location = new FakeElement("北京-大兴区");
    const experience = new FakeElement("无需经验");
    const education = new FakeElement("本科");
    const salary = new FakeElement("2-3.5千");
    const elements = [
        title,
        company,
        description,
        location,
        experience,
        education,
        salary,
    ];
    const bySelector = {
        "body *": elements,
        "h1, h2, h3": [title],
        ".jTitle h1[title]": [title],
        ".jTitle h1": [title],
        "a.com_name p[title]": [company],
        "a.com_name p": [company],
        ".job-detail .job_msg": [description],
        ".job_msg": [description],
        ".cn .msg.ltype span": [location, experience, education],
        ".cn .msg .type_2": [location],
        ".cn .msg .type_3": [experience],
        ".cn .msg .type_4": [education],
        ".jTitle strong": [salary],
    };
    document.querySelectorAll = (selector) => bySelector[selector] || [];

    const evidence = JobPilotUniversalCollector.collect(document, sourceUrl);

    assert.equal(evidence.job_postings.length, 0);
    assert.equal(evidence.site_job.provider, "51job");
    assert.equal(evidence.site_job.external_id, "173749205");
    assert.equal(evidence.site_job.title, "AI人工智能实习生-G01174");
    assert.equal(evidence.site_job.company, "上海福迈迪工程技术有限公司");
    assert.equal(evidence.site_job.location, "北京-大兴区");
    assert.equal(evidence.site_job.experience_level, "无需经验");
    assert.equal(evidence.site_job.education_level, "本科");
    assert.equal(evidence.site_job.salary_text, "2-3.5千");
    assert.deepEqual(evidence.site_job.requirements, ["熟悉 Python", "本科及以上学历"]);
    assert.equal(JobPilotUniversalCollector.requiresScreenshot(evidence), false);
    assert.equal(
        JobPilotUniversalCollector.pageIdentity(evidence),
        "universal:063512c5",
    );
});


test("collects one complete deterministic JobPosting", () => {
    const document = new FakeDocument({
        title: "Python 开发工程师 - 示例科技",
        scripts: [JSON.stringify(posting())],
        headings: ["Python 开发工程师", "示例科技"],
        elements: [new FakeElement("公开职位描述")],
    });
    const evidence = JobPilotUniversalCollector.collect(
        document,
        "https://careers.example.com/jobs/123?utm_source=ad",
        {now: () => "2026-11-04T00:00:00.000Z"},
    );

    assert.equal(evidence.page_title, "Python 开发工程师 - 示例科技");
    assert.equal(evidence.job_postings.length, 1);
    assert.equal(evidence.job_postings[0].title, "Python 开发工程师");
    assert.deepEqual(evidence.headings, ["Python 开发工程师", "示例科技"]);
    assert.equal(evidence.viewport.width, 1440);
    assert.equal(evidence.captured_at, "2026-11-04T00:00:00.000Z");
    assert.equal(JobPilotUniversalCollector.requiresScreenshot(evidence), false);
});


test("ignores malformed and overlong JSON-LD and keeps multiple postings ambiguous", () => {
    const tooLong = JSON.stringify(posting({description: "x".repeat(120000)}));
    const graph = JSON.stringify({"@graph": [posting(), posting({title: "Go 开发工程师"})]});
    const evidence = JobPilotUniversalCollector.collect(
        new FakeDocument({scripts: ["{bad", tooLong, graph]}),
        "https://careers.example.com/jobs",
    );

    assert.equal(evidence.job_postings.length, 2);
    assert.equal(JobPilotUniversalCollector.requiresScreenshot(evidence), true);
});


test("visible evidence excludes hidden code and form values and truncates at 30000", () => {
    const document = new FakeDocument({
        elements: [
            new FakeElement("保留文本"),
            new FakeElement("隐藏机密", {hidden: true}),
            new FakeElement("脚本机密", {tagName: "SCRIPT"}),
            new FakeElement("样式机密", {tagName: "STYLE"}),
            new FakeElement("字段标签", {tagName: "INPUT", value: "用户私密值"}),
            new FakeElement("A".repeat(40000)),
        ],
    });
    const evidence = JobPilotUniversalCollector.collect(
        document,
        "https://careers.example.com/jobs/123",
    );

    assert.match(evidence.visible_text, /^保留文本/);
    assert.equal(evidence.visible_text.includes("隐藏机密"), false);
    assert.equal(evidence.visible_text.includes("脚本机密"), false);
    assert.equal(evidence.visible_text.includes("用户私密值"), false);
    assert.equal(evidence.visible_text.length, 30000);
    assert.equal(evidence.visible_text_truncated, true);
});


test("identity changes for SPA job headings but ignores timers ads and tracking", () => {
    const first = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["Python 开发工程师", "示例科技"],
            elements: [new FakeElement("广告倒计时 10 秒")],
        }),
        "https://careers.example.com/jobs/123?utm_source=a&ref=home&securityId=first&_security_check=1",
    );
    const timerChanged = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["Python 开发工程师", "示例科技"],
            elements: [new FakeElement("广告倒计时 9 秒")],
        }),
        "https://careers.example.com/jobs/123?utm_source=b&ref=home&securityId=second&_security_check=2",
    );
    const nextJob = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["Go 开发工程师", "另一家公司"],
        }),
        "https://careers.example.com/jobs/123?ref=home",
    );

    assert.equal(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(timerChanged),
    );
    assert.notEqual(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(nextJob),
    );
    assert.equal(JobPilotUniversalCollector.requiresScreenshot(first), true);
});


test("identity ignores dynamic page titles and secondary headings", () => {
    const first = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "Python 开发工程师 - 招聘",
            headings: ["Python 开发工程师", "职位描述"],
            elements: [new FakeElement("负责平台研发")],
        }),
        "https://careers.example.com/jobs/123",
    );
    const dynamicallyLoaded = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "Python 开发工程师 - 今日活跃",
            headings: ["Python 开发工程师", "竞争力分析"],
            elements: [new FakeElement("负责平台研发 最新活动")],
        }),
        "https://careers.example.com/jobs/123",
    );
    const nextJob = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "Python 开发工程师 - 今日活跃",
            headings: ["Go 开发工程师", "竞争力分析"],
            elements: [new FakeElement("负责 Go 服务")],
        }),
        "https://careers.example.com/jobs/123",
    );

    assert.equal(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(dynamicallyLoaded),
    );
    assert.notEqual(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(nextJob),
    );
});


test("visible evidence reads direct text once and excludes form descendants", () => {
    const wrapper = new FakeElement("岗位正文 私密选项", {
        children: [{}, {}],
        childNodes: [],
    });
    const description = new FakeElement("岗位正文", {
        childNodes: [{nodeType: 3, nodeValue: "岗位正文"}],
    });
    const select = new FakeElement("私密选项", {tagName: "SELECT"});
    const evidence = JobPilotUniversalCollector.collect(
        new FakeDocument({elements: [wrapper, description, select]}),
        "https://careers.example.com/jobs/123",
    );

    assert.equal(evidence.visible_text, "岗位正文");
    assert.equal(evidence.visible_text.includes("私密选项"), false);
});


test("identity detects ordinary-text SPA switches and ignores unrelated ad headings", () => {
    const first = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["广告 A", "招聘职位"],
            elements: [new FakeElement("Python 开发工程师 示例科技 负责平台研发")],
        }),
        "https://careers.example.com/jobs/current",
    );
    const adChanged = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["广告 B", "招聘职位"],
            elements: [new FakeElement("Python 开发工程师 示例科技 负责平台研发")],
        }),
        "https://careers.example.com/jobs/current",
    );
    const nextJob = JobPilotUniversalCollector.collect(
        new FakeDocument({
            title: "岗位详情",
            headings: ["广告 B", "招聘职位"],
            elements: [new FakeElement("Go 开发工程师 另一家公司 负责 Go 服务")],
        }),
        "https://careers.example.com/jobs/current",
    );

    assert.equal(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(adChanged),
    );
    assert.notEqual(
        JobPilotUniversalCollector.pageIdentity(first),
        JobPilotUniversalCollector.pageIdentity(nextJob),
    );
});
