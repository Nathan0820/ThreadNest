import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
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

test("likes show at once, survive navigation and roll back on failure", async ({
  page,
  browser,
}) => {
  const authorContext = await browser.newContext({ baseURL: origin });
  const authorPage = await authorContext.newPage();
  await register(authorPage, credentials("liked"));
  const title = `Like me ${Date.now().toString(36)}`;
  const created = await authorPage.request.post("/api/posts", {
    headers: { Origin: origin },
    data: { title, content: "A post worth a heart.", published: true },
  });
  expect(created.status()).toBe(201);
  const id = (await created.json()).data.id;

  await register(page, credentials("liker"));
  const card = page.locator("article.post-card", { hasText: title });
  const button = card.getByRole("button", { name: `Like ${title}` });
  const count = card.locator(".like-count");
  await expect(count).toHaveText("0 likes");
  await expect(button).toHaveAttribute("aria-pressed", "false");

  // The count changes before the server answers; wait for it before reloading.
  const saved = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/posts/${id}/like`) &&
      response.request().method() === "PUT",
  );
  await button.click();
  await expect(button).toHaveAttribute("aria-pressed", "true");
  await expect(count).toHaveText("1 like");
  expect((await saved).status()).toBe(200);
  await page.reload();
  await expect(count).toHaveText("1 like");
  await expect(button).toHaveAttribute("aria-pressed", "true");

  // Unliking on the post page also updates the cached Home feed.
  await card.getByRole("link", { name: title, exact: true }).click();
  await expect(page).toHaveURL(origin + "/post/" + id);
  await expect(count).toHaveText("1 like");
  // Wait for the unlike to be saved, so Home's refetch after goBack() can't race it.
  const removed = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/posts/${id}/like`) &&
      response.request().method() === "DELETE",
  );
  await button.click();
  await expect(count).toHaveText("0 likes");
  expect((await removed).status()).toBe(200);
  await page.goBack();
  await expect(page).toHaveURL(origin + "/");
  await expect(count).toHaveText("0 likes");
  await expect(button).toHaveAttribute("aria-pressed", "false");

  // A failed like puts the old state back and says why.
  const likes = (url: URL) => url.pathname === `/api/posts/${id}/like`;
  await page.route(likes, (route) => route.abort());
  await button.click();
  await expect(page.getByText("You appear to be offline.")).toBeVisible();
  await expect(count).toHaveText("0 likes");
  await expect(button).toHaveAttribute("aria-pressed", "false");
  await page.unroute(likes);

  const again = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/posts/${id}/like`) &&
      response.request().method() === "PUT",
  );
  await card.getByRole("button", { name: "Retry like" }).click();
  await expect(count).toHaveText("1 like");
  await expect(card.getByRole("alert")).toHaveCount(0);
  expect((await again).status()).toBe(200);
  // A failed unlike must retry DELETE and keep the existing like until it succeeds.
  await page.route(likes, (route) => route.abort(), { times: 1 });
  await button.click();
  const retryUnlike = card.getByRole("button", { name: "Retry unlike" });
  await expect(retryUnlike).toBeVisible();
  await expect(count).toHaveText("1 like");
  await expect(button).toHaveAttribute("aria-pressed", "true");
  // Unlike and like again on this same card: the animation must never leave extra hearts.
  for (const method of ["DELETE", "PUT"]) {
    const toggled = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/api/posts/${id}/like`) &&
        response.request().method() === method,
    );
    await (method === "DELETE" ? retryUnlike : button).click();
    expect((await toggled).status()).toBe(200);
  }
  await expect(count).toHaveText("1 like");
  await expect(button.locator("svg")).toHaveCount(1);
  // The author sees the like but not as their own.
  await authorPage.goto("/");
  const authorCard = authorPage.locator("article.post-card", {
    hasText: title,
  });
  await expect(authorCard.locator(".like-count")).toHaveText("1 like");
  await expect(
    authorCard.getByRole("button", { name: `Like ${title}` }),
  ).toHaveAttribute("aria-pressed", "false");

  // The gateway refuses guests and cross-site requests.
  const forged = await page.request.put(`/api/posts/${id}/like`, {
    headers: { Origin: "https://evil.example" },
  });
  expect(forged.status()).toBe(403);
  const guest = await browser.newContext({ baseURL: origin });
  const anonymous = await guest.request.put(`/api/posts/${id}/like`, {
    headers: { Origin: origin },
  });
  expect(anonymous.status()).toBe(401);
  await guest.close();
  await authorContext.close();
});

