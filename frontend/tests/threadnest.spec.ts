import { test, expect, type Page } from "@playwright/test";
const origin = "http://127.0.0.1:3100";
function credentials(prefix: string) {
  const name = `${prefix}_${Date.now().toString(36)}`;
  return {
    username: name,
    email: `${name}@example.com`,
    password: "Browser-test-password-123!",
  };
}
async function register(page: Page, user = credentials("member")) {
  await page.goto("/register");
  await page.getByLabel("Username", { exact: true }).fill(user.username);
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  const response = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/auth/register") &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  const body = await (await response).json();
  expect("access_token" in body).toBe(false);
  await expect(page).toHaveURL(origin + "/");
  await expect(
    page.getByRole("heading", { name: "Home", exact: true }),
  ).toBeVisible();
  return user;
}
async function openComposer(page: Page) {
  await page.getByRole("button", { name: "New post", exact: true }).click();
  return page.getByRole("dialog", { name: "New post", exact: true });
}

test("real sign-up, private drafts, publication, owner-only edits and deletes, and logout", async ({
  page,
  browser,
}, testInfo) => {
  const alice = await register(page, credentials("alice"));
  const cookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "threadnest_session",
  );
  expect(Boolean(cookie?.httpOnly)).toBe(true);
  expect(cookie?.sameSite).toBe("Lax");
  expect(
    await page.evaluate(() => document.cookie.includes("threadnest_session")),
  ).toBe(false);
  const dialog = await openComposer(page);
  await dialog
    .getByLabel("Title", { exact: true })
    .fill("A thought worth keeping");
  await dialog
    .getByLabel("Your thought", { exact: true })
    .fill("This starts as a private draft.");
  const created = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/posts") &&
      response.request().method() === "POST",
  );
  await dialog.getByRole("button", { name: "Save draft", exact: true }).click();
  const draft = (await (await created).json()).data;
  await expect(dialog).not.toBeVisible();
  await expect(
    page.getByRole("heading", { name: draft.title, exact: true }),
  ).toHaveCount(0);
  await page.getByRole("link", { name: "Drafts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: draft.title, exact: true }),
  ).toBeVisible();

  const bobContext = await browser.newContext({ baseURL: origin });
  const bobPage = await bobContext.newPage();
  await register(bobPage, credentials("bobby"));
  expect(
    (await bobContext.request.get(`/api/posts/${draft.id}`)).status(),
  ).toBe(404);
  const privateList = await bobContext.request.get(
    "/api/posts/mine?published=false",
  );
  expect(
    (await privateList.json()).some(
      (post: { id: number }) => post.id === draft.id,
    ),
  ).toBe(false);

  await page
    .getByRole("button", { name: `Options for ${draft.title}` })
    .click();
  await page.getByRole("menuitem", { name: "Edit draft" }).click();
  const edit = page.getByRole("dialog", { name: "Edit draft", exact: true });
  await edit
    .getByLabel("Your thought", { exact: true })
    .fill("A small thought can start a real conversation.");
  await edit.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(edit).not.toBeVisible();
  await page.getByRole("link", { name: "Your posts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: draft.title, exact: true }),
  ).toBeVisible();
  await bobPage.getByRole("button", { name: "Refresh posts" }).click();
  await expect(
    bobPage.getByRole("heading", { name: draft.title, exact: true }),
  ).toBeVisible();
  await expect(
    bobPage.getByRole("button", { name: `Options for ${draft.title}` }),
  ).toHaveCount(0);
  await page.screenshot({
    path: testInfo.outputPath("desktop-posts.png"),
    fullPage: true,
  });
  const forbidden = await bobContext.request.put(`/api/posts/${draft.id}`, {
    headers: { Origin: origin },
    data: { title: draft.title, content: "Not the author", published: true },
  });
  expect(forbidden.status()).toBe(403);
  const csrf = await page.request.post("/api/posts", {
    headers: { Origin: "https://attacker.example" },
    data: { title: "Blocked", content: "Must not be posted", published: true },
  });
  expect(csrf.status()).toBe(403);

  await page.getByRole("link", { name: "Account", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: alice.username, exact: true }),
  ).toBeVisible();
  await expect(page.getByText(alice.email, { exact: false })).toBeVisible();
  await page
    .getByRole("link", { name: "Your posts", exact: true })
    .first()
    .click();
  await page
    .getByRole("button", { name: `Options for ${draft.title}` })
    .click();
  await page.getByRole("menuitem", { name: "Delete post" }).click();
  const deleted = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/posts/${draft.id}`) &&
      response.request().method() === "DELETE",
  );
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Delete post", exact: true })
    .click();
  expect((await deleted).status()).toBe(204);
  await expect(
    page.getByRole("heading", { name: draft.title, exact: true }),
  ).toHaveCount(0);
  expect((await page.request.get(`/api/posts/${draft.id}`)).status()).toBe(404);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(origin + "/");
  await expect
    .poll(async () =>
      (await page.context().cookies()).some(
        (cookie) => cookie.name === "threadnest_session",
      ),
    )
    .toBe(false);
  expect((await page.request.get("/api/posts/mine")).status()).toBe(401);
  await bobContext.close();
});

test("wrong credentials, protected navigation and invalid sessions are handled safely", async ({
  page,
}) => {
  await page.goto("/drafts");
  await expect(page).toHaveURL(/\/login\?next=/);
  await page
    .getByLabel("Email", { exact: true })
    .fill("unknown-browser-test@example.com");
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "email or password" }),
  ).toBeVisible();
  const user = await register(page, credentials("session"));
  await page.context().addCookies([
    {
      name: "threadnest_session",
      value: "invalid-test-session",
      domain: "127.0.0.1",
      path: "/",
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(origin + "/account");
  await expect(
    page.getByRole("heading", { name: user.username, exact: true }),
  ).toBeVisible();
});

test("feed network failures have a working retry", async ({ page }) => {
  await page.route("**/api/posts", (route) => route.abort());
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "A little interruption." }),
  ).toBeVisible();
  await page.unroute("**/api/posts");
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "A little interruption." }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Refresh posts" }),
  ).toBeEnabled();
});

test("mobile navigation, unsaved changes and responsive content work", async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const user = await register(page, credentials("mobile"));
  const dialog = await openComposer(page);
  await dialog
    .getByLabel("Title", { exact: true })
    .fill("Don’t lose this thought");
  await page.keyboard.press("Escape");
  const discard = page.getByRole("alertdialog");
  await expect(
    discard.getByRole("heading", { name: "Leave this thought behind?" }),
  ).toBeVisible();
  await discard.getByRole("button", { name: "Keep writing" }).click();
  await expect(dialog.getByLabel("Title", { exact: true })).toHaveValue(
    "Don’t lose this thought",
  );
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await discard.getByRole("button", { name: "Discard changes" }).click();
  await expect(dialog).not.toBeVisible();
  await page
    .getByRole("navigation", { name: "Mobile navigation" })
    .getByRole("link", { name: "Account", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your account", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("mobile-account.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Sign out of account", exact: true })
    .click();
  await expect(page).toHaveURL(origin + "/");
  await page
    .getByRole("link", { name: "Sign in", exact: true })
    .filter({ visible: true })
    .first()
    .click();
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(origin + "/");
  await page
    .getByRole("navigation", { name: "Mobile navigation" })
    .getByRole("link", { name: "Account", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Sign out of account", exact: true }),
  ).toBeEnabled();
});

test("same-origin local registration accepts both hostnames and rejects forged origins", async ({
  request,
}) => {
  for (const host of ["127.0.0.1:3100", "localhost:3100"]) {
    const response = await request.post("/api/auth/register", {
      headers: {
        Host: host,
        Origin: `http://${host}`,
        "Sec-Fetch-Site": "same-origin",
      },
      data: {},
    });
    // Reaching body validation proves the origin check passed without creating an account.
    expect(response.status(), host).toBe(422);
  }
  for (const origin of [
    "https://attacker.example",
    "http://localhost:3100",
    "null",
  ]) {
    const response = await request.post("/api/auth/register", {
      headers: {
        Host: "127.0.0.1:3100",
        Origin: origin,
        "X-Forwarded-Host": "attacker.example",
      },
      data: {},
    });
    expect(response.status(), origin).toBe(403);
  }
  const crossSite = await request.post("/api/auth/register", {
    headers: { Origin: origin, "Sec-Fetch-Site": "cross-site" },
    data: {},
  });
  expect(crossSite.status()).toBe(403);
  const missingOrigin = await request.post("/api/auth/register", { data: {} });
  expect(missingOrigin.status()).toBe(403);
});

