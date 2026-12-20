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
    (await privateList.json()).items.some(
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
  await edit.getByRole("radio", { name: /Members/ }).check();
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
  await register(page, credentials("retry"));
  const feed = (url: URL) => url.pathname === "/api/posts";
  await page.route(feed, (route) => route.abort());
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "A little interruption." }),
  ).toBeVisible();
  await page.unroute(feed);
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "A little interruption." }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Refresh posts" }),
  ).toBeEnabled();
});

test("long lists load more, survive back navigation and stay private across accounts", async ({
  page,
  browser,
}) => {
  const otherContext = await browser.newContext();
  const other = await register(
    await otherContext.newPage(),
    credentials("other"),
  );
  await otherContext.close();
  await register(page, credentials("pager"));
  for (let index = 1; index <= 22; index++) {
    const created = await page.request.post("/api/posts", {
      headers: { Origin: origin },
      data: {
        title: `Paged post ${index}`,
        content: "One of many.",
        published: true,
      },
    });
    expect(created.status()).toBe(201);
  }
  const secret = await page.request.post("/api/posts", {
    headers: { Origin: origin },
    data: {
      title: "Pager secret draft",
      content: "Only mine.",
      published: false,
    },
  });
  expect(secret.status()).toBe(201);

  await page
    .getByRole("link", { name: "Your posts", exact: true })
    .first()
    .click();
  const cards = page.locator("article.post-card");
  await expect(cards).toHaveCount(20);
  await expect(page.getByText("You’re all caught up")).toHaveCount(0);
  // A failed second page keeps page 1 and offers a retry.
  const nextPage = (url: URL) => url.searchParams.has("cursor");
  await page.route(nextPage, (route) => route.abort());
  await page.getByRole("button", { name: "Load more", exact: true }).click();
  const retry = page.getByRole("button", { name: "Try again", exact: true });
  await expect(retry).toBeVisible();
  await expect(cards).toHaveCount(20);
  await page.unroute(nextPage);
  await retry.click();
  await expect(cards).toHaveCount(22);
  await expect(page.getByText("You’re all caught up")).toBeVisible();

  await page.getByRole("link", { name: "Paged post 1", exact: true }).click();
  await expect(page).toHaveURL(/\/post\/\d+$/);
  await page.goBack();
  await expect(cards).toHaveCount(22);

  // Deleting from page 2 updates page 2, not only page 1.
  await page
    .getByRole("button", { name: "Options for Paged post 1", exact: true })
    .click();
  await page.getByRole("menuitem", { name: "Delete post" }).click();
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Delete post", exact: true })
    .click();
  await expect(cards).toHaveCount(21);
  await expect(
    page.getByRole("heading", { name: "Paged post 1", exact: true }),
  ).toHaveCount(0);

  await page
    .locator(".personal-tabs")
    .getByRole("link", { name: /^Drafts/ })
    .click();
  await expect(
    page.getByRole("heading", { name: "Pager secret draft", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(origin + "/");
  await page
    .getByRole("link", { name: "Sign in", exact: true })
    .first()
    .click();
  await page.getByLabel("Email", { exact: true }).fill(other.email);
  await page.getByLabel("Password", { exact: true }).fill(other.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Home", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Your posts", exact: true })
    .first()
    .click();
  await page
    .locator(".personal-tabs")
    .getByRole("link", { name: /^Drafts/ })
    .click();
  await expect(
    page.getByRole("heading", { name: "Room for a work in progress." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Pager secret draft", exact: true }),
  ).toHaveCount(0);
});

test("browser and API agree on emoji limits, and rejected edits keep the original", async ({
  page,
}) => {
  await register(page, credentials("emoji"));
  const title = "😀".repeat(120);
  // The gateway and the API count an emoji once.
  for (const [body, status] of [
    [{ title, content: "Fits.", published: true }, 201],
    [{ title: title + "😀", content: "Too long.", published: true }, 422],
    [{ title: "\u00a0\u3000", content: "Blank title.", published: true }, 422],
  ] as const) {
    const response = await page.request.post("/api/posts", {
      headers: { Origin: origin },
      data: body,
    });
    expect(response.status()).toBe(status);
  }

  let composer = await openComposer(page);
  await expect(composer.getByText("Private until you post")).toBeVisible();
  await expect(
    composer.getByText("Only members can read published posts"),
  ).toBeVisible();
  await expect(composer.getByRole("radio", { name: /Only you/ })).toBeChecked();
  await composer.getByRole("radio", { name: /Members/ }).check();
  await composer.getByLabel("Title", { exact: true }).fill("Long thought");
  const thought = composer.getByLabel("Your thought", { exact: true });
  await thought.fill("🧵".repeat(2001));
  const count = composer.getByText("2,001 / 2,000");
  await expect(count).toBeVisible();
  await expect(count).toHaveAttribute("data-over", "true");
  await expect(thought).toHaveAccessibleDescription("2,001 / 2,000");
  await composer.getByRole("button", { name: "Post", exact: true }).click();
  await expect(composer.getByRole("alert")).toHaveText(
    "Keep your thought to 2,000 characters or fewer.",
  );
  await expect(thought).toHaveValue("🧵".repeat(2001));
  await thought.fill("🧵".repeat(2000));
  await composer.getByRole("button", { name: "Post", exact: true }).click();
  await expect(composer).not.toBeVisible();

  await page.reload();
  await page
    .getByRole("button", { name: "Options for Long thought", exact: true })
    .click();
  await page.getByRole("menuitem", { name: "Edit post" }).click();
  composer = page.getByRole("dialog", { name: "Edit post", exact: true });
  await expect(composer.getByText("Members only")).toBeVisible();
  await composer.getByLabel("Title", { exact: true }).fill(title + "😀");
  await composer
    .getByRole("button", { name: "Save changes", exact: true })
    .click();
  await expect(composer.getByRole("alert")).toHaveText(
    "Keep the title to 120 characters or fewer.",
  );
  await page.keyboard.press("Escape");
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Discard changes" })
    .click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Long thought", exact: true }),
  ).toBeVisible();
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

test("appearance follows the system until the dark mode switch is flipped", async ({
  page,
}, testInfo) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const html = page.locator("html");
  const toggle = page.getByRole("switch", { name: "Dark mode" });
  // Untouched, it follows the device.
  await expect(html).toHaveClass(/dark/);
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(html).toHaveClass(/light/);
  await expect(toggle).toHaveAttribute("aria-checked", "false");

  await toggle.click();
  await expect(html).toHaveClass(/dark/);
  await page.reload();
  await expect(html).toHaveClass(/dark/);
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await page.screenshot({ path: testInfo.outputPath("dark-desktop.png") });

  // On mobile the switch is an icon button; an explicit choice beats the device.
  await page.setViewportSize({ width: 390, height: 844 });
  await toggle.click();
  await expect(html).toHaveClass(/light/);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(html).toHaveClass(/light/);
});

test("a member can preview, publish and remove their photo across browsers", async ({
  page,
  browser,
}, testInfo) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.setViewportSize({ width: 390, height: 844 });
  const user = await register(page, credentials("photo"));
  const post = await page.request.post("/api/posts", {
    headers: { Origin: origin },
    data: {
      title: "A picture test",
      content: "My first post.",
      published: true,
    },
  });
  expect(post.status()).toBe(201);
  await page.goto("/account");
  const edit = page.getByRole("button", { name: "Edit profile picture" });
  await edit.click();
  const input = page.getByLabel("Upload profile picture");
  await input.setInputFiles({
    name: "bad.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("broken"),
  });
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "Unable to read",
  );
  const image = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 440;
    canvas.height = 300;
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "#146e5c";
    ctx.fillRect(0, 0, 440, 300);
    ctx.fillStyle = "#edbb6b";
    ctx.beginPath();
    ctx.arc(220, 150, 80, 0, Math.PI * 2);
    ctx.fill();
    return canvas.toDataURL().split(",")[1];
  });
  await input.setInputFiles({
    name: "photo.png",
    mimeType: "image/png",
    buffer: Buffer.from(image, "base64"),
  });
  await expect(page.getByAltText("Profile picture preview")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("picture-preview.png") });
  await page.getByRole("button", { name: "Save picture" }).click();
  const photo = edit.locator("img");
  await expect(photo).toBeVisible();
  await page.reload();
  await expect(photo).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("dark-account.png") });
  const url = await photo.getAttribute("src");
  const visitor = await browser.newPage({ baseURL: origin });
  const id = (await post.json()).data.id;
  await visitor.goto("/");
  await expect(visitor.getByRole("article")).toHaveCount(0);
  await expect(visitor.getByText("A picture test")).toHaveCount(0);
  for (const path of ["/api/posts", "/api/posts/mine", "/api/posts/" + id]) {
    const response = await visitor.request.get(path);
    expect(response.status()).toBe(401);
    expect(await response.text()).not.toContain("A picture test");
  }
  await visitor.goto("/post/" + id);
  await expect(visitor).toHaveURL(origin + "/login?next=/post/" + id);
  await expect(visitor.getByRole("article")).toHaveCount(0);
  await visitor.getByLabel("Email", { exact: true }).fill(user.email);
  await visitor.getByLabel("Password", { exact: true }).fill(user.password);
  await visitor.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(visitor).toHaveURL(origin + "/post/" + id);
  await expect(visitor.getByText("A picture test")).toBeVisible();
  await visitor.goto("/");
  const avatar = visitor
    .getByRole("article", { name: "Post by " + user.username })
    .locator("img");
  await expect(avatar).toBeVisible();
  await expect(avatar).toHaveAttribute("src", url!);
  expect(
    (
      await page.request.delete("/api/account/picture", {
        headers: { Origin: "https://unrelated.example" },
      })
    ).status(),
  ).toBe(403);
  const stale = await page.request.delete("/api/account/picture", {
    headers: { Origin: origin, "X-Profile-User": "0" },
  });
  expect(stale.status()).toBe(409);
  await edit.click();
  await page.getByRole("button", { name: "Remove photo" }).click();
  const deletion = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/account/picture") &&
      response.request().method() === "DELETE",
  );
  await page.getByRole("button", { name: "Confirm removal" }).click();
  expect((await deletion).status()).toBe(204);
  await expect(edit).toBeVisible();
  await expect(photo).toHaveCount(0);
  expect((await visitor.request.get(url!)).status()).toBe(404);
  await visitor.reload();
  await expect(
    visitor.getByRole("article", { name: "Post by " + user.username }),
  ).toBeVisible();
  await expect(avatar).toHaveCount(0);
  await visitor.close();
});