test("comments: add once despite a retry, edit, close, reopen and page", async ({
  page,
  browser,
}) => {
  const ownerContext = await browser.newContext({ baseURL: origin });
  const ownerPage = await ownerContext.newPage();
  await register(ownerPage, credentials("host"));
  const title = `Talk to me ${Date.now().toString(36)}`;
  const created = await ownerPage.request.post("/api/posts", {
    headers: { Origin: origin },
    data: { title, content: "Comments welcome.", published: true },
  });
  const id = (await created.json()).data.id;
  const commentsPath = `/api/posts/${id}/comments`;

  await register(page, credentials("talker"));
  const card = page.locator("article.post-card", { hasText: title });
  await card.getByRole("link", { name: `0 comments on ${title}` }).click();
  await expect(page).toHaveURL(`${origin}/post/${id}#comments`);
  await expect(page.getByText("No comments yet.")).toBeVisible();

  // The first send is saved but its answer is lost; resending must not post twice.
  await page.route(
    (url) => url.pathname === commentsPath,
    async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      await route.fetch();
      await route.abort();
    },
    { times: 1 },
  );
  const box = page.getByLabel("Add a comment");
  await box.fill("First thought");
  const send = page.getByRole("button", { name: "Comment", exact: true });
  await send.click();
  await expect(page.getByText("You appear to be offline.")).toBeVisible();
  await send.click();
  const comments = page.locator("li.comment");
  await expect(comments).toHaveCount(1);
  await expect(box).toHaveValue("");
  await expect(page.locator(".comment-total")).toHaveText("1");

  // Edit, and the post's owner can't change someone else's comment.
  const mine = comments.first();
  await expect(mine.locator("a.author-link")).toHaveAttribute(
    "href",
    /^\/people\/talker/,
  );
  await mine.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Edit your comment").fill("First thought, edited");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(mine.locator(".comment-content")).toHaveText(
    "First thought, edited",
  );
  await expect(mine.getByText("edited", { exact: true })).toBeVisible();
  const commentId = (await (await page.request.get(commentsPath)).json())
    .items[0].id;
  const hijack = await ownerPage.request.put(`${commentsPath}/${commentId}`, {
    headers: { Origin: origin },
    data: { content: "Not yours" },
  });
  expect(hijack.status()).toBe(403);

  // The owner closes comments: still readable and removable, but no new ones.
  await ownerPage.goto(`/post/${id}`);
  await ownerPage.getByRole("button", { name: `Options for ${title}` }).click();
  await ownerPage.getByRole("menuitem", { name: "Close comments" }).click();
  await expect(ownerPage.getByText("Comments are closed.")).toBeVisible();
  await expect(
    ownerPage.locator("li.comment").getByRole("button", { name: "Edit" }),
  ).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Comments are closed.")).toBeVisible();
  await expect(box).toHaveCount(0);
  await expect(mine.getByRole("button", { name: "Edit" })).toHaveCount(0);
  const closed = await page.request.post(commentsPath, {
    headers: { Origin: origin },
    data: { content: "Too late", client_id: "closed-0001" },
  });
  expect(closed.status()).toBe(409);
  expect((await closed.json()).message).toBe(
    "Comments are closed on this post.",
  );
  await mine.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("button", { name: "Delete comment" }).click();
  await expect(comments).toHaveCount(0);
  await expect(page.locator(".comment-total")).toHaveText("0");

  // Reopened, a long thread loads 20 at a time, oldest first.
  await ownerPage.getByRole("button", { name: `Options for ${title}` }).click();
  await ownerPage.getByRole("menuitem", { name: "Reopen comments" }).click();
  await expect(ownerPage.getByLabel("Add a comment")).toBeVisible();
  for (let index = 1; index <= 21; index++) {
    const response = await page.request.post(commentsPath, {
      headers: { Origin: origin },
      data: { content: `Reply ${index}`, client_id: `page-${index}-${id}` },
    });
    expect(response.status()).toBe(201);
  }
  await page.reload();
  await expect(comments).toHaveCount(20);
  await expect(comments.first()).toContainText("Reply 1");
  // A new comment shows at once, even while the page before it isn't loaded.
  await box.fill("Reply 22");
  await send.click();
  await expect(comments).toHaveCount(21);
  await expect(comments.last()).toContainText("Reply 22");
  await comments.last().getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Edit your comment").fill("Reply 22, edited");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(comments.last()).toContainText("Reply 22, edited");
  await page.getByRole("button", { name: "Load more comments" }).click();
  await expect(comments).toHaveCount(22);
  await expect(comments.nth(20)).toContainText("Reply 21");
  await comments.last().getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete comment" }).click();
  await expect(comments).toHaveCount(21);
  await expect(comments.last()).toContainText("Reply 21");

  // A lost answer followed by reworded text is a new comment, not a retry.
  await page.route(
    (url) => url.pathname === commentsPath,
    async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      await route.fetch();
      await route.abort();
    },
    { times: 1 },
  );
  await box.fill("Second thought");
  await send.click();
  await expect(page.getByText("You appear to be offline.")).toBeVisible();
  await box.fill("Second thought, reworded");
  await send.click();
  await expect(comments).toHaveCount(23);
  await expect(comments.last()).toContainText("Second thought, reworded");

  await page.goto("/");
  await expect(
    card.getByRole("link", { name: `23 comments on ${title}` }),
  ).toBeVisible();

  // Guests and cross-site requests are refused.
  const guest = await browser.newContext({ baseURL: origin });
  expect((await guest.request.get(commentsPath)).status()).toBe(401);
  await guest.close();
  const forged = await page.request.post(commentsPath, {
    headers: { Origin: "https://evil.example" },
    data: { content: "Forged", client_id: "forged-0001" },
  });
  expect(forged.status()).toBe(403);
  await ownerContext.close();
});

test("hidden posts: remove from private history, republish, only survivors return", async ({
  page,
  browser,
}) => {
  const ownerContext = await browser.newContext({ baseURL: origin });
  const ownerPage = await ownerContext.newPage();
  await register(ownerPage, credentials("hider"));
  const title = `Hide me ${Date.now().toString(36)}`;
  const created = await ownerPage.request.post("/api/posts", {
    headers: { Origin: origin },
    data: { title, content: "Now you see it.", published: true },
  });
  const id = (await created.json()).data.id;
  const write = { headers: { Origin: origin } };

  // Two members like and comment.
  const otherContext = await browser.newContext({ baseURL: origin });
  const other = await otherContext.newPage();
  await register(other, credentials("stayer"));
  await register(page, credentials("leaver"));
  for (const member of [other, page]) {
    expect(
      (await member.request.put(`/api/posts/${id}/like`, write)).status(),
    ).toBe(200);
    const sent = await member.request.post(`/api/posts/${id}/comments`, {
      ...write,
      data: {
        content: member === page ? "Leaving soon" : "Staying put",
        client_id: crypto.randomUUID(),
      },
    });
    expect(sent.status()).toBe(201);
  }

  // The owner unpublishes and is told what happens to them.
  await ownerPage.goto(`/post/${id}`);
  await ownerPage.getByRole("button", { name: `Options for ${title}` }).click();
  await ownerPage.getByRole("menuitem", { name: "Move to drafts" }).click();
  await expect(
    ownerPage.getByText("Its likes and comments are hidden too"),
  ).toBeVisible();

  // The member removes both from private history without seeing the post.
  await page.goto("/account");
  await page.getByRole("link", { name: /Likes and comments/ }).click();
  await expect(page).toHaveURL(`${origin}/history`);
  const rows = page.locator("li.history-row");
  await expect(rows).toHaveCount(2);
  await expect(
    rows.filter({ hasText: "A post that’s no longer available" }),
  ).toHaveCount(2);
  await expect(page.getByText(title)).toHaveCount(0);
  await expect(rows.filter({ hasText: "Leaving soon" })).toHaveCount(1);
  await page.getByRole("button", { name: "Unlike" }).click();
  await expect(page.getByText("No likes yet.")).toBeVisible();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByText("No comments yet.")).toBeVisible();
  await expect(rows).toHaveCount(0);

  // Republished, only the other member's like and comment come back.
  const republished = await ownerPage.request.put(`/api/posts/${id}`, {
    ...write,
    data: { title, content: "Now you see it.", published: true },
  });
  expect(republished.status()).toBe(200);
  await page.goto(`/post/${id}`);
  const like = page.getByRole("button", { name: `Like ${title}` });
  await expect(like).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator(".comment-total")).toHaveText("1");
  await expect(page.locator("li.comment")).toHaveText([/Staying put/]);
  const counts = (await (await page.request.get(`/api/posts/${id}`)).json())
    .data;
  expect([counts.like_count, counts.comment_count]).toEqual([1, 1]);

  // History is private to members and refuses cross-site removals.
  const guest = await browser.newContext({ baseURL: origin });
  expect((await guest.request.get("/api/account/history/likes")).status()).toBe(
    401,
  );
  await guest.close();
  const forged = await other.request.delete(
    `/api/account/history/likes/${id}`,
    {
      headers: { Origin: "https://evil.example" },
    },
  );
  expect(forged.status()).toBe(403);
  expect((await page.request.get("/api/account/history/nope")).status()).toBe(
    404,
  );
  await ownerContext.close();
  await otherContext.close();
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
  // Phones swap the Drafts tab for Activity; drafts are one tab away on Posts.
  await expect(nav.getByRole("link", { name: "Activity" })).toBeVisible();
  await nav.getByRole("link", { name: "Your posts" }).click();
  await page
    .locator(".personal-tabs")
    .getByRole("link", { name: /Drafts/ })
    .click();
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
  await page.getByRole("link", { name: "Weekend plans", exact: true }).click();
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

