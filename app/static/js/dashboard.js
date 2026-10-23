const refreshDashboardButton = document.querySelector(
    "#refresh-dashboard"
);

const dashboardCounts = {
    resumes: document.querySelector("#resume-count"),
    jobs: document.querySelector("#job-count"),
    matches: document.querySelector("#match-count"),
    applications: document.querySelector("#application-count"),
};

const dashboardEndpoints = {
    resumes: "/api/resumes",
    jobs: "/api/jobs",
    matches: "/api/job-matches",
    applications: "/api/job-applications",
};

async function loadDashboardCounts() {
    Object.values(dashboardCounts).forEach((element) => {
        element.textContent = "...";
    });

    const tasks = Object.entries(dashboardEndpoints).map(
        async ([name, endpoint]) => {
            try {
                const data = await requestJson(endpoint);
                const records = extractList(data);

                dashboardCounts[name].textContent = records.length;
            } catch (error) {
                dashboardCounts[name].textContent = "!";
                console.error(error);
            }
        }
    );

    await Promise.all(tasks);
}

refreshDashboardButton.addEventListener("click", async () => {
    refreshDashboardButton.disabled = true;
    refreshDashboardButton.textContent = "刷新中……";

    await Promise.all([
        checkSystemStatus(),
        loadDashboardCounts(),
    ]);

    refreshDashboardButton.disabled = false;
    refreshDashboardButton.textContent = "刷新数据";
});

loadDashboardCounts();