const mockForm = document.getElementById("mock-application-form");
const mockBack = document.getElementById("mock-back");
const mockNext = document.getElementById("mock-next");
const mockSubmit = document.getElementById("mock-submit");
const mockMessage = document.getElementById("mock-message");
const mockSuccess = document.getElementById("mock-success");
const mockSuccessDetail = document.getElementById("mock-success-detail");
let mockStep = 1;

function showMockStep(step) {
    mockStep = step;
    document.querySelectorAll("[data-form-step]").forEach((element) => {
        const active = Number(element.dataset.formStep) === step;
        element.hidden = !active;
        element.classList.toggle("active", active);
    });
    document.querySelectorAll("[data-progress-step]").forEach((element) => {
        element.classList.toggle(
            "active",
            Number(element.dataset.progressStep) <= step
        );
    });
    mockBack.hidden = step === 1;
    mockNext.hidden = step === 3;
    mockSubmit.hidden = step !== 3;
}

function currentStepIsValid() {
    const fields = document.querySelectorAll(
        `[data-form-step="${mockStep}"] input, ` +
        `[data-form-step="${mockStep}"] select, ` +
        `[data-form-step="${mockStep}"] textarea`
    );
    return Array.from(fields).every((field) => field.reportValidity());
}

mockNext.addEventListener("click", () => {
    if (currentStepIsValid()) {
        showMockStep(mockStep + 1);
    }
});

mockBack.addEventListener("click", () => {
    showMockStep(mockStep - 1);
});

mockForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!currentStepIsValid()) {
        return;
    }
    mockSubmit.disabled = true;
    mockSubmit.textContent = "提交中……";
    mockMessage.textContent = "";
    try {
        const response = await fetch("/api/mock-application/submit", {
            method: "POST",
            body: new FormData(mockForm),
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail ?? "模拟提交失败");
        }
        mockForm.hidden = true;
        mockSuccess.dataset.submissionStatus = "confirmed";
        mockSuccess.hidden = false;
        mockSuccessDetail.textContent =
            `${data.candidate} · ${data.resume_filename}`;
    } catch (error) {
        mockMessage.textContent = error.message;
        mockMessage.className = "form-message error";
        mockSubmit.disabled = false;
        mockSubmit.textContent = "提交模拟申请";
    }
});

showMockStep(1);