test("guests can preview, tour and join without fetching posts", async ({
  page,
}, testInfo) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const requests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/posts")) requests.push(request.url());
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Little thoughts.",
  );
  await page.screenshot({
    path: testInfo.outputPath("welcome.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: testInfo.outputPath("welcome-mobile.png"),
    fullPage: true,
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const preview = page.getByRole("button", { name: "Preview" });
  await expect(preview).toBeDisabled();
  await page.getByRole("button", { name: "New prompt" }).click();
  const input = page.getByRole("textbox", {
    name: "What song is on repeat lately?",
  });
  await input.fill("A quiet tune");
  await preview.click();
  await expect(page.getByText("A quiet tune", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(input).toHaveValue("A quiet tune");
  await page.getByRole("link", { name: "How it works" }).click();
  await expect(
    page.getByRole("heading", { name: /From a passing thought/ }),
  ).toBeInViewport();
  await page.getByRole("button", { name: /Share when/ }).click();
  await expect(
    page.getByText("Signed-in members", { exact: true }),
  ).toBeVisible();
  await page.getByText("Who can read my posts?").click();
  await expect(
    page.getByText(/Anyone with a Threadnest account/),
  ).toBeVisible();
  await page.getByRole("switch", { name: "Try a theme" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  expect(requests).toEqual([]);
  await page.reload();
  await expect(page.getByRole("textbox")).toHaveValue("");
  await page.getByRole("link", { name: "Join Threadnest" }).click();
  await expect(page).toHaveURL(origin + "/register");
});

test("landing motion tracks scrolling and respects reduced motion", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/");
  const scene = page.locator(".vista > .landscape");
  const scale = () =>
    scene.evaluate((el) => new DOMMatrix(getComputedStyle(el).transform).a);
  await expect(scene).toHaveCSS("animation-name", "approach");
  await page.evaluate(() => window.scrollTo(0, 300));
  await expect.poll(scale).toBeGreaterThan(1.01);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect.poll(scale).toBeCloseTo(1, 3);
  await page.getByRole("button", { name: /Share when/ }).click();
  await expect(page.locator(".paper")).toHaveCSS("animation-name", "turn-page");
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const selector of [
    ".vista > .landscape",
    ".pitch em",
    ".paper",
    ".tour-art",
    ".invitation h2",
  ]) {
    await expect(page.locator(selector)).toHaveCSS("animation-name", "none");
  }
  await page.getByRole("button", { name: /Catch up at/ }).click();
  await expect(page.locator(".paper")).toHaveText("Newest first");
});

for (const width of [1280, 390]) {
  test(
    "scrolling advances and reverses the tour at width " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 720 });
      await page.emulateMedia({ reducedMotion: "no-preference" });
      await page.goto("/");
      const tour = page.locator("#tour");
      const panel = tour.locator(".tour");
      const card = tour.locator(".paper");
      await expect(panel).toHaveCSS("position", "sticky");
      async function scrub(fraction: number, label: string) {
        await tour.evaluate((node, value) => {
          const height =
            node.getBoundingClientRect().height -
            node.querySelector<HTMLElement>(".tour")!.offsetHeight;
          window.scrollBy(0, node.getBoundingClientRect().top + height * value);
        }, fraction);
        await expect(card).toHaveText(label);
        await expect
          .poll(async () => Math.abs((await panel.boundingBox())!.y))
          .toBeLessThan(2);
      }
      await scrub(0, "Only you");
      await scrub(0.5, "Signed-in members");
      await scrub(0.95, "Newest first");
      await scrub(0.1, "Only you");
      await page.getByRole("button", { name: /Share when/ }).click();
      await expect(card).toHaveText("Signed-in members");
      await page.emulateMedia({ reducedMotion: "reduce" });
      await expect(panel).toHaveCSS("position", "static");
    },
  );
}

