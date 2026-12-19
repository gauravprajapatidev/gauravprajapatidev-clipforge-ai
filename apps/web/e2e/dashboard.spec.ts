import { expect, test } from "@playwright/test";

test("create, update, track a job, and delete a project", async ({ page }) => {
  const originalName = `E2E project ${Date.now()}`;
  const updatedName = `${originalName} revised`;

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await page.getByRole("button", { name: "New project" }).click();
  const dialog = page.getByRole("dialog", { name: "Create a project" });
  await dialog.getByLabel("Project name").fill(originalName);
  await dialog.getByLabel(/Description/).fill("Browser acceptance record");
  await dialog.getByRole("button", { name: "Create", exact: true }).click();

  const projectRow = page.getByRole("button", {
    name: new RegExp(originalName),
  });
  await expect(projectRow).toBeVisible();
  await projectRow.click();
  await page.locator('input[name="name"]').fill(updatedName);
  await page
    .locator("textarea[name=description]")
    .fill("Updated in the browser");
  await page.locator("select[name=status]").selectOption("ARCHIVED");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(
    page.getByRole("button", { name: new RegExp(updatedName) }),
  ).toBeVisible();

  await page.locator("#source-video").setInputFiles({
    name: "phase4-e2e.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from([
      0, 0, 0, 24, 102, 116, 121, 112, 105, 115, 111, 109, 1, 2, 3, 4,
    ]),
  });
  await page.getByRole("button", { name: "Upload locally" }).click();
  await expect(page.getByText("phase4-e2e.mp4")).toBeVisible();
  await page.getByRole("button", { name: "Find clips" }).click();
  const jobHistory = page.locator('section[aria-labelledby="jobs-title"]');
  const jobRow = jobHistory.locator("li").filter({ hasText: updatedName });
  await expect(jobRow.getByText("pending", { exact: true })).toBeVisible();
  await jobRow.getByRole("button", { name: "Cancel" }).click();
  await expect(jobRow.getByText("cancelled", { exact: true })).toBeVisible();

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete selected project" }).click();
  await expect(
    page.getByRole("button", { name: new RegExp(updatedName) }),
  ).toHaveCount(0);
  await expect(jobRow).toHaveCount(0);
});