test("a missing post offers a way home instead of a retry", async ({
  page,
}) => {
  await register(page, credentials("missing"));
  await page.goto("/post/2147483647");
  await expect(
    page.getByRole("heading", { name: "Nothing to read here." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  await page.getByRole("link", { name: "Back to Home", exact: true }).click();
  await expect(page).toHaveURL(origin + "/");
});

async function createPost(
  page: Page,
  title: string,
  content = "A short thought.",
) {
  const created = await page.request.post("/api/posts", {
    headers: { Origin: origin },
    data: { title, content, published: true },
  });
  expect(created.status()).toBe(201);
  return (await created.json()).data.id as number;
}

test("the composer keeps unsent words, opens with n and forgets them on discard", async ({
  page,
}) => {
  await register(page, credentials("keeper"));
  await page.keyboard.press("n");
  const composer = page.getByRole("dialog", { name: "New post" });
  await composer.getByLabel("Title", { exact: true }).fill("Bus thought");
  await composer.getByLabel("Your thought", { exact: true }).fill("Half done");
  await page.reload();
  await page.getByRole("heading", { name: "Home", exact: true }).waitFor();
  // The shortcut listens only after hydration, which can trail the server HTML on a slow runner.
  await expect(async () => {
    if (!(await composer.isVisible())) await page.keyboard.press("n");
    await expect(composer).toBeVisible({ timeout: 2000 });
  }).toPass();
  await expect(
    composer.getByText("Picking up where you left off."),
  ).toBeVisible();
  await expect(composer.getByLabel("Title", { exact: true })).toHaveValue(
    "Bus thought",
  );
  // Typing "n" inside a field types it, rather than opening another composer.
  const thought = composer.getByLabel("Your thought", { exact: true });
  await thought.press("n");
  await expect(thought).toHaveValue(/^(nHalf done|Half donen)$/);
  await expect(page.getByRole("dialog")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Discard changes" }).click();
  await page.keyboard.press("n");
  await expect(composer.getByLabel("Title", { exact: true })).toHaveValue("");
});

test("home offers new posts instead of reshuffling, and long posts fold", async ({
  page,
  browser,
}) => {
  await register(page, credentials("reader"));
  await createPost(page, "First of the day");
  const long = await createPost(
    page,
    "A long one",
    "Line of thought. ".repeat(60),
  );
  await page.clock.install();
  await page.reload();
  const more = page.getByRole("link", { name: "Read more of A long one" });
  await expect(more).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Read more of First of the day" }),
  ).toHaveCount(0);

  const otherContext = await browser.newContext();
  const otherPage = await otherContext.newPage();
  await register(otherPage, credentials("writer"));
  await createPost(otherPage, "Fresh from a friend");
  await otherContext.close();

  await page.clock.runFor(61_000);
  const offer = page.getByRole("button", { name: "1 new post" });
  await expect(offer).toBeVisible();
  await expect(page.getByText("Fresh from a friend")).toHaveCount(0);
  await offer.click();
  await expect(page.getByText("Fresh from a friend")).toBeVisible();
  await expect(offer).toHaveCount(0);

  await more.click();
  await expect(page).toHaveURL(origin + "/post/" + long);
  await expect(page.getByRole("link", { name: /Read more/ })).toHaveCount(0);
});

test("moving a post to drafts can be undone", async ({ page }) => {
  await register(page, credentials("undo"));
  await createPost(page, "Second thoughts");
  await page.reload();
  await page
    .getByRole("button", { name: "Options for Second thoughts" })
    .click();
  // An open menu keeps "n" for its own type-ahead.
  await page.keyboard.press("n");
  await expect(page.getByRole("dialog", { name: "New post" })).toHaveCount(0);
  await page.getByRole("menuitem", { name: "Move to drafts" }).click();
  await expect(
    page.getByRole("heading", { name: "Second thoughts" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("It’s back with members.")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Second thoughts" }),
  ).toBeVisible();
});

test("Sprint 3 demo keeps likes and comments consistent across members and reloads", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  try {
    await register(maya, credentials("maya"));
    const title = "An afternoon by the lake";
    const id = await createPost(maya, title);
    await register(jin, credentials("jin"));
    const like = jin.getByRole("button", {
      name: "Like " + title,
      exact: true,
    });
    await like.click();
    await expect(like).toBeEnabled();
    await jin.getByRole("link", { name: "0 comments on " + title }).click();
    await jin.getByLabel("Add a comment").fill("A sunny afternoon");
    await jin.getByRole("button", { name: "Comment", exact: true }).click();
    await expect(jin.locator(".comment-total")).toHaveText("1");
    await maya.goto("/post/" + id);
    await expect(maya.locator(".like-count")).toHaveText("1 like");
    await expect(maya.locator(".comment-total")).toHaveText("1");
    await jin.getByRole("button", { name: "Edit", exact: true }).click();
    await jin.getByLabel("Edit your comment").fill("A quiet afternoon");
    await jin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(jin.locator(".comment-content")).toHaveText(
      "A quiet afternoon",
    );
    await like.click();
    await expect(like).toBeEnabled();
    for (const reader of [jin, maya]) {
      await reader.reload();
      await expect(reader.locator(".like-count")).toHaveText("0 likes");
      await expect(reader.locator(".comment-total")).toHaveText("1");
      await expect(reader.locator(".comment-content")).toHaveText(
        "A quiet afternoon",
      );
    }
    await maya.getByRole("button", { name: "Options for " + title }).click();
    await maya.getByRole("menuitem", { name: "Edit post" }).click();
    const editor = maya.getByRole("dialog", { name: "Edit post" });
    await editor.getByRole("radio", { name: /Only you/ }).check();
    await expect(editor.getByText(/Saving this draft hides/)).toBeVisible();
    await editor.getByRole("radio", { name: /Members/ }).check();
    await expect(editor.getByText(/Saving this draft hides/)).toHaveCount(0);
  } finally {
    await maya.close();
  }
});

test("author names open read-only profiles without drafts or email", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    await createPost(maya, "Shared on the profile");
    const draft = await maya.request.post("/api/posts", {
      headers: { Origin: origin },
      data: {
        title: "Private profile draft",
        content: "Hidden",
        published: false,
      },
    });
    expect(draft.status()).toBe(201);
    await register(jin, credentials("jin"));
    await jin
      .getByRole("article", { name: "Post by " + mayaUser.username })
      .getByRole("link", { name: mayaUser.username, exact: true })
      .click();
    await expect(jin).toHaveURL(origin + "/people/" + mayaUser.username);
    await expect(
      jin.getByRole("heading", { name: mayaUser.username, exact: true }),
    ).toBeVisible();
    await expect(jin.locator(".profile-counts")).toContainText("1 post");
    await expect(jin.getByText("Shared on the profile")).toBeVisible();
    await expect(jin.getByText("Private profile draft")).toHaveCount(0);
    await expect(jin.getByText(mayaUser.email)).toHaveCount(0);
    await jin.goto("/people/nobody_here");
    await expect(
      jin.getByRole("heading", { name: "Nothing to read here." }),
    ).toBeVisible();
    await expect(jin.getByText("We couldn’t find that member.")).toBeVisible();
  } finally {
    await maya.close();
  }
});

test("Sprint 4 demo: follow, follow back and unfollow leave only Maya’s follow", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    const jinUser = await register(jin, credentials("jin"));
    await jin.goto("/people/" + mayaUser.username);
    const follow = jin.getByRole("button", {
      name: "Follow " + mayaUser.username,
      exact: true,
    });
    await follow.click();
    const following = jin.getByRole("button", {
      name: "Following " + mayaUser.username,
      exact: true,
    });
    await expect(following).toHaveAttribute("aria-pressed", "true");
    await expect(jin.locator(".profile-counts")).toContainText("1 follower");
    await jin.getByRole("link", { name: "0 following" }).click();
    await expect(jin).toHaveURL(
      `${origin}/people/${mayaUser.username}/following`,
    );
    await jin.goto(`/people/${jinUser.username}/following`);
    await expect(jin.locator(".people-list")).toContainText(mayaUser.username);

    await maya.goto(`/people/${mayaUser.username}/followers`);
    await expect(maya.locator(".people-list")).toContainText(jinUser.username);
    await expect(maya.locator(".people-list")).toContainText("Follows you");
    await maya
      .getByRole("button", {
        name: "Follow back " + jinUser.username,
        exact: true,
      })
      .click();
    await expect(
      maya.getByRole("button", {
        name: "Following " + jinUser.username,
        exact: true,
      }),
    ).toBeVisible();
    // Your own profile has no follow button.
    await maya.goto("/people/" + mayaUser.username);
    await expect(maya.locator(".profile-counts")).toContainText("1 following");
    await expect(maya.locator(".profile-card button")).toHaveCount(0);

    await jin.goto("/people/" + mayaUser.username);
    await expect(jin.getByText("Follows you")).toBeVisible();
    await following.click();
    await expect(
      jin.getByRole("button", {
        name: "Follow back " + mayaUser.username,
        exact: true,
      }),
    ).toBeVisible();
    for (const reader of [jin, maya]) {
      await reader.goto(`/people/${jinUser.username}/following`);
      await expect(
        reader.getByRole("heading", { name: "Not following anyone yet." }),
      ).toBeVisible();
      await reader.goto(`/people/${mayaUser.username}/following`);
      await expect(reader.locator(".people-list li").first()).toContainText(
        jinUser.username,
      );
    }
  } finally {
    await maya.close();
  }
});