test("reading desk supports private drafts, mobile publishing and device appearance", async ({
  page,
}, testInfo) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "light" });
  await page.goto("/login");
  await page.screenshot({
    caret: "initial",
    path: testInfo.outputPath("login.png"),
  });
  await register(page, credentials("writer"));
  await page.keyboard.press("n");
  const dialog = page.getByRole("dialog", { name: "New post" });
  await dialog.getByLabel("Title", { exact: true }).fill("Weekend plans");
  await dialog
    .getByLabel("Your thought", { exact: true })
    .fill("Half an idea about the lake. Maybe a picnic, if the weather holds.");
  await page.screenshot({ path: testInfo.outputPath("composer.png") });
  await dialog.getByRole("button", { name: "Save draft" }).click();
  await expect(
    page.getByRole("button", { name: "Weekend plans" }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  const nav = page.getByRole("navigation", { name: "Mobile navigation" });
  await nav.getByRole("link", { name: "Drafts" }).click();
  await expect(page.locator(".personal-tabs")).toContainText("Drafts 1");
  await expect(
    page.getByRole("button", { name: "Continue", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("drafts.png") });
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.locator(".personal-tabs")).toContainText("Drafts 0");
  await nav.getByRole("link", { name: "Home" }).click();
  await expect(
    page.getByRole("heading", { name: "Today", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("home-mobile.png") });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: testInfo.outputPath("home.png") });
  await page.getByRole("link", { name: "Weekend plans" }).click();
  await expect(
    page.getByRole("heading", { name: "About this post" }),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("detail.png") });
  await page.getByRole("link", { name: "Account", exact: true }).click();
  await page.getByRole("button", { name: "Dark", exact: true }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("button", { name: "Match device" }).click();
  await expect(page.locator("html")).toHaveClass(/light/);
  await page.screenshot({ path: testInfo.outputPath("account.png") });
});