test("loads, filters, sorts, and reviews persisted clip candidates", async ({
  page,
}) => {
  await page.goto("/");
  const library = page.locator('section[aria-labelledby="clip-library-title"]');
  const libraryClips = library.locator("ul > li");
  await expect(library.getByText("Clip library")).toBeVisible();
  await expect(libraryClips).toHaveCount(1);
  await expect(
    library.getByText("A different example shows why context matters."),
  ).toBeVisible();
  await expect(libraryClips.locator("video")).toHaveAttribute(
    "src",
    /\/api\/v1\/renders\/.+\/download$/,
  );
  await expect(library.getByRole("link", { name: "Download" })).toHaveAttribute(
    "href",
    /\/api\/v1\/renders\/.+\/download$/,
  );
  await library.getByRole("button", { name: "Select visible" }).click();
  const archiveDownloadPromise = page.waitForEvent("download");
  await library.getByRole("button", { name: "Download selected (1)" }).click();
  const archiveDownload = await archiveDownloadPromise;
  expect(archiveDownload.suggestedFilename()).toBe("clipforge-clips.zip");
  await expect(libraryClips).toHaveCount(1);
  await library.getByRole("button", { name: "Clear selection" }).click();
  await library
    .getByLabel("Filter clip library by project")
    .selectOption({ label: "Phase 4 Empty seed" });
  await expect(libraryClips).toHaveCount(0);
  await library.getByLabel("Filter clip library by project").selectOption("");
  await expect(libraryClips).toHaveCount(1);

  let exposeCompletedOutput = false;
  await page.route("**/api/v1/renders/library*", async (route) => {
    const response = await route.fetch();
    const payload = await response.json();
    if (exposeCompletedOutput) {
      payload.items.unshift({
        id: "e2e-completed-during-render",
        project_id: "e2e-project",
        project_name: "Phase 4 E2E seed",
        candidate_id: "e2e-candidate",
        transcript: "A newly completed clip appears in the library.",
        start_seconds: 10,
        end_seconds: 30,
        duration_seconds: 20,
        width: 1080,
        height: 1920,
        completed_at: new Date().toISOString(),
        file_size_bytes: 321,
        download_url: "/api/v1/renders/e2e-completed-during-render/download",
      });
      payload.total_count += 1;
    }
    await route.fulfill({ response, json: payload });
  });

  const jobHistory = page.locator('section[aria-labelledby="jobs-title"]');
  const jobRow = jobHistory
    .locator("li")
    .filter({ hasText: "Phase 4 E2E seed" });
  await expect(jobRow.getByText("completed", { exact: true })).toBeVisible();
  await expect(jobRow.getByText("Ranked clip candidates (3)")).toBeVisible();
  await expect(
    jobRow.getByText("A useful lesson begins with one clear question."),
  ).toBeVisible();

  const cards = jobRow.locator("ul > li");
  await expect(cards).toHaveCount(3);
  await cards.nth(0).getByRole("button", { name: "Keep" }).click();
  await expect(cards.nth(0).getByText("keep", { exact: true })).toBeVisible();
  await page.getByLabel("Render format").selectOption("1080x1080");
  const renderResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().includes("/renders"),
  );
  await cards.nth(0).getByRole("button", { name: "Render clip" }).click();
  await expect(cards.nth(0).getByText("Render · pending")).toBeVisible();
  const queuedRender = await renderResponse;
  expect(queuedRender.status()).toBe(202);
  expect((await queuedRender.json()).preferences.aspect_ratio).toBe("1:1");
  exposeCompletedOutput = true;
  await expect(
    cards.nth(0).getByText("Synthetic E2E render failure"),
  ).toBeVisible();
  const retryResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().endsWith("/retry"),
  );
  await cards.nth(0).getByRole("button", { name: "Retry render" }).click();
  const retriedRender = await retryResponse;
  expect(retriedRender.status()).toBe(202);
  expect((await retriedRender.json()).status).toBe("PENDING");
  await expect(cards.nth(0).getByText(/Render .* pending/)).toHaveCount(2);
  await expect(
    page.getByText("Retry queued. The original render attempt is preserved."),
  ).toBeVisible();
  await expect(
    library.getByText("A newly completed clip appears in the library."),
  ).toBeVisible();
  await cards.nth(1).getByRole("button", { name: "Discard" }).click();
  await expect(
    cards.nth(1).getByText("discard", { exact: true }),
  ).toBeVisible();

  await page.getByLabel("Candidate status").selectOption("KEEP");
  await expect(jobRow.getByText("Ranked clip candidates (1)")).toBeVisible();
  await expect(
    jobRow.getByText("A useful lesson begins with one clear question."),
  ).toBeVisible();
  await expect(
    jobRow.getByText("A different example shows why context matters."),
  ).toHaveCount(0);

  await page.getByLabel("Candidate status").selectOption("ALL");
  await page.getByLabel("Sort candidates").selectOption("start_seconds");
  await expect(cards.nth(0)).toContainText("0:05");

  await page.reload();
  const refreshed = page
    .locator('section[aria-labelledby="jobs-title"] li')
    .filter({ hasText: "Phase 4 E2E seed" });
  await expect(refreshed.getByText("keep", { exact: true })).toBeVisible();
  await expect(refreshed.getByText("discard", { exact: true })).toBeVisible();
});

test("shows empty and failed candidate-list states", async ({ page }) => {
  await page.goto("/");
  const jobHistory = page.locator('section[aria-labelledby="jobs-title"]');
  const emptyJob = jobHistory
    .locator("li")
    .filter({ hasText: "Phase 4 Empty seed" });
  await expect(
    emptyJob.getByText("No candidates met the ranking criteria."),
  ).toBeVisible();
  await page.route("**/jobs/*/clips", (route) =>
    route.fulfill({
      status: 500,
      body: JSON.stringify({ detail: "candidate store unavailable" }),
    }),
  );
  await page.reload();
  await expect(page.locator(".feedback-error")).toContainText(
    "candidate store unavailable",
  );
});

test("shows a useful message when the local API is unavailable", async ({
  page,
}) => {
  await page.route("**/api/v1/dashboard", (route) => route.abort());
  await page.goto("/");
  await expect(page.locator(".feedback-error")).toContainText(
    "Cannot reach the local API",
  );
});

test("uploads a local video and rejects a non-HTTPS URL", async ({ page }) => {
  const projectName = `Source intake ${Date.now()}`;
  await page.goto("/");
  await page.getByRole("button", { name: "New project" }).click();
  const dialog = page.getByRole("dialog", { name: "Create a project" });
  await dialog.getByLabel("Project name").fill(projectName);
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await page.getByRole("button", { name: new RegExp(projectName) }).click();

  await page.locator("#source-video").setInputFiles({
    name: "acceptance.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from([
      0, 0, 0, 24, 102, 116, 121, 112, 105, 115, 111, 109, 1, 2, 3, 4,
    ]),
  });
  await page.getByRole("button", { name: "Upload locally" }).click();
  await expect(page.getByText("ready", { exact: true })).toBeVisible();
  await expect(page.getByText("acceptance.mp4")).toBeVisible();

  await page
    .getByLabel("Import from a video URL")
    .fill("http://127.0.0.1/video.mp4");
  await page.getByRole("button", { name: "Import URL" }).click();
  await expect(page.locator(".feedback-error")).toContainText(
    "Only public HTTPS video URLs",
  );

  page.once("dialog", (dialogEvent) => dialogEvent.accept());
  await page.getByRole("button", { name: "Delete selected project" }).click();
  await expect(
    page.getByRole("button", { name: new RegExp(projectName) }),
  ).toHaveCount(0);
});

