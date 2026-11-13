import { expect, test, type Page, type APIRequestContext } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

async function registerLiveCandidate(request: APIRequestContext) {
  const ts = `${Date.now()}-${Math.floor(Math.random() * 10000)}`;
  const email = `e2e-skillora-${ts}@example.com`;
  const password = `LivePass!${ts}`;
  const res = await request.post(`${API_BASE}/auth/register`, {
    data: {
      email,
      password,
      role: "candidate",
      display_name: "Skillora E2E Candidate",
    },
  });
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  return { email, password, token: body?.data?.access_token as string };
}

async function deleteLiveCandidate(request: APIRequestContext, token: string) {
  await request.delete(`${API_BASE}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/signin");
  await page.getByLabel("Email address").fill(email);
  await page.locator('input[name="password"]').fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard(?:\?.*)?$/, { timeout: 15_000 });
}

test("landing page renders the required hero and visual layers", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.locator(".hero-title")).toBeVisible();
  await expect(page.locator(".hero-title")).toContainText("Intelligence");
  await expect(
    page.getByRole("link", { name: /get started/i }).first(),
  ).toBeVisible();
  await expect(page.locator("video")).toHaveCount(1);
  await expect(page.locator("canvas").first()).toBeAttached();
  await expect(page.locator(".robot-frame").first()).toBeAttached();
  await mkdir("artifacts/screenshots", { recursive: true });
  await page.screenshot({
    path: "artifacts/screenshots/landing-desktop.png",
    fullPage: true,
    animations: "disabled",
  });
});

test("candidate signs in live, checks dashboard, runs 10-agent workspace & sees market", async ({
  page,
  request,
}) => {
  test.setTimeout(60_000);
  const consoleErrors: string[] = [];
  const serverErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("response", (resp) => {
    if (resp.status() >= 500) serverErrors.push(`${resp.status()} ${resp.url()}`);
  });

  const user = await registerLiveCandidate(request);
  try {
    await page.goto("/signin");
    await expect(page.locator(".oauth-row button").first()).toBeVisible();
    expect(
      await page
        .locator(".input-wrap")
        .first()
        .evaluate((element) => element.getBoundingClientRect().height),
    ).toBeGreaterThanOrEqual(44);
    await mkdir("artifacts/screenshots", { recursive: true });
    await page.screenshot({
      path: "artifacts/screenshots/signin.png",
      fullPage: true,
      animations: "disabled",
    });

    await signIn(page, user.email, user.password);
    await page.goto("/resume");
    await page.locator('input[type="file"]').setInputFiles({
      name: "workspace-resume.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        "Alex Morgan\nSenior Backend Engineer\nEXPERIENCE\nBackend Engineer 2021 - 2025\nSKILLS\nPython, TypeScript, SQL, FastAPI, PostgreSQL\n",
      ),
    });
    await page.getByRole("button", { name: /upload resume/i }).click();
    await expect(page.getByText(/Upload accepted/i)).toBeVisible({ timeout: 30_000 });

    await page.goto("/dashboard");
    await expect(page.locator(".dashboard-ring .ring-group")).toHaveCount(5);
    await expect(page.locator(".dashboard-ring .ring-progress")).toHaveCount(5);
    await expect(
      page.getByText(/compatibility indicator|readiness/i).first(),
    ).toBeVisible();
    await page.screenshot({
      path: "artifacts/screenshots/dashboard.png",
      fullPage: true,
      animations: "disabled",
    });

    await page.goto("/workspace");
    await page.getByRole("button", { name: /start analysis/i }).click();
    await expect(page.locator(".agent-row.complete")).toHaveCount(10, {
      timeout: 35_000,
    });
    await expect(page.getByText(/Validation agent/i)).toBeVisible();
    await page.screenshot({
      path: "artifacts/screenshots/workspace.png",
      fullPage: true,
      animations: "disabled",
    });

    await page.goto("/market");
    await expect(
      page.getByRole("heading", { name: /See skills in market context/i }),
    ).toBeVisible();

    expect(serverErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
  } finally {
    await deleteLiveCandidate(request, user.token);
  }
});

test("live resume upload, profile feedback widget, roles page, and route manifest work", async ({
  page,
  request,
}) => {
  test.setTimeout(60_000);
  const user = await registerLiveCandidate(request);
  try {
    await signIn(page, user.email, user.password);
    await page.goto("/resume");
    await page.locator('input[type="file"]').setInputFiles({
      name: "alex-morgan-resume.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        "Alex Morgan\nSenior Backend Engineer\nEXPERIENCE\nBackend Engineer 2021 - 2025\nSKILLS\nPython, TypeScript, SQL, FastAPI, PostgreSQL\n",
      ),
    });
    await expect(page.locator(".resume-preview-text")).toContainText(
      "Alex Morgan",
      { timeout: 15_000 },
    );
    await page.getByRole("button", { name: /upload resume/i }).click();
    await expect(page.getByText(/Upload accepted/i)).toBeVisible({ timeout: 30_000 });

    await page.goto("/profile");
    const feedbackRegion = page.getByRole("region", {
      name: /extraction quality feedback/i,
    });
    await expect(feedbackRegion).toBeVisible();
    await feedbackRegion
      .getByLabel("Optional review comment")
      .fill("Extracted Python & FastAPI cleanly");
    await feedbackRegion.getByRole("button", { name: /submit review feedback/i }).click();
    await expect(
      feedbackRegion.getByText(/Saved to governance review queue/i),
    ).toBeVisible({ timeout: 10_000 });

    await page.goto("/roles");
    await expect(
      page.getByRole("region", { name: /recommendation quality feedback/i }),
    ).toBeVisible();

    const routes = await request.get("/manus-routes.json");
    expect(routes.status()).toBe(200);
    const manifest = (await routes.json()) as { routes: Array<{ path: string }> };
    for (const path of [
      "/",
      "/signin",
      "/dashboard",
      "/workspace",
      "/market",
      "/admin",
      "/docs",
    ]) {
      expect(
        manifest.routes.some((route) => route.path === path),
        `missing ${path} in route manifest`,
      ).toBeTruthy();
    }
  } finally {
    await deleteLiveCandidate(request, user.token);
  }
});

test("mobile app navigation remains usable", async ({ page, request }) => {
  const user = await registerLiveCandidate(request);
  try {
    await page.setViewportSize({ width: 390, height: 844 });
    await signIn(page, user.email, user.password);
    const openNavigation = page.getByRole("button", { name: "Open navigation" });
    expect(
      await openNavigation.evaluate((element) =>
        Math.min(
          element.getBoundingClientRect().width,
          element.getBoundingClientRect().height,
        ),
      ),
    ).toBeGreaterThanOrEqual(44);
    await openNavigation.click();
    await expect(page.locator(".app-sidebar.mobile-open")).toBeVisible();
    const gapsLink = page.getByRole("link", { name: "Skill gaps" });
    expect(
      await gapsLink.evaluate(
        (element) => element.getBoundingClientRect().height,
      ),
    ).toBeGreaterThanOrEqual(44);
    await gapsLink.click();
    await expect(page).toHaveURL(/\/gaps$/);
    await expect(
      page.getByRole("heading", { name: "Find the gap behind the score." }),
    ).toBeVisible();
    await mkdir("artifacts/screenshots", { recursive: true });
    await page.screenshot({
      path: "artifacts/screenshots/mobile.png",
      fullPage: true,
      animations: "disabled",
    });
  } finally {
    await deleteLiveCandidate(request, user.token);
  }
});