test("Following feed shows only followed members’ published posts", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  const omar = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    await register(omar, credentials("omar"));
    await register(jin, credentials("jin"));
    const ids = [];
    for (let index = 1; index <= 21; index++)
      ids.push(await createPost(maya, `Maya post ${index}`));
    const draft = await maya.request.post("/api/posts", {
      headers: { Origin: origin },
      data: { title: "Maya draft", content: "Private.", published: false },
    });
    expect(draft.status()).toBe(201);
    await createPost(omar, "Omar post");

    await jin.goto("/following");
    await expect(
      jin.getByRole("heading", { name: "No one here yet" }),
    ).toBeVisible();
    await jin.getByRole("link", { name: "Find people on Home" }).click();
    await expect(jin).toHaveURL(origin + "/");
    await expect(
      jin.getByRole("heading", { name: "Omar post", exact: true }),
    ).toBeVisible();

    await jin.goto("/people/" + mayaUser.username);
    const follow = jin.getByRole("button", {
      name: "Follow " + mayaUser.username,
      exact: true,
    });
    await follow.click();
    await expect(
      jin.getByRole("button", { name: "Following " + mayaUser.username }),
    ).toBeVisible();
    // Client-side navigation: the follow must already reach the cached feed.
    await jin.getByRole("link", { name: "Home", exact: true }).first().click();
    await jin.getByRole("link", { name: "Following", exact: true }).click();
    await expect(jin).toHaveURL(origin + "/following");
    await expect(
      jin.getByText("Newest posts from the person you follow."),
    ).toBeVisible();
    await expect(jin.locator(".following-rail")).toContainText(
      "You follow 1 person",
    );
    const cards = jin.locator(".post-list .post-card");
    await expect(cards).toHaveCount(20);
    await jin.getByRole("button", { name: "Load more" }).click();
    await expect(cards).toHaveCount(21);
    await expect(
      jin.getByText("You’re all caught up with the people you follow"),
    ).toBeVisible();
    await expect(jin.getByText("Omar post")).toHaveCount(0);
    await expect(jin.getByText("Maya draft")).toHaveCount(0);

    const unpublished = await maya.request.put(`/api/posts/${ids[20]}`, {
      headers: { Origin: origin },
      data: { title: "Maya post 21", content: "Hidden.", published: false },
    });
    expect(unpublished.status()).toBe(200);
    await jin.reload();
    await expect(
      jin.getByRole("heading", { name: "Maya post 20", exact: true }),
    ).toBeVisible();
    await expect(jin.getByText("Maya post 21")).toHaveCount(0);

    await jin.goto("/people/" + mayaUser.username);
    await jin
      .getByRole("button", { name: "Following " + mayaUser.username })
      .click();
    await expect(follow).toBeVisible();
    await jin.getByRole("link", { name: "Home", exact: true }).first().click();
    await jin.getByRole("link", { name: "Following", exact: true }).click();
    await expect(
      jin.getByRole("heading", { name: "No one here yet" }),
    ).toBeVisible();

    await jin.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(jin).toHaveURL(origin + "/");
    await jin.goto("/following");
    await expect(jin).toHaveURL(origin + "/login?next=/following");
  } finally {
    await maya.close();
    await omar.close();
  }
});

test("Sprint 5 demo: Activity marks opened entries read and drops undone ones", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    const jinUser = await register(jin, credentials("jin"));
    await jin.goto("/activity");
    await expect(
      jin.getByRole("heading", { name: "Nothing here yet." }),
    ).toBeVisible();
    await expect(jin.getByText("Only you can see this.")).toBeVisible();

    const postId = await createPost(jin, "Weekend plans");
    const write = { headers: { Origin: origin } };
    for (const response of [
      await maya.request.put(`/api/people/${jinUser.username}/follow`, write),
      await maya.request.put(`/api/posts/${postId}/like`, write),
      await maya.request.post(`/api/posts/${postId}/comments`, {
        ...write,
        data: { content: "Count me in.", client_id: "activity-0001" },
      }),
    ])
      expect(response.ok()).toBe(true);

    await jin.goto("/activity");
    const unread = jin.locator(".activity-entry[data-unread]");
    await expect(unread).toHaveCount(3);
    await expect(jin.locator(".activity-list blockquote")).toHaveText(
      "Count me in.",
    );
    const marked = () =>
      jin.waitForResponse(
        (response) =>
          /\/api\/activity\/\d+\/read$/.test(response.url()) &&
          response.status() === 204,
      );
    let read = marked();
    await jin.getByRole("link", { name: /commented on Weekend plans/ }).click();
    await read;
    await expect(jin).toHaveURL(`${origin}/post/${postId}`);
    await jin.goBack();
    await expect(unread).toHaveCount(2);
    read = marked();
    await jin.getByRole("link", { name: /started following you/ }).click();
    await read;
    await expect(jin).toHaveURL(`${origin}/people/${mayaUser.username}`);
    await jin.goto("/activity");
    await expect(unread).toHaveCount(1);
    await expect(unread).toContainText("liked Weekend plans");
    await expect(jin.getByRole("heading", { name: "Earlier" })).toBeVisible();
    await jin
      .getByRole("button", {
        name: "Follow back " + mayaUser.username,
        exact: true,
      })
      .click();
    await expect(
      jin.getByRole("button", { name: "Following " + mayaUser.username }),
    ).toBeVisible();

    expect(
      (await maya.request.delete(`/api/posts/${postId}/like`, write)).ok(),
    ).toBe(true);
    const drafted = await jin.request.put(`/api/posts/${postId}`, {
      ...write,
      data: { title: "Weekend plans", content: "Later.", published: false },
    });
    expect(drafted.status()).toBe(200);
    await jin.reload();
    await expect(jin.locator(".activity-entry")).toHaveCount(1);
    await expect(jin.locator(".activity-entry")).toContainText(
      "started following you",
    );
    await expect(jin.getByText("You’re all caught up")).toBeVisible();

    await jin.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(jin).toHaveURL(origin + "/");
    await jin.goto("/activity");
    await expect(jin).toHaveURL(origin + "/login?next=/activity");
  } finally {
    await maya.close();
  }
});

