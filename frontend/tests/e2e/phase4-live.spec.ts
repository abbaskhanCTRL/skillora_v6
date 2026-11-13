import { expect, test, type Page } from "@playwright/test";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

async function signInUi(page: Page, email: string, password: string) {
  await page.goto("/signin");
  await page.getByLabel("Email address").fill(email);
  await page.locator('input[name="password"]').fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard(?:\?.*)?$/, { timeout: 15_000 });
}

test.describe("Phase 4 live Governance, Outcomes, Notifications, Recruiter & Settings E2E", () => {
  test("live notifications bell, outcomes lifecycle, consent share, recruiter advisory compare, revoke, and account deletion", async ({
    browser,
    request,
  }) => {
    test.setTimeout(120_000);
    const health = await request.get(`${API_BASE}/health/ready`);
    test.skip(!health.ok(), "Live PostgreSQL-backed FastAPI server must be running on :8000");

    const ts = `${Date.now()}-${Math.floor(Math.random() * 10000)}`;
    const candEmail = `e2e-cand-${ts}@example.com`;
    const candPassword = `CandPass!${ts}`;
    const newPassword = `CandPassNew!${ts}`;
    const recEmail = process.env.E2E_RECRUITER_EMAIL;
    const recPassword = process.env.E2E_RECRUITER_PASSWORD;

    const regCand = await request.post(`${API_BASE}/auth/register`, {
      data: {
        email: candEmail,
        password: candPassword,
        role: "candidate",
        display_name: "E2E Candidate",
      },
    });
    expect(regCand.ok()).toBeTruthy();

    // Privilege escalation guard: public registration cannot self-assign recruiter
    const regEscalation = await request.post(`${API_BASE}/auth/register`, {
      data: {
        email: `escalate-${ts}@example.com`,
        password: candPassword,
        role: "recruiter",
        display_name: "Blocked Recruiter",
      },
    });
    expect(regEscalation.status()).toBe(403);

    const candContext = await browser.newContext();
    const page = await candContext.newPage();

    try {
      await signInUi(page, candEmail, candPassword);

      // 1. Notifications bell popover
      const bell = page.locator('button[aria-label^="Notifications"]');
      await expect(bell).toBeVisible();
      await bell.click();
      await expect(page.locator(".notification-popover")).toContainText(/NOTIFICATIONS ·/i);
      await page.keyboard.press("Escape");

      // 2. Outcomes lifecycle
      await page.goto("/outcomes");
      await expect(
        page.getByRole("heading", { name: /Track applications, milestones, and consent/i }),
      ).toBeVisible();
      await page.getByRole("button", { name: /add outcome/i }).click();
      await page.locator('input[name="target_role"]').fill("Senior Backend Engineer");
      await page.locator('input[name="company"]').fill("Helios Cloud");
      await page.locator('input[name="note"]').fill("Initial E2E application note");
      await page.getByRole("button", { name: /save outcome/i }).click();
      await expect(page.getByText("Senior Backend Engineer")).toBeVisible();
      await expect(page.getByText("Private (no research)")).toBeVisible();

      await page.getByPlaceholder(/Add milestone note/i).first().fill("Completed coding screen");
      await page.getByRole("button", { name: /add milestone/i }).first().click();
      await expect(page.getByText(/Completed coding screen/)).toBeVisible();

      // 3. Upload/parse resume & share from Skill Passport
      await page.goto("/resume");
      await page.locator('input[type="file"]').setInputFiles({
        name: "e2e-resume.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          "Experience: Built Python, FastAPI, PostgreSQL, Docker, and SQL analytics pipelines for 4 years.",
        ),
      });
      await page.getByRole("button", { name: /upload resume/i }).click();
      await expect(page.getByText(/Upload accepted/i)).toBeVisible({ timeout: 30_000 });

      await page.goto("/passport");
      await expect(page.getByText(/CONSENT-BASED RECRUITER SHARING/i)).toBeVisible();
      if (recEmail && recPassword) {
        await page.getByPlaceholder("recruiter@example.com").fill(recEmail);
        await page.getByRole("button", { name: /grant read-only share/i }).click();
        await expect(page.getByText(/Created time-limited recruiter share/i)).toBeVisible();
        await expect(page.getByText("ACTIVE").first()).toBeVisible();

        // 4. Recruiter opens scoped workspace & compares candidate
        const recContext = await browser.newContext();
        const recPage = await recContext.newPage();
        try {
          await signInUi(recPage, recEmail, recPassword);
          await recPage.goto("/recruiter");
          await expect(
            recPage.getByRole("heading", { name: /Shared candidate review & advisory fit/i }),
          ).toBeVisible();
          await expect(recPage.getByText("Raw resume withheld")).toBeVisible();
          await recPage.getByRole("button", { name: /run advisory 5-d compare/i }).click();
          await expect(recPage.getByText(/Indicative compatibility:/i)).toBeVisible({
            timeout: 15_000,
          });
          await expect(
            recPage.getByText(/Advisory decision-support view only/i).first(),
          ).toBeVisible();
        } finally {
          await recContext.close();
        }

        // 5. Candidate revokes share
        await page.getByRole("button", { name: /revoke share/i }).first().click();
        await expect(page.getByText(/Share consent revoked immediately/i)).toBeVisible();
      }

      // 6. Non-admin RBAC check on /admin
      await page.goto("/admin");
      await expect(page.getByText("Administrator role required")).toBeVisible();

      // 7. Settings: independent consent toggle + password change + permanent deletion
      await page.goto("/settings");
      const researchToggle = page.getByLabel(/Anonymized outcome cohort research/i);
      await researchToggle.check();
      await expect(page.getByText(/Privacy consent preferences updated/i)).toBeVisible();

      await page.getByLabel("Current password").fill(candPassword);
      await page.getByLabel("New password (min 8 chars)").fill(newPassword);
      await page.getByRole("button", { name: /update password/i }).click();
      await expect(page.getByText(/Password changed successfully/i)).toBeVisible();

      const exportResp = page.waitForResponse(
        (res) => res.url().includes("/settings/export") && res.request().method() === "GET",
      );
      await page.getByRole("button", { name: /download json export/i }).click();
      expect((await exportResp).ok()).toBeTruthy();
      await expect(page.getByText(/Exported personal career data bundle/i)).toBeVisible();

      await page.getByPlaceholder("Type DELETE to confirm").fill("DELETE");
      await page.getByRole("button", { name: /delete account permanently/i }).click();
      await expect(page).toHaveURL(/\/$/, { timeout: 15_000 });
    } finally {
      await candContext.close();
    }
  });
});