test("creates a manual clip without running AI discovery", async ({ page }) => {
  const projectName = `Manual clipping ${Date.now()}`;
  let renderCompleted = false;
  let manualSourceId = "manual-source";
  const renderId = "manual-e2e-render";

  await page.route("**/api/v1/sources/*/video", (route) =>
    route.fulfill({ status: 200, contentType: "video/mp4", body: Buffer.from([]) }),
  );
  await page.route("**/api/v1/sources/*/renders", async (route) => {
    const sourceId = route.request().url().split("/").at(-2) ?? "manual-source";
    manualSourceId = sourceId;
    const request = route.request().postDataJSON() as {
      start_seconds: number;
      end_seconds: number;
      width: number;
      height: number;
      aspect_ratio: string;
    };
    await route.fulfill({
      status: 202,
      json: {
        id: renderId,
        candidate_id: null,
        source_id: sourceId,
        start_seconds: request.start_seconds,
        end_seconds: request.end_seconds,
        status: "PENDING",
        preferences: {
          width: request.width,
          height: request.height,
          aspect_ratio: request.aspect_ratio,
          container: "mp4",
          video_codec: "h264",
          audio_codec: "aac",
        },
        file_size_bytes: null,
        duration_seconds: null,
        error_message: null,
        progress: 0,
        created_at: new Date().toISOString(),
        started_at: null,
        completed_at: null,
        download_url: null,
      },
    });
  });
  await page.route(`**/api/v1/renders/${renderId}`, async (route) => {
    await route.fulfill({
      status: 200,
      json: {
        id: renderId,
        candidate_id: null,
        source_id: manualSourceId,
        start_seconds: 4.5,
        end_seconds: 24.5,
        status: renderCompleted ? "COMPLETED" : "PENDING",
        preferences: { width: 1080, height: 1920, aspect_ratio: "9:16" },
        file_size_bytes: renderCompleted ? 1024 : null,
        duration_seconds: renderCompleted ? 20 : null,
        error_message: null,
        progress: renderCompleted ? 100 : 0,
        created_at: new Date().toISOString(),
        started_at: new Date().toISOString(),
        completed_at: renderCompleted ? new Date().toISOString() : null,
        download_url: renderCompleted
          ? `/api/v1/renders/${renderId}/download`
          : null,
      },
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "New project" }).click();
  const dialog = page.getByRole("dialog", { name: "Create a project" });
  await dialog.getByLabel("Project name").fill(projectName);
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await page.getByRole("button", { name: new RegExp(projectName) }).click();

  await page.locator("#source-video").setInputFiles({
    name: "manual-source.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from([
      0, 0, 0, 24, 102, 116, 121, 112, 105, 115, 111, 109, 1, 2, 3, 4,
    ]),
  });
  await page.getByRole("button", { name: "Upload locally" }).click();
  await expect(page.getByText("manual-source.mp4")).toBeVisible();
  await page.getByRole("button", { name: "Create clip manually" }).click();

  await expect(page.getByText("Maximum 180 seconds.")).toBeVisible();
  await page.getByLabel("Start (seconds)").fill("4.5");
  await page.getByLabel("End (seconds)").fill("24.5");
  const renderResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().includes("/sources/") &&
      response.url().endsWith("/renders"),
  );
  await page.getByRole("button", { name: "Render selected segment" }).click();
  const queued = await renderResponse;
  expect(queued.status()).toBe(202);
  const payload = queued.request().postDataJSON() as {
    start_seconds: number;
    end_seconds: number;
    aspect_ratio: string;
  };
  expect(payload.start_seconds).toBe(4.5);
  expect(payload.end_seconds).toBe(24.5);
  expect(payload.aspect_ratio).toBe("9:16");
  await expect(page.getByText("Render pending")).toBeVisible();

  renderCompleted = true;
  await expect(page.getByText("Render completed")).toBeVisible({ timeout: 5_000 });
  await expect(page.getByRole("link", { name: "Download MP4" })).toBeVisible();
});