test("Activity unread badge survives reloads, stays private and clears with Mark all as read", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  try {
    await register(maya, credentials("maya"));
    const jinUser = await register(jin, credentials("jin"));
    const postId = await createPost(jin, "Weekend plans");
    const write = { headers: { Origin: origin } };
    expect(
      (
        await maya.request.put(`/api/people/${jinUser.username}/follow`, write)
      ).ok(),
    ).toBe(true);
    expect(
      (await maya.request.put(`/api/posts/${postId}/like`, write)).ok(),
    ).toBe(true);

    const rail = jin.getByRole("complementary", { name: "Main navigation" });
    await jin.goto("/");
    await expect(
      rail.getByRole("link", { name: "Activity, 2 unread", exact: true }),
    ).toBeVisible();
    await expect(rail.locator(".unread-pill")).toHaveText("2");
    await jin.reload();
    await expect(rail.locator(".unread-pill")).toHaveText("2");
    // Maya acted, so she has nothing unread.
    await maya.goto("/");
    await expect(
      maya
        .getByRole("complementary", { name: "Main navigation" })
        .getByRole("link", { name: "Activity", exact: true }),
    ).toBeVisible();
    await expect(maya.locator(".unread-pill")).toHaveCount(0);

    await rail.getByRole("link", { name: "Activity, 2 unread" }).click();
    await expect(jin.locator(".activity-entry[data-unread]")).toHaveCount(2);
    await jin.getByRole("button", { name: "Mark all as read" }).click();
    await expect(jin.locator(".activity-entry[data-unread]")).toHaveCount(0);
    await expect(rail.locator(".unread-pill")).toHaveCount(0);
    await expect(
      jin.getByRole("button", { name: "Mark all as read" }),
    ).toHaveCount(0);
    expect((await jin.request.put("/api/activity/read", write)).status()).toBe(
      204,
    );
    await jin.reload();
    await expect(jin.locator(".activity-entry")).toHaveCount(2);
    await expect(jin.locator(".activity-entry[data-unread]")).toHaveCount(0);

    // A new comment shows on the phone tab bar, which has Activity in place of Drafts.
    expect(
      (
        await maya.request.post(`/api/posts/${postId}/comments`, {
          ...write,
          data: { content: "Count me in.", client_id: "unread-0001" },
        })
      ).ok(),
    ).toBe(true);
    await jin.setViewportSize({ width: 390, height: 844 });
    await jin.goto("/");
    const tabs = jin.getByRole("navigation", { name: "Mobile navigation" });
    await expect(tabs.getByRole("link", { name: "Drafts" })).toHaveCount(0);
    await tabs.getByRole("link", { name: "Activity, 1 unread" }).click();
    await expect(jin).toHaveURL(origin + "/activity");
    await expect(jin.locator(".activity-entry[data-unread]")).toHaveCount(1);

    await jin.setViewportSize({ width: 1280, height: 720 });
    await jin.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(jin).toHaveURL(origin + "/");
    await expect(jin.locator(".unread-pill")).toHaveCount(0);
    expect((await jin.request.get("/api/activity/unread")).status()).toBe(401);
  } finally {
    await maya.close();
  }
});

test("repeated failed sign-ins are paused with a retry time", async ({
  page,
}) => {
  const user = credentials("limited");
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  const signIn = page.getByRole("button", { name: "Sign in", exact: true });
  for (let attempt = 0; attempt < 5; attempt++) {
    const response = page.waitForResponse("**/api/auth/login");
    await signIn.click();
    expect((await response).status()).toBe(401);
  }
  const response = page.waitForResponse("**/api/auth/login");
  await signIn.click();
  expect((await response).status()).toBe(429);
  const alert = page
    .getByRole("alert")
    .filter({ hasText: "try again in 15 minutes" });
  await expect(alert).toBeVisible();
  await expect(
    alert.getByRole("link", { name: "Reset your password" }),
  ).toHaveAttribute("href", "/forgot-password");
});

