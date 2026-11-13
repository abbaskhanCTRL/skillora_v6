import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

async function registerLiveCandidate(request: APIRequestContext) {
  const ts = `${Date.now()}-${Math.floor(Math.random() * 10000)}`;
  const email = `e2e-p6-${ts}@example.com`;
  const password = `LivePass!${ts}`;
  const res = await request.post(`${API_BASE}/auth/register`, {
    data: {
      email,
      password,
      role: "candidate",
      display_name: "Phase6 E2E Candidate",
    },
  });
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  return { email, password, token: body?.data?.access_token as string };
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/signin");
  await page.getByLabel("Email address").fill(email);
  await page.locator('input[name="password"]').fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard(?:\?.*)?$/, { timeout: 15_000 });
}

test("Phase 6 routes render cleanly live and verify interactive workflows", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  const consoleErrors: string[] = [];
  const serverErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      console.log("Browser console error:", msg.text());
      consoleErrors.push(msg.text());
    }
  });
  page.on("response", (resp) => {
    if (resp.status() >= 400) {
      console.log(`HTTP ${resp.status()} on ${resp.url()}`);
    }
    if (resp.status() >= 500) serverErrors.push(`${resp.status()} ${resp.url()}`);
  });

  const user = await registerLiveCandidate(request);
  try {
    await signIn(page, user.email, user.password);

    // Seed resume so evidence graph, strategy pathways, and passport have live DB records
    await page.goto("/resume");
    await page.locator('input[type="file"]').setInputFiles({
      name: "p6-resume.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        "Jordan Candidate\nEXPERIENCE\nBackend Engineer 2021 - 2025\nSKILLS\nPython, FastAPI, PostgreSQL, Docker\n",
      ),
    });
    await expect(page.getByText(/p6-resume\.txt/i).first()).toBeVisible({ timeout: 20_000 });

    // /evidence — Evidence Graph & Longitudinal History
    await page.goto("/evidence");
    await expect(page.getByText("EVIDENCE INTELLIGENCE 2.0")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("LONGITUDINAL PROGRESSION")).toBeVisible();

    // /strategy — Career Strategy & Adopt Plan
    await page.goto("/strategy");
    await expect(page.getByText("CAREER STRATEGY SYSTEM")).toBeVisible({ timeout: 15_000 });
    const adoptBtn = page.getByRole("button", { name: /Adopt as versioned career plan/i }).first();
    if (await adoptBtn.isVisible({ timeout: 5_000 }).catch(() => false)) {
      await adoptBtn.click();
      await expect(page.getByText(/Saved Career Plan/i)).toBeVisible({ timeout: 10_000 });
    }

    // /resources — Learning Ecosystem & Bookmarks
    await page.goto("/resources");
    await expect(page.getByText("FREE & VERIFIED RESOURCES")).toBeVisible({ timeout: 15_000 });

    // /portfolio — Portfolio Intelligence Submit & Confirm
    await page.goto("/portfolio");
    await expect(page.getByText("CANDIDATE-CONFIRMED EVIDENCE")).toBeVisible({ timeout: 15_000 });
    await page.getByPlaceholder("Project title").fill("FastAPI Microservice");
    await page.getByPlaceholder(/Describe architecture/i).fill("Built Python FastAPI service with PostgreSQL and Docker.");
    await page.getByRole("button", { name: /Analyze artifact/i }).click();
    await expect(page.getByText("FastAPI Microservice").first()).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /Confirm authorship/i }).first().click();
    await expect(page.getByText(/Confirmed & Passport Ready/i)).toBeVisible({ timeout: 10_000 });

    // /passport — Verifiable Passport v2 HMAC integrity & Share Link
    await page.goto("/passport");
    await expect(page.getByRole("button", { name: /Verify HMAC signature/i })).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /Verify HMAC signature/i }).click();
    await expect(page.getByText(/Integrity VALID/i)).toBeVisible({ timeout: 10_000 });

    // /integrations — Adapters, Import, Encrypted PAT & Webhooks
    await page.goto("/integrations");
    await expect(page.getByText("ZERO-COST ECOSYSTEM ADAPTERS")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("GitHub Public Portfolio Reader")).toBeVisible();

    // /copilot — Proactive Copilot & Approval Proposal
    await page.goto("/copilot");
    await expect(page.getByRole("button", { name: /Propose market alert/i })).toBeVisible({ timeout: 15_000 });

    expect(consoleErrors).toEqual([]);
    expect(serverErrors).toEqual([]);
  } finally {
    await request.delete(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${user.token}` },
    });
  }
});

