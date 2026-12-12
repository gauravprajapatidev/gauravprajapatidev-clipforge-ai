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

  const projectRow = page.getByRole("button", { name: new RegExp(originalName) });
  await expect(projectRow).toBeVisible();
  await projectRow.click();
  await page.locator('input[name="name"]').fill(updatedName);
  await page.locator("textarea[name=description]").fill("Updated in the browser");
  await page.locator("select[name=status]").selectOption("ARCHIVED");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(page.getByRole("button", { name: new RegExp(updatedName) })).toBeVisible();

  await page.getByRole("button", { name: "Record job" }).click();
  const jobHistory = page.locator('section[aria-labelledby="jobs-title"]');
  const jobRow = jobHistory.locator("li").filter({ hasText: updatedName });
  await expect(jobRow.getByText("pending", { exact: true })).toBeVisible();
  await jobRow.getByRole("button", { name: "Cancel" }).click();
  await expect(jobRow.getByText("cancelled", { exact: true })).toBeVisible();

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete selected project" }).click();
  await expect(page.getByRole("button", { name: new RegExp(updatedName) })).toHaveCount(0);
  await expect(jobRow).toHaveCount(0);
});

test("shows a useful message when the local API is unavailable", async ({ page }) => {
  await page.route("**/api/v1/dashboard", (route) => route.abort());
  await page.goto("/");
  await expect(page.locator(".feedback-error")).toContainText("Cannot reach the local API");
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
    buffer: Buffer.from([0, 0, 0, 24, 102, 116, 121, 112, 105, 115, 111, 109, 1, 2, 3, 4])
  });
  await page.getByRole("button", { name: "Upload locally" }).click();
  await expect(page.getByText("ready", { exact: true })).toBeVisible();
  await expect(page.getByText("acceptance.mp4")).toBeVisible();

  await page.getByLabel("Import from a video URL").fill("http://127.0.0.1/video.mp4");
  await page.getByRole("button", { name: "Import URL" }).click();
  await expect(page.locator(".feedback-error")).toContainText("Only public HTTPS video URLs");

  page.once("dialog", (dialogEvent) => dialogEvent.accept());
  await page.getByRole("button", { name: "Delete selected project" }).click();
  await expect(page.getByRole("button", { name: new RegExp(projectName) })).toHaveCount(0);
});