test("Sprint 6 demo: an operator hides and un-hides a post, members can’t, and the log records both", async ({
  page: omar,
  browser,
}) => {
  const jin = await browser.newPage({ baseURL: origin });
  const maya = await browser.newPage({ baseURL: origin });
  try {
    await register(jin, credentials("jin"));
    await register(maya, credentials("maya"));
    const operator = await register(omar, credentials("omar"));
    execFileSync("python3", [
      "scripts/test-backend.py",
      "operator",
      operator.username,
    ]);
    const postId = await createPost(jin, "Cheap followers");
    const write = { headers: { Origin: origin } };

    // A member has no controls, no log and no API access.
    await maya.goto(`/post/${postId}`);
    await expect(
      maya.getByRole("button", { name: "Options for Cheap followers" }),
    ).toHaveCount(0);
    const denied = await maya.request.put(`/api/posts/${postId}/hidden`, {
      ...write,
      data: { hidden: true, reason: "Not mine to hide" },
    });
    expect(denied.status()).toBe(403);
    await maya.goto("/moderation");
    await expect(maya.getByRole("link", { name: "Moderation" })).toHaveCount(0);
    await expect(
      maya.getByRole("heading", { name: "Moderation log" }),
    ).toHaveCount(0);

    // The operator hides it with a reason.
    await omar.goto(`/post/${postId}`);
    await omar
      .getByRole("button", { name: "Options for Cheap followers" })
      .click();
    await omar.getByRole("menuitem", { name: "Hide post" }).click();
    const dialog = omar.getByRole("alertdialog");
    await expect(
      dialog.getByRole("button", { name: "Hide post" }),
    ).toBeDisabled();
    await dialog.getByLabel(/Reason/).fill("Spam link");
    await dialog.getByRole("button", { name: "Hide post" }).click();
    await expect(dialog).toBeHidden();
    await expect(omar.getByText("Hidden by an operator")).toBeVisible();

    // Gone for members; the author sees it marked.
    await maya.goto(`/post/${postId}`);
    await expect(
      maya.getByRole("heading", { name: "Cheap followers" }),
    ).toHaveCount(0);
    await maya.goto("/");
    await expect(
      maya.getByRole("heading", { name: "Home", exact: true }),
    ).toBeVisible();
    await expect(maya.getByText("Cheap followers")).toHaveCount(0);
    await jin.goto(`/post/${postId}`);
    await expect(jin.getByText("Hidden by an operator")).toBeVisible();
    await expect(jin.getByText("Only you and operators")).toBeVisible();
    await expect(
      jin.getByText("No one can comment while this post is hidden."),
    ).toBeVisible();

    // Un-hide, and both decisions are in the log, newest first.
    await omar.reload();
    await omar
      .getByRole("button", { name: "Options for Cheap followers" })
      .click();
    await omar.getByRole("menuitem", { name: "Un-hide post" }).click();
    await dialog.getByLabel(/Reason/).fill("Link checked, it’s fine");
    await dialog.getByRole("button", { name: "Un-hide post" }).click();
    await expect(dialog).toBeHidden();
    await expect(omar.getByText("Hidden by an operator")).toHaveCount(0);
    await maya.goto(`/post/${postId}`);
    await expect(
      maya.getByRole("heading", { name: "Cheap followers" }),
    ).toBeVisible();

    await omar.getByRole("link", { name: "Moderation" }).click();
    await expect(
      omar.getByRole("heading", { name: "Moderation log" }),
    ).toBeVisible();
    const entries = omar.locator(".moderation-entry");
    await expect(entries).toHaveCount(2);
    await expect(entries.nth(0)).toContainText("Un-hidden");
    await expect(entries.nth(0)).toContainText("Link checked, it’s fine");
    await expect(entries.nth(1)).toContainText("Hidden");
    await expect(entries.nth(1)).toContainText(`by ${operator.username}`);
    await expect(entries.nth(1)).toContainText("Spam link");
  } finally {
    await jin.close();
    await maya.close();
  }
});