test("release health verifies the frontend gateway and backend readiness", async ({
  request,
}) => {
  const response = await request.get("/api/health");
  expect(response.status()).toBe(200);
  expect(response.headers()["cache-control"]).toContain("no-store");
  expect(await response.json()).toEqual({ status: "ok", revision: "local" });
});

test("account removal requires confirmation and clears the session", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const user = await register(page, credentials("remove"));
  await page.goto("/account");
  const blocked = await page.request.post("/api/account/delete", {
    headers: { Origin: "https://unrelated.example" },
    data: { username: user.username, password: user.password },
  });
  expect(blocked.status()).toBe(403);
  const remove = page.getByRole("button", {
    name: "Delete account",
    exact: true,
  });
  await remove.click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).not.toBeVisible();
  await remove.click();
  const password = dialog.getByLabel("Current password");
  const confirm = dialog.getByRole("button", { name: "Permanently delete" });
  await password.fill("incorrect-password");
  await confirm.click();
  await expect(dialog.getByRole("alert")).toContainText("password");
  await password.fill(user.password);
  await confirm.click();
  await expect(page).toHaveURL(origin + "/");
  expect((await page.request.get("/api/posts/mine")).status()).toBe(401);
  expect(
    (await page.context().cookies()).some(
      (c) => c.name === "threadnest_session",
    ),
  ).toBe(false);
  const login = await page.request.post("/api/auth/login", {
    headers: { Origin: origin },
    data: { email: user.email, password: user.password },
  });
  expect(login.status()).toBe(401);
});