test("landing page hydrates with extension markers in the initial HTML", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));

  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      if (!document.querySelector(".reading-icons")) return;
      observer.disconnect();
      performance.mark("extension-injected");
      document.body.setAttribute("bis_register", "test");
      document.body.setAttribute(
        "__processed_6a794025-a767-4b32-ae6d-1cc8d7118195__",
        "true",
      );
      document
        .querySelectorAll("div")
        .forEach((element) => element.setAttribute("bis_skin_checked", "1"));
    });
    observer.observe(document, { childList: true, subtree: true });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "New prompt" }).click();
  await expect(
    page.getByRole("textbox", { name: "What song is on repeat lately?" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => performance.getEntriesByName("extension-injected").length,
    ),
  ).toBe(1);
  expect(
    errors.filter((message) => /hydrat|server.rendered/i.test(message)),
  ).toEqual([]);
});

test.describe("localized account", () => {
  test.use({ locale: "fr-FR", timezoneId: "America/Los_Angeles" });

  test("joined date hydrates before switching to the browser locale", async ({
    page,
  }) => {
    await register(page, credentials("locale"));
    const errors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto("/account");
    await expect(page.locator(".account-details dd").last()).toHaveText(
      /^\d{1,2} \D+ \d{4}$/,
    );
    expect(
      errors.filter((message) => /hydrat|server.rendered/i.test(message)),
    ).toEqual([]);
  });
});
