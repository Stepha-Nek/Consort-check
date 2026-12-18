import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "fixtures");
const fixture = (name: string) => path.join(fixtures, name);

/** Open the upload page and choose a file, as a user would. */
async function chooseFile(page: Page, name: string) {
  await page.goto("/check");
  await expect(page.getByRole("heading", { name: "Check a manuscript" })).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles(fixture(name));
}

/** Submit the form and wait for the report page; returns the check id from the URL. */
async function submit(page: Page): Promise<string> {
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await page.waitForURL(/\/check\/[^/]+$/);
  return page.url().split("/").pop()!;
}

test("uploading a Word paper produces a full report", async ({ page, request }) => {
  await chooseFile(page, "knee-pain-trial.docx");

  // The chosen file is shown before submitting, and it can be submitted.
  await expect(page.getByText("knee-pain-trial.docx")).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove file" })).toBeVisible();
  await expect(page.getByRole("radio", { name: /CONSORT 2025/ })).toBeChecked(); // the default version
  const id = await submit(page);

  // The report: what was checked, against which checklist, and the score.
  const header = page.getByRole("heading", { level: 1, name: /\d+ of \d+ passed/ });
  await expect(header).toBeVisible();
  await expect(page.getByText(/CONSORT 2025 · knee-pain-trial\.docx/)).toBeVisible();

  // What the page shows matches what the backend stored for this check.
  const check = await (await request.get(`/api/checks/${id}`)).json();
  expect(check.status).toBe("done");
  const s = check.summary;
  await expect(header).toHaveText(`${s.reported} of ${s.total - s.na} passed`);
  const counts = page.getByRole("list", { name: "Counts by status" });
  await expect(counts).toContainText(`${s.reported} Passed`);
  await expect(counts).toContainText(`${s.possible} Check`);
  await expect(counts).toContainText(`${s.not_found} Failed`);
  await expect(counts).toContainText(`${s.na} N/A`);

  // Every checklist item is listed, and the paper itself is rendered.
  const checklist = page.getByRole("region", { name: "Checklist" });
  await expect(checklist.getByRole("tab", { name: /All/ })).toContainText(String(s.total));
  await expect(checklist.getByRole("listitem")).toHaveCount(s.total);
  await expect(page.getByRole("region", { name: "Paper" }).getByText(/Exercise therapy versus usual care/).first()).toBeVisible();

  // The report survives a reload (deep link to /check/<id>).
  await page.reload();
  await expect(header).toBeVisible();
});

test("uploading a PDF paper with CONSORT 2010 selected", async ({ page }) => {
  await chooseFile(page, "knee-pain-trial.pdf");
  await page.getByRole("radio", { name: /CONSORT 2010/ }).check();
  await submit(page);

  await expect(page.getByRole("heading", { level: 1, name: /\d+ of \d+ passed/ })).toBeVisible();
  await expect(page.getByText(/CONSORT 2010 · knee-pain-trial\.pdf/)).toBeVisible();
});

test("the report can be downloaded as Word and PDF", async ({ page }) => {
  await chooseFile(page, "knee-pain-trial.docx");
  const id = await submit(page);
  await expect(page.getByRole("heading", { level: 1, name: /passed/ })).toBeVisible();

  for (const [button, ext, magic] of [
    ["Download checklist (DOCX)", "docx", "PK"], // a DOCX is a zip file
    ["Download (PDF)", "pdf", "%PDF"],
  ] as const) {
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: button }).click()]);
    expect(download.suggestedFilename()).toBe(`consort-check-${id}.${ext}`);
    const file = readFileSync((await download.path())!);
    expect(file.length).toBeGreaterThan(1000);
    expect(file.subarray(0, magic.length).toString()).toBe(magic);
  }
});

test("an uploaded paper can be deleted", async ({ page, request }) => {
  await chooseFile(page, "knee-pain-trial.docx");
  const id = await submit(page);
  await expect(page.getByRole("heading", { level: 1, name: /passed/ })).toBeVisible();

  await page.getByRole("button", { name: "Delete now" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Yes, delete" }).click();

  await expect(page).toHaveURL(/\/check$/);
  await expect(page.getByText("Your manuscript and report were deleted.")).toBeVisible();
  expect((await request.get(`/api/checks/${id}`)).status()).toBe(404);
  await page.goto(`/check/${id}`);
  await expect(page.getByRole("heading", { name: "Report not available" })).toBeVisible();
});

test("a scanned PDF with no text shows a clear error", async ({ page }) => {
  await chooseFile(page, "scanned.pdf");
  await submit(page);

  await expect(page.getByRole("heading", { name: "We couldn't check this file" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("Could not extract text — is this a scanned PDF?");
  await expect(page.getByText("scanned.pdf")).toBeVisible();
  await page.getByRole("link", { name: "Try another file" }).click();
  await expect(page).toHaveURL(/\/check$/);
});

test("an unsupported file type is rejected before upload", async ({ page }) => {
  let uploaded = false;
  page.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/api/checks")) uploaded = true; });

  await chooseFile(page, "notes.txt");
  await expect(page.getByRole("alert")).toHaveText("✗ Please upload a PDF or Word (.docx) file.");
  await expect(page.getByRole("button", { name: "Check", exact: true })).toBeDisabled();
  expect(uploaded).toBe(false);
});

test("a chosen file can be removed before submitting", async ({ page }) => {
  await chooseFile(page, "knee-pain-trial.docx");
  await page.getByRole("button", { name: "Remove file" }).click();

  await expect(page.getByText("knee-pain-trial.docx")).toBeHidden();
  await expect(page.getByText("Drag your PDF or DOCX here, or click to browse")).toBeVisible();
  await expect(page.getByRole("button", { name: "Check", exact: true })).toBeDisabled();
});
