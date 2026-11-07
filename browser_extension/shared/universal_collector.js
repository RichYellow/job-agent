(function exposeUniversalCollector(root, factory) {
    const api = factory();
    root.JobPilotUniversalCollector = api.JobPilotUniversalCollector;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildUniversalCollector() {
    "use strict";

    const COLLECTOR_VERSION = "1.1.0";
    const MAX_JSON_LD_LENGTH = 100000;
    const MAX_VISIBLE_TEXT = 30000;
    const MAX_HEADINGS = 12;
    const MAX_HEADING_LENGTH = 300;
    const EXCLUDED_TAGS = new Set([
        "SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "SVG", "CANVAS",
        "INPUT", "TEXTAREA", "SELECT", "OPTION",
    ]);
    const TRACKING_PARAMETERS = new Set([
        "fbclid", "gclid", "msclkid", "yclid", "mc_cid", "mc_eid",
        "securityid", "_security_check",
    ]);

    function cleanText(value, maxLength = MAX_VISIBLE_TEXT) {
        return String(value || "")
            .replace(/[\u0000-\u001F\u007F-\u009F\u200B-\u200D\uFEFF]/g, " ")
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, maxLength);
    }

    function supports(url) {
        try {
            const parsed = new URL(url);
            return (
                parsed.protocol === "https:" &&
                Boolean(parsed.hostname) &&
                parsed.username === "" &&
                parsed.password === ""
            );
        } catch (_error) {
            return false;
        }
    }

    function normalizeUrl(url) {
        const parsed = new URL(url);
        const siteTracking = parsed.hostname === "jobs.51job.com"
            ? new Set(["s", "t", "req"])
            : null;
        parsed.hash = "";
        for (const key of [...parsed.searchParams.keys()]) {
            const normalized = key.toLowerCase();
            if (
                normalized.startsWith("utm_") ||
                TRACKING_PARAMETERS.has(normalized) ||
                siteTracking?.has(normalized)
            ) {
                parsed.searchParams.delete(key);
            }
        }
        parsed.searchParams.sort();
        parsed.hostname = parsed.hostname.toLowerCase();
        return parsed.href;
    }

    function isJobPosting(value) {
        if (!value || typeof value !== "object" || Array.isArray(value)) {
            return false;
        }
        const types = Array.isArray(value["@type"])
            ? value["@type"]
            : [value["@type"]];
        return types.some((type) => String(type || "").toLowerCase() === "jobposting");
    }

    function collectPostings(value) {
        const postings = [];
        const stack = [value];
        let visited = 0;
        while (stack.length && visited < 1000 && postings.length < 20) {
            const current = stack.pop();
            visited += 1;
            if (isJobPosting(current)) {
                postings.push(current);
            }
            if (Array.isArray(current)) {
                for (const item of current) {
                    if (item && typeof item === "object") {
                        stack.push(item);
                    }
                }
            } else if (current && typeof current === "object") {
                for (const item of Object.values(current)) {
                    if (item && typeof item === "object") {
                        stack.push(item);
                    }
                }
            }
        }
        return postings;
    }

    function readJobPostings(document) {
        const postings = [];
        for (const script of document.querySelectorAll("script[type='application/ld+json']")) {
            const source = String(script.textContent || "").trim();
            if (!source || source.length > MAX_JSON_LD_LENGTH) {
                continue;
            }
            try {
                for (const posting of collectPostings(JSON.parse(source))) {
                    if (JSON.stringify(posting).length <= MAX_JSON_LD_LENGTH) {
                        postings.push(posting);
                    }
                }
            } catch (_error) {
                // Malformed public metadata is ignored; other evidence remains usable.
            }
        }
        return postings.slice(0, 20);
    }

    function isVisible(element) {
        if (!element || element.hidden || EXCLUDED_TAGS.has(element.tagName)) {
            return false;
        }
        if (element.getAttribute?.("aria-hidden") === "true") {
            return false;
        }
        const inlineStyle = element.style || {};
        if (inlineStyle.display === "none" || inlineStyle.visibility === "hidden") {
            return false;
        }
        const view = element.ownerDocument?.defaultView;
        const style = view?.getComputedStyle?.(element);
        if (style && (style.display === "none" || style.visibility === "hidden" || style.opacity === "0")) {
            return false;
        }
        const rect = element.getBoundingClientRect?.();
        return !rect || (rect.width > 0 && rect.height > 0);
    }

    function readHeadings(document) {
        const headings = [];
        for (const element of document.querySelectorAll("h1, h2, h3")) {
            if (!isVisible(element)) {
                continue;
            }
            const text = cleanText(element.innerText || element.textContent, MAX_HEADING_LENGTH);
            if (text && !headings.includes(text)) {
                headings.push(text);
            }
            if (headings.length >= MAX_HEADINGS) {
                break;
            }
        }
        return headings;
    }

    function firstVisibleText(document, selectors, maxLength) {
        for (const selector of selectors) {
            for (const element of document.querySelectorAll(selector)) {
                if (!isVisible(element)) {
                    continue;
                }
                const text = cleanText(
                    element.innerText || element.textContent,
                    maxLength,
                );
                if (text) {
                    return text;
                }
            }
        }
        return null;
    }

    function job51DetailId(url) {
        try {
            const parsed = new URL(url);
            if (
                parsed.protocol !== "https:" ||
                parsed.hostname !== "jobs.51job.com" ||
                (parsed.port !== "" && parsed.port !== "443") ||
                parsed.username ||
                parsed.password
            ) {
                return null;
            }
            return parsed.pathname.match(/\/(\d+)\.html$/)?.[1] || null;
        } catch (_error) {
            return null;
        }
    }

    function job51Requirements(description) {
        const match = description.match(
            /(?:任职要求|岗位要求|职位要求)[：:]?([\s\S]*)/,
        );
        if (!match) {
            return [];
        }
        const section = match[1].split(
            /(?:加分项|职能类别|关键字|工作地址|公司信息)/,
        )[0];
        return section
            .split(/[•·\u2022]|(?=\d+[.、])/)
            .map((item) => cleanText(item, 500))
            .filter((item) => item.length >= 2)
            .slice(0, 50);
    }

    function readJob51SiteJob(document, url) {
        const externalId = job51DetailId(url);
        if (!externalId) {
            return null;
        }
        const title = firstVisibleText(
            document,
            [".jTitle h1[title]", ".jTitle h1", ".tHeader.tHjob h1"],
            200,
        );
        const company = firstVisibleText(
            document,
            [
                "a.com_name p[title]",
                "a.com_name p",
                "a.com_name",
                ".cname a",
                ".cname",
            ],
            200,
        );
        const description = firstVisibleText(
            document,
            [".job-detail .job_msg", ".job_msg"],
            20000,
        );
        const requirements = description
            ? job51Requirements(description)
            : [];
        if (
            !title ||
            !company ||
            !description ||
            (description.length < 80 && !requirements.length)
        ) {
            return null;
        }

        const metadata = [];
        for (const selector of [
            ".cn .msg.ltype span",
            ".jtag span",
            ".cn .msg span",
        ]) {
            for (const element of document.querySelectorAll(selector)) {
                if (!isVisible(element)) {
                    continue;
                }
                const text = cleanText(
                    element.innerText || element.textContent,
                    100,
                );
                if (text && !metadata.includes(text)) {
                    metadata.push(text);
                }
            }
            if (metadata.length) {
                break;
            }
        }
        const classText = (className) => firstVisibleText(
            document,
            [`.cn .msg .${className}`, `.jtag .${className}`],
            100,
        );
        return {
            provider: "51job",
            external_id: externalId,
            title,
            company,
            location: classText("type_2") || metadata[0] || null,
            salary_text: firstVisibleText(
                document,
                [".jTitle strong", ".cn strong"],
                100,
            ),
            experience_level: classText("type_3") || metadata[1] || null,
            education_level: classText("type_4") || metadata[2] || null,
            employment_type: null,
            description,
            requirements,
        };
    }

    function readVisibleText(document) {
        const parts = [];
        const seen = new Set();
        let totalLength = 0;
        let truncated = false;
        for (const element of document.querySelectorAll("body *")) {
            if (!isVisible(element)) {
                continue;
            }
            let directText = "";
            if (element.childNodes && typeof element.childNodes[Symbol.iterator] === "function") {
                directText = [...element.childNodes]
                    .filter((node) => node?.nodeType === 3)
                    .map((node) => node.nodeValue || "")
                    .join(" ");
            }
            if (!directText && (!element.children || element.children.length === 0)) {
                directText = element.innerText || "";
            }
            const text = cleanText(directText);
            if (!text || seen.has(text)) {
                continue;
            }
            seen.add(text);
            const separatorLength = parts.length ? 1 : 0;
            const remaining = MAX_VISIBLE_TEXT - totalLength - separatorLength;
            if (remaining <= 0) {
                truncated = true;
                break;
            }
            parts.push(text.slice(0, remaining));
            totalLength += separatorLength + Math.min(text.length, remaining);
            if (text.length > remaining) {
                truncated = true;
                break;
            }
        }
        return {text: parts.join("\n"), truncated};
    }

    function collect(document, url, options = {}) {
        if (!supports(url)) {
            throw new Error("universal collector requires an HTTPS page");
        }
        const now = options.now || (() => new Date().toISOString());
        const visible = readVisibleText(document);
        const jobPostings = readJobPostings(document);
        const view = document.defaultView || globalThis;
        return {
            collector_version: COLLECTOR_VERSION,
            source_url: normalizeUrl(url),
            page_title: cleanText(document.title, 500),
            job_postings: jobPostings,
            site_job: jobPostings.length === 1
                ? null
                : readJob51SiteJob(document, url),
            headings: readHeadings(document),
            visible_text: visible.text,
            visible_text_truncated: visible.truncated,
            viewport: {
                width: Number(view?.innerWidth || document.documentElement?.clientWidth || 0),
                height: Number(view?.innerHeight || document.documentElement?.clientHeight || 0),
                device_pixel_ratio: Number(view?.devicePixelRatio || 1),
            },
            captured_at: now(),
        };
    }

    function organizationName(posting) {
        const organization = posting?.hiringOrganization;
        return cleanText(
            typeof organization === "string" ? organization : organization?.name,
            500,
        );
    }

    function requiresScreenshot(evidence) {
        const siteJob = evidence?.site_job;
        if (
            siteJob?.provider === "51job" &&
            siteJob.title &&
            siteJob.company &&
            (
                cleanText(siteJob.description, MAX_JSON_LD_LENGTH).length >= 80 ||
                siteJob.requirements?.length
            )
        ) {
            return false;
        }
        if (!evidence || evidence.job_postings?.length !== 1) {
            return true;
        }
        const posting = evidence.job_postings[0];
        const title = cleanText(posting.title, 500);
        const company = organizationName(posting);
        const description = cleanText(posting.description, MAX_JSON_LD_LENGTH);
        const sourceUrl = posting.url || evidence.source_url;
        return !(
            title && company && description.length >= 80 && supports(sourceUrl)
        );
    }

    function hashIdentity(value) {
        let hash = 2166136261;
        for (let index = 0; index < value.length; index += 1) {
            hash ^= value.charCodeAt(index);
            hash = Math.imul(hash, 16777619);
        }
        return (hash >>> 0).toString(16).padStart(8, "0");
    }

    const DYNAMIC_HEADING_MARKERS = [
        "广告", "推广", "倒计时", "在线", "推荐职位", "热门职位",
    ];
    const GENERIC_JOB_HEADINGS = new Set([
        "岗位详情", "招聘职位", "招聘信息", "职位描述", "职位详情",
    ]);

    function stableIdentityHeadings(headings) {
        const stable = [];
        for (const heading of headings || []) {
            const cleaned = cleanText(heading, MAX_HEADING_LENGTH);
            const folded = cleaned.toLowerCase();
            if (
                !cleaned ||
                DYNAMIC_HEADING_MARKERS.some((marker) => folded.includes(marker))
            ) {
                continue;
            }
            stable.push(cleaned);
            if (stable.length === 2) {
                break;
            }
        }
        return stable;
    }

    function stableIdentityText(value) {
        return cleanText(
            cleanText(value, 1200)
                .replace(/(?:刚刚活跃|今日活跃|本周活跃|在线|广告倒计时\s*\d+\s*秒)/g, " ")
                .replace(/\d+/g, "#"),
            1200,
        );
    }

    function pageIdentity(evidence) {
        const postingCore = (evidence?.job_postings || []).map((posting) => ({
            title: cleanText(posting.title, 500),
            company: organizationName(posting),
            identifier: cleanText(
                typeof posting.identifier === "object"
                    ? posting.identifier?.value
                    : posting.identifier,
                500,
            ),
        }));
        const stableHeadings = stableIdentityHeadings(evidence?.headings);
        const primaryHeading = stableHeadings.find(
            (heading) => !GENERIC_JOB_HEADINGS.has(heading),
        ) || "";
        const identityInput = JSON.stringify({
            url: evidence?.source_url || "",
            page_title: postingCore.length || primaryHeading
                ? ""
                : cleanText(evidence?.page_title, 500),
            primary_heading: primaryHeading,
            visible_core: postingCore.length || primaryHeading
                ? ""
                : stableIdentityText(evidence?.visible_text),
            postings: postingCore,
            site_job: postingCore.length
                ? null
                : {
                    provider: evidence?.site_job?.provider || "",
                    external_id: evidence?.site_job?.external_id || "",
                    title: evidence?.site_job?.title || "",
                    company: evidence?.site_job?.company || "",
                },
        });
        return `universal:${hashIdentity(identityInput)}`;
    }

    return {
        JobPilotUniversalCollector: Object.freeze({
            collectorVersion: COLLECTOR_VERSION,
            normalizeUrl,
            supports,
            collect,
            requiresScreenshot,
            pageIdentity,
        }),
    };
}));
