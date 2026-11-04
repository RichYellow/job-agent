(function exposeBossAdapter(root, factory) {
    const api = factory();
    root.JobPilotBossAdapter = api.JobPilotBossAdapter;
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
}(typeof globalThis !== "undefined" ? globalThis : this, function buildBossAdapter() {
    "use strict";

    const ADAPTER_VERSION = "1.0.0";
    const BOSS_SELECTORS = Object.freeze({
        root: [".job-detail-container", ".job-detail-box"],
        title: [".job-name", ".name h1"],
        company: [
            "a[ka='job-detail-company_custompage']",
            ".company-info .name",
            ".company-name",
        ],
        salary: [".job-salary", ".salary"],
        location: [".job-location", ".text-city"],
        experience: [".job-experience", ".job-primary .tag-list li:nth-child(1)"],
        education: [".job-degree", ".job-primary .tag-list li:nth-child(2)"],
        employment: [".job-type"],
        description: [".job-sec-text", ".job-detail-section .text"],
        requirements: [".job-keyword-list li", ".job-sec-text li"],
        login: [".login-wrap", ".login-register"],
        captcha: [".verify-wrap", "#captcha", ".captcha-container"],
        composer: [
            "textarea.chat-input",
            "textarea[placeholder*='消息']",
            "[contenteditable='true'][role='textbox']",
        ],
        sentMessage: [
            ".message-item.item-myself .text",
            ".chat-message.is-self .message-content",
        ],
    });

    function supports(url) {
        try {
            const parsed = new URL(url);
            return (
                parsed.protocol === "https:" &&
                parsed.hostname === "www.zhipin.com" &&
                (parsed.port === "" || parsed.port === "443") &&
                /^\/job_detail\/[A-Za-z0-9_-]+\.html$/.test(parsed.pathname)
            );
        } catch (_error) {
            return false;
        }
    }

    function cleanText(value, maxLength) {
        return String(value || "")
            .replace(/[\u0000-\u001F\u007F-\u009F\u200B-\u200D\uFEFF]/g, " ")
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, maxLength);
    }

    function isVisible(element) {
        if (!element || element.hidden) {
            return false;
        }
        if (element.getAttribute?.("aria-hidden") === "true") {
            return false;
        }
        const rect = element.getBoundingClientRect?.();
        return !rect || (rect.width > 0 && rect.height > 0);
    }

    function queryVisible(container, selectors) {
        const elements = [];
        for (const selector of selectors) {
            for (const element of container.querySelectorAll(selector)) {
                if (isVisible(element) && !elements.includes(element)) {
                    elements.push(element);
                }
            }
        }
        return elements;
    }

    function uniqueElement(container, selectors) {
        for (const selector of selectors) {
            const elements = queryVisible(container, [selector]);
            if (elements.length > 1) {
                return null;
            }
            if (elements.length === 1) {
                return elements[0];
            }
        }
        return null;
    }

    function uniqueText(container, selectors, maxLength) {
        const elements = queryVisible(container, selectors);
        if (elements.length !== 1) {
            return {
                value: null,
                confidence: elements.length ? "uncertain" : "missing",
            };
        }
        const value = cleanText(
            elements[0].innerText || elements[0].textContent,
            maxLength,
        );
        return {
            value: value || null,
            confidence: value ? "explicit" : "missing",
        };
    }

    function externalId(url) {
        if (!supports(url)) {
            return null;
        }
        return new URL(url).pathname.match(/^\/job_detail\/([A-Za-z0-9_-]+)\.html$/)?.[1] || null;
    }

    function rootElement(document) {
        return uniqueElement(document, BOSS_SELECTORS.root);
    }

    function pageIdentity(document, url) {
        const id = externalId(url);
        const jobRoot = rootElement(document);
        const title = jobRoot
            ? uniqueText(jobRoot, BOSS_SELECTORS.title, 200).value
            : null;
        if (!id) {
            return null;
        }
        return `boss:${id}|${encodeURIComponent(title || "missing-title")}`;
    }

    function parseSalary(value) {
        const match = value?.match(/(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)/);
        return match
            ? {salary_min: Number(match[1]), salary_max: Number(match[2])}
            : {salary_min: null, salary_max: null};
    }

    function inspect(document, url) {
        if (!supports(url)) {
            return {ok: false, waiting_reason: "unsupported_page"};
        }
        if (queryVisible(document, BOSS_SELECTORS.captcha).length) {
            return {ok: false, waiting_reason: "captcha_required"};
        }
        if (queryVisible(document, BOSS_SELECTORS.login).length) {
            return {ok: false, waiting_reason: "login_required"};
        }
        const jobRoot = rootElement(document);
        if (!jobRoot) {
            return {ok: false, waiting_reason: "job_fields_unavailable"};
        }

        const title = uniqueText(jobRoot, BOSS_SELECTORS.title, 200);
        const company = uniqueText(jobRoot, BOSS_SELECTORS.company, 200);
        if (!title.value || !company.value) {
            return {ok: false, waiting_reason: "job_fields_unavailable"};
        }
        const salary = uniqueText(jobRoot, BOSS_SELECTORS.salary, 100);
        const location = uniqueText(jobRoot, BOSS_SELECTORS.location, 200);
        const experience = uniqueText(jobRoot, BOSS_SELECTORS.experience, 100);
        const education = uniqueText(jobRoot, BOSS_SELECTORS.education, 100);
        const employment = uniqueText(jobRoot, BOSS_SELECTORS.employment, 100);
        const description = uniqueText(jobRoot, BOSS_SELECTORS.description, 20000);
        const requirements = queryVisible(jobRoot, BOSS_SELECTORS.requirements)
            .map((element) => cleanText(element.innerText || element.textContent, 500))
            .filter(Boolean)
            .slice(0, 50);
        const parsedSalary = parseSalary(salary.value);
        return {
            ok: true,
            snapshot: {
                adapter_key: "boss",
                adapter_version: ADAPTER_VERSION,
                source_url: url,
                external_id: externalId(url),
                captured_at: new Date().toISOString(),
                title: title.value,
                company: company.value,
                location: location.value,
                salary_text: salary.value,
                salary_min: parsedSalary.salary_min,
                salary_max: parsedSalary.salary_max,
                experience_level: experience.value,
                education_level: education.value,
                employment_type: employment.value,
                description: description.value,
                requirements,
                field_confidence: {
                    title: title.confidence,
                    company: company.confidence,
                    location: location.confidence,
                    salary_text: salary.confidence,
                    experience_level: experience.confidence,
                    education_level: education.confidence,
                    employment_type: employment.confidence,
                    description: description.confidence,
                },
            },
        };
    }

    function composerElements(document) {
        return queryVisible(document, BOSS_SELECTORS.composer).filter(
            (element) => !element.disabled && element.getAttribute?.("aria-disabled") !== "true",
        );
    }

    function composerValue(element) {
        return cleanText(
            element.isContentEditable ? element.textContent : element.value,
            500,
        );
    }

    function fillMessage(document, message) {
        const composers = composerElements(document);
        if (composers.length !== 1) {
            return {filled: false, reason: "composer_unavailable"};
        }
        const composer = composers[0];
        if (composer.isContentEditable) {
            composer.textContent = message;
        } else {
            composer.value = message;
        }
        composer.dispatchEvent(new Event("input", {bubbles: true}));
        composer.dispatchEvent(new Event("change", {bubbles: true}));
        return {filled: true};
    }

    function observeSubmission(
        document,
        expectedMessage,
        callback,
        createObserver = (handler) => new MutationObserver(handler),
    ) {
        let reported = false;
        const initialIdentity = pageIdentity(document, document.location?.href || "");
        const initialMatches = new Set(
            queryVisible(document, BOSS_SELECTORS.sentMessage).filter(
                (element) => cleanText(element.innerText || element.textContent, 500) === expectedMessage,
            ),
        );
        const check = () => {
            if (reported) {
                return;
            }
            if (pageIdentity(document, document.location?.href || "") !== initialIdentity) {
                return;
            }
            const matches = queryVisible(document, BOSS_SELECTORS.sentMessage).filter(
                (element) => (
                    !initialMatches.has(element) &&
                    cleanText(element.innerText || element.textContent, 500) === expectedMessage
                ),
            );
            const composers = composerElements(document);
            const draftStillPresent = composers.some(
                (element) => composerValue(element) === expectedMessage,
            );
            if (matches.length === 1 && !draftStillPresent) {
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
        return () => observer.disconnect();
    }

    return {
        BOSS_SELECTORS,
        JobPilotBossAdapter: {
            fillMessage,
            inspect,
            observeSubmission,
            pageIdentity,
            supports,
        },
    };
}));