// scripts/test-backend.py catches the API's email in this file, one JSON object per line.
function mailTo(address: string) {
  const file = join(process.env.BROWSER_TEST_DIR!, "mail.jsonl");
  if (!existsSync(file)) return [];
  return readFileSync(file, "utf8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line) as { to: string; body: string })
    .filter((message) => message.to === address);
}
async function latestLink(address: string, count: number) {
  await expect.poll(() => mailTo(address).length).toBe(count);
  const link = mailTo(address)
    .at(-1)!
    .body.match(/http\S+#token=\S+/)![0];
  return link.replace("http://127.0.0.1:3100", "");
}

test("Sprint 7 demo: verify an email, recover a lost password, and a reused link fails", async ({
  page,
  browser,
}) => {
  const maya = await register(page, credentials("maya"));
  const verifyLink = await latestLink(maya.email, 1);
  await page.goto("/account");
  const banner = page
    .getByRole("status")
    .filter({ hasText: "Verify your email" });
  await expect(banner).toBeVisible();
  await page.goto(verifyLink);
  await expect(
    page.getByRole("heading", { name: "Your email is verified." }),
  ).toBeVisible();
  expect(page.url()).not.toContain("token");
  await page.goto("/account");
  await expect(
    page.getByRole("heading", { name: "Your account" }),
  ).toBeVisible();
  await expect(banner).toHaveCount(0);

  const jinContext = await browser.newContext();
  const jinPage = await jinContext.newPage();
  const jin = await register(jinPage, credentials("jin"));

  // Maya forgets her password on a new device; her first session should end.
  const recovery = await browser.newContext();
  const recover = await recovery.newPage();
  await recover.goto("/login");
  await recover.getByRole("link", { name: "Forgot password?" }).click();
  await expect(
    recover.getByRole("heading", { name: "Forgot your password?" }),
  ).toBeVisible();
  await recover.waitForLoadState("networkidle");
  await recover.getByLabel("Email", { exact: true }).fill("nobody@example.com");
  await recover.getByRole("button", { name: "Send reset link" }).click();
  await expect(
    recover.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();
  await recover.getByRole("button", { name: "Use a different email" }).click();
  await recover.getByLabel("Email", { exact: true }).fill(maya.email);
  await recover.getByRole("button", { name: "Send reset link" }).click();
  await expect(
    recover.getByRole("button", { name: /Send again in 0:5\d/ }),
  ).toBeDisabled();
  const resetLink = await latestLink(maya.email, 2);
  expect(mailTo("nobody@example.com")).toHaveLength(0);

  await recover.goto(resetLink);
  await expect(
    recover.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  expect(recover.url()).not.toContain("token");
  const newPassword = "Recovered-password-456!";
  await recover.getByLabel("New password").fill(newPassword);
  await recover.getByLabel("Type it again").fill("Something-else-entirely");
  await recover.getByRole("button", { name: "Save and sign in" }).click();
  await expect(
    recover.getByRole("alert").filter({ hasText: "don’t match" }),
  ).toBeVisible();
  await recover.getByLabel("Type it again").fill(newPassword);
  await recover.getByRole("button", { name: "Save and sign in" }).click();
  await expect(recover).toHaveURL(origin + "/");
  await expect(
    recover.getByRole("heading", { name: "Home", exact: true }),
  ).toBeVisible();

  await page.goto("/account");
  await expect(page).toHaveURL(/\/login/);

  await recover.goto(resetLink);
  await expect(
    recover.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  await recover.getByLabel("New password").fill("Another-password-789!");
  await recover.getByLabel("Type it again").fill("Another-password-789!");
  await recover.getByRole("button", { name: "Save and sign in" }).click();
  await expect(
    recover.getByRole("heading", { name: "This link has expired." }),
  ).toBeVisible();
  await expect(
    recover.getByRole("link", { name: "Send a new link" }),
  ).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(maya.email);
  await page.getByLabel("Password", { exact: true }).fill(maya.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "isn’t right" }),
  ).toBeVisible();

  await jinPage.goto("/account");
  await expect(
    jinPage.getByRole("heading", { name: "Your account" }),
  ).toBeVisible();
  await expect(jinPage.getByText(jin.email)).toBeVisible();
  await jinContext.close();
  await recovery.close();
});

test("Sprint 8 demo: a private account shows posts only to followers it approves", async ({
  page: maya,
  browser,
}) => {
  const jin = await browser.newPage({ baseURL: origin });
  const omar = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    const jinUser = await register(jin, credentials("jin"));
    const omarUser = await register(omar, credentials("omar"));
    const postId = await createPost(maya, "Members only");
    const profile = "/people/" + mayaUser.username;
    const button = (page: Page, label: string, name = mayaUser.username) =>
      page.getByRole("button", { name: `${label} ${name}`, exact: true });

    await jin.goto(profile);
    await button(jin, "Follow").click();
    await expect(button(jin, "Following")).toBeVisible();

    await maya.goto("/account");
    await maya.getByRole("button", { name: "Followers you approve" }).click();
    await expect(
      maya.getByRole("button", { name: "Followers you approve" }),
    ).toHaveAttribute("aria-pressed", "true");

    // Omar sees the name and counts only, and a direct link finds nothing.
    await omar.goto(profile);
    await expect(
      omar.getByRole("heading", { name: "This account is private." }),
    ).toBeVisible();
    await expect(omar.locator(".profile-counts")).toContainText("1 post");
    await expect(omar.getByText("Members only")).toHaveCount(0);
    await button(omar, "Follow").click();
    await expect(button(omar, "Requested")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await omar.goto(`/post/${postId}`);
    await expect(
      omar.getByRole("heading", { name: "Nothing to read here." }),
    ).toBeVisible();
    await omar.goto(profile + "/followers");
    await expect(
      omar.getByRole("heading", { name: "This account is private." }),
    ).toBeVisible();

    // Jin already followed, so nothing changes for him.
    await jin.goto(profile);
    await expect(jin.getByText("Members only")).toBeVisible();

    // Everyone is told the real audience.
    await jin.goto(`/post/${postId}`);
    await expect(jin.getByText("Followers the author approves")).toBeVisible();
    await maya.goto(`/post/${postId}`);
    await expect(maya.getByText("Followers you approve")).toBeVisible();
    await maya.goto("/");
    const composer = await openComposer(maya);
    await expect(
      composer.getByRole("radio", { name: /Followers/ }),
    ).toBeVisible();
    await expect(
      composer.getByText("Only followers you approve can read published posts"),
    ).toBeVisible();

    await maya.goto("/activity");
    await expect(maya.locator(".activity-list")).toContainText(
      `${omarUser.username} asked to follow you`,
    );
    await button(maya, "Approve", omarUser.username).click();
    await expect(maya.locator(".activity-list")).toContainText(
      `${omarUser.username} started following you`,
    );
    await omar.goto(profile);
    await expect(omar.getByText("Members only")).toBeVisible();
    await expect(button(omar, "Following")).toBeVisible();

    await maya.goto(profile + "/followers");
    await button(maya, "Remove", jinUser.username).click();
    await expect(maya.locator(".people-list")).not.toContainText(
      jinUser.username,
    );
    await jin.goto(profile);
    await expect(
      jin.getByRole("heading", { name: "This account is private." }),
    ).toBeVisible();
    await button(jin, "Follow").click();
    await expect(button(jin, "Requested")).toBeVisible();

    // Going public approves the waiting request.
    await maya.goto("/account");
    await maya.getByRole("button", { name: "All members" }).click();
    await expect(
      maya.getByRole("button", { name: "All members" }),
    ).toHaveAttribute("aria-pressed", "true");
    await jin.goto(profile);
    await expect(jin.getByText("Members only")).toBeVisible();
    await expect(button(jin, "Following")).toBeVisible();
  } finally {
    await jin.close();
    await omar.close();
  }
});

async function photoFile(page: Page, color: string, name: string) {
  // A real PNG drawn in the browser, so the test needs no fixture files.
  const base64 = await page.evaluate(async (fill) => {
    const canvas = new OffscreenCanvas(640, 480);
    const context = canvas.getContext("2d")!;
    context.fillStyle = fill;
    context.fillRect(0, 0, 640, 480);
    const blob = await canvas.convertToBlob({ type: "image/png" });
    let text = "";
    for (const byte of new Uint8Array(await blob.arrayBuffer()))
      text += String.fromCharCode(byte);
    return btoa(text);
  }, color);
  return { name, mimeType: "image/png", buffer: Buffer.from(base64, "base64") };
}

test("Sprint 9 demo: photos reach only members who may read the post", async ({
  page: jin,
  browser,
}) => {
  const maya = await browser.newPage({ baseURL: origin });
  const omar = await browser.newPage({ baseURL: origin });
  try {
    const jinUser = await register(jin, credentials("jin"));
    await register(maya, credentials("maya"));
    await register(omar, credentials("omar"));
    await maya.goto("/people/" + jinUser.username);
    await maya
      .getByRole("button", { name: `Follow ${jinUser.username}`, exact: true })
      .click();
    await expect(
      maya.getByRole("button", {
        name: `Following ${jinUser.username}`,
        exact: true,
      }),
    ).toBeVisible();

    await jin.goto("/");
    const composer = await openComposer(jin);
    await composer.getByLabel("Title", { exact: true }).fill("Harbour walk");
    await composer
      .getByLabel("Your thought", { exact: true })
      .fill("Two views from this morning.");
    await composer.getByRole("radio", { name: /Members/ }).check();
    const picker = composer.getByLabel("Choose photos");
    await picker.setInputFiles([
      await photoFile(jin, "#1f6f8b", "sea.png"),
      await photoFile(jin, "#e9b44c", "sun.png"),
    ]);
    const tiles = composer.getByRole("list", { name: "Photos in this post" });
    await expect(tiles.locator("li:not([data-uploading])")).toHaveCount(2);
    await composer.getByRole("button", { name: "Remove photo 1" }).click();
    await picker.setInputFiles([await photoFile(jin, "#9b2226", "boat.png")]);
    await expect(tiles.locator("li:not([data-uploading])")).toHaveCount(2);
    await expect(composer.getByText("2 / 4")).toBeVisible();
    const created = jin.waitForResponse(
      (response) =>
        response.url().endsWith("/api/posts") &&
        response.request().method() === "POST",
    );
    await composer.getByRole("button", { name: "Post", exact: true }).click();
    const post = (await (await created).json()).data;
    expect(post.photos).toHaveLength(2);

    // Maya follows Jin: both photos load in Home.
    await maya.goto("/");
    const card = maya.locator("article", { hasText: "Harbour walk" });
    const images = card.locator(".post-photos img");
    await expect(images).toHaveCount(2);
    await expect(images.first()).toHaveAttribute(
      "alt",
      "Photo 1 of 2 from “Harbour walk”",
    );
    await expect
      .poll(() =>
        images.evaluateAll((all) =>
          all.every((image) => (image as HTMLImageElement).naturalWidth > 0),
        ),
      )
      .toBe(true);
    const src = await images.first().getAttribute("src");

    // A photo opens whole, and the arrows move through the rest.
    await card.getByRole("button", { name: /Open photo 1 of 2/ }).click();
    const viewer = maya.getByRole("dialog");
    await expect(viewer.locator("img")).toHaveAttribute("src", src!);
    await maya.keyboard.press("ArrowRight");
    await expect(viewer.getByText("2 of 2", { exact: true })).toBeVisible();
    await viewer.getByRole("button", { name: "Next photo" }).click();
    await expect(viewer.getByText("1 of 2", { exact: true })).toBeVisible();
    await maya.keyboard.press("Escape");
    await expect(viewer).toHaveCount(0);
    await expect(
      card.getByRole("button", { name: /Open photo 1 of 2/ }),
    ).toBeFocused();

    expect((await maya.request.get(src!)).headers()["content-type"]).toBe(
      "image/jpeg",
    );

    // Signed-out visitors get nothing.
    const guest = await browser.newContext({ baseURL: origin });
    expect((await guest.request.get(`/api/posts/${post.id}`)).status()).toBe(
      401,
    );
    await guest.close();

    // Private: Omar isn't approved, so no post and no photo links.
    await jin.goto("/account");
    await jin.getByRole("button", { name: "Followers you approve" }).click();
    await expect(
      jin.getByRole("button", { name: "Followers you approve" }),
    ).toHaveAttribute("aria-pressed", "true");
    await omar.goto(`/post/${post.id}`);
    await expect(
      omar.getByRole("heading", { name: "Nothing to read here." }),
    ).toBeVisible();
    await expect(omar.locator(".post-photos img")).toHaveCount(0);

    // Drafts hide the photos from Maya; deleting removes the files.
    const update = await jin.request.put(`/api/posts/${post.id}`, {
      headers: { Origin: origin },
      data: { title: post.title, content: post.content, published: false },
    });
    expect(update.status()).toBe(200);
    expect((await update.json()).data.photos).toHaveLength(2);
    await maya.goto(`/post/${post.id}`);
    await expect(
      maya.getByRole("heading", { name: "Nothing to read here." }),
    ).toBeVisible();
    const removed = await jin.request.delete(`/api/posts/${post.id}`, {
      headers: { Origin: origin },
    });
    expect(removed.status()).toBe(204);
    expect((await maya.request.get(src!)).status()).toBe(404);
  } finally {
    await maya.close();
    await omar.close();
  }
});

test("signing in returns to the profile, list or history page that asked for it", async ({
  page,
}) => {
  const user = await register(page, credentials("back"));
  for (const path of [
    `/people/${user.username}`,
    `/people/${user.username}/followers`,
    "/history",
  ]) {
    await page.context().clearCookies();
    await page.goto(path);
    await expect(page).toHaveURL(`${origin}/login?next=${path}`);
    await page.getByLabel("Email", { exact: true }).fill(user.email);
    await page.getByLabel("Password", { exact: true }).fill(user.password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(origin + path);
  }
  // A session that ends while the page is open keeps your place too.
  await page.route("**/api/activity", (route) =>
    route.fulfill({ status: 401, json: { message: "Session expired." } }),
  );
  await page.goto("/activity");
  await expect(
    page.getByRole("link", { name: "Sign in again" }),
  ).toHaveAttribute("href", "/login?reason=expired&next=/activity");
});

test("a declined follow request stops showing as Requested", async ({
  page: maya,
  browser,
}) => {
  const jin = await browser.newPage({ baseURL: origin });
  try {
    const mayaUser = await register(maya, credentials("maya"));
    const jinUser = await register(jin, credentials("jin"));
    const setting = await maya.request.put("/api/account/privacy", {
      headers: { Origin: origin },
      data: { private: true },
    });
    expect(setting.status()).toBe(200);
    await jin.goto("/people/" + mayaUser.username);
    const button = (label: string) =>
      jin.getByRole("button", {
        name: `${label} ${mayaUser.username}`,
        exact: true,
      });
    await button("Follow").click();
    await expect(button("Requested")).toBeVisible();
    const declined = await maya.request.delete(
      `/api/account/follow-requests/${jinUser.username}`,
      { headers: { Origin: origin } },
    );
    expect(declined.status()).toBe(200);
    // Coming back to the tab reloads the profile; SWR allows that once every 5 seconds.
    await expect(async () => {
      await jin.evaluate(() => window.dispatchEvent(new Event("focus")));
      await expect(button("Follow")).toBeVisible({ timeout: 500 });
    }).toPass({ timeout: 15_000 });
  } finally {
    await jin.close();
  }
});

test("photos aren’t downloaded again on refresh, and deleting an open post shows no error", async ({
  page,
}) => {
  await register(page, credentials("photos"));
  const composer = await openComposer(page);
  await composer.getByLabel("Title", { exact: true }).fill("One photo");
  await composer.getByLabel("Your thought", { exact: true }).fill("Once.");
  await composer.getByRole("radio", { name: /Members/ }).check();
  await composer
    .getByLabel("Choose photos")
    .setInputFiles([await photoFile(page, "#1f6f8b", "sea.png")]);
  await composer.getByRole("button", { name: "Post", exact: true }).click();
  await expect(composer).not.toBeVisible();
  let downloads = 0;
  page.on("request", (request) => {
    if (request.url().includes("/api/media/posts/")) downloads += 1;
  });
  await page.goto("/mine");
  const image = page.locator(".post-photos img");
  await expect
    .poll(() =>
      image.evaluate((element) => (element as HTMLImageElement).naturalWidth),
    )
    .toBeGreaterThan(0);
  const before = downloads;
  // Links carry their expiry in whole seconds, so a later refetch signs a different one.
  await page.waitForTimeout(1100);
  const refetched = page.waitForResponse((response) =>
    response.url().includes("/api/posts/mine?published=true"),
  );
  await page.getByRole("button", { name: "Refresh posts" }).click();
  await refetched;
  await expect(
    page.getByRole("button", { name: "Refresh posts" }),
  ).toBeEnabled();
  expect(downloads).toBe(before);

  await page.getByRole("link", { name: "One photo", exact: true }).click();
  await expect(page).toHaveURL(/\/post\/\d+$/);
  await page.evaluate(() => {
    new MutationObserver(() => {
      if (document.querySelector(".error-state"))
        document.documentElement.dataset.sawError = "yes";
    }).observe(document.body, { childList: true, subtree: true });
  });
  await page.getByRole("button", { name: "Options for One photo" }).click();
  await page.getByRole("menuitem", { name: "Delete post" }).click();
  await page.getByRole("button", { name: "Delete post" }).click();
  await expect(page).toHaveURL(origin + "/mine");
  await expect(page.locator("html")).not.toHaveAttribute("data-saw-error");
});

test("a failed verification or page of comments can be tried again", async ({
  page,
}) => {
  await register(page, credentials("retry"));
  const postId = await createPost(page, "Long thread");
  for (let index = 0; index < 21; index++)
    expect(
      (
        await page.request.post(`/api/posts/${postId}/comments`, {
          headers: { Origin: origin },
          data: { content: `Note ${index}`, client_id: `retry-note-${index}` },
        })
      ).status(),
    ).toBe(201);
  let failing = true;
  await page.route("**/comments?cursor=*", (route) =>
    failing
      ? route.fulfill({ status: 503, json: { message: "Not right now." } })
      : route.continue(),
  );
  await page.goto(`/post/${postId}`);
  const comments = page.locator("#comments");
  await comments.getByRole("button", { name: "Load more comments" }).click();
  await expect(comments.getByRole("alert")).toContainText("Not right now.");
  failing = false;
  await comments.getByRole("button", { name: "Try again" }).click();
  await expect(comments.getByText("Note 20", { exact: true })).toBeVisible();

  let attempts = 0;
  await page.route("**/api/auth/verify-email", (route) =>
    ++attempts === 1
      ? route.fulfill({ status: 503, json: { message: "Not right now." } })
      : route.fulfill({ json: { verified: true } }),
  );
  await page.goto(`/verify-email#token=${"a".repeat(43)}`);
  await expect(
    page.getByRole("heading", { name: "That didn’t go through." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    page.getByRole("heading", { name: "Your email is verified." }),
  ).toBeVisible();
});
