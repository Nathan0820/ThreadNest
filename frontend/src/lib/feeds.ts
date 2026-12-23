import type { ScopedMutator } from "swr";
import { unstable_serialize } from "swr/infinite";
import type { FeedScope, Post, PostPage } from "@/lib/types";

const scopes: FeedScope[] = ["home", "following", "mine", "drafts"];
const firstPage: Record<FeedScope, string> = {
  home: "/api/posts",
  following: "/api/posts/following",
  mine: "/api/posts/mine?published=true",
  drafts: "/api/posts/mine?published=false",
};
const cursorPrefix = (path: string) =>
  path + (path.includes("?") ? "&" : "?") + "cursor=";
type PageKey = (
  index: number,
  previous: { next_cursor: string | null } | null,
) => string | null;
const pager =
  (path: string): PageKey =>
  (index, previous) =>
    index === 0
      ? path
      : previous?.next_cursor
        ? cursorPrefix(path) + encodeURIComponent(previous.next_cursor)
        : null;
// One stable getKey per feed, so unstable_serialize finds the same list again.
export const feedKey = Object.fromEntries(
  scopes.map((scope) => [scope, pager(firstPage[scope])]),
) as Record<FeedScope, PageKey>;
export const activityKey = pager("/api/activity");
export const unreadKey = "/api/activity/unread";
export const moderationKey = pager("/api/moderation");
// Profile lists are opened by name, so their getKeys are made on first visit and kept.
const profilePaths = new Map<string, PageKey>();
export function peopleKey(
  username: string,
  list: "posts" | "followers" | "following",
) {
  const path = `/api/people/${username}/${list}`;
  if (!profilePaths.has(path)) profilePaths.set(path, pager(path));
  return profilePaths.get(path)!;
}
const allFeeds = () => [
  ...Object.values(feedKey),
  ...[...profilePaths].flatMap(([path, key]) =>
    path.endsWith("/posts") ? [key] : [],
  ),
];
const isPostKey = (key: unknown) =>
  typeof key === "string" &&
  (key.startsWith("/api/posts") || key.startsWith("/api/people/"));
const isPageOf = (paths: Iterable<string>) => (key: unknown) =>
  typeof key === "string" &&
  [...paths].some((path) => key === path || key.startsWith(cursorPrefix(path)));
const isFeedPage = (key: unknown) =>
  isPageOf([...Object.values(firstPage), ...profilePaths.keys()])(key);

// Filtered mutate() skips useSWRInfinite lists, so each feed is named by its own key.
// `deleted` skips that post's own page, which would show a 404 just before you leave it.
export async function refreshPosts(mutate: ScopedMutator, deleted?: number) {
  // Drop cached pages first, so every loaded page is fetched again, not only page 1.
  await mutate(isFeedPage, undefined, { revalidate: false });
  await Promise.all([
    mutate(
      (key) =>
        isPostKey(key) && !isFeedPage(key) && key !== `/api/posts/${deleted}`,
    ),
    ...allFeeds().map((key) => mutate(unstable_serialize(key))),
  ]);
}

// Change one post in every cached feed and its detail view, without refetching.
export async function updateCachedPost(
  mutate: ScopedMutator,
  id: number,
  changes: Partial<Post>,
) {
  const swap = (post: Post) =>
    post.id === id ? { ...post, ...changes } : post;
  await Promise.all([
    mutate(
      `/api/posts/${id}`,
      (current?: { data: Post }) => current && { data: swap(current.data) },
      { revalidate: false },
    ),
    ...allFeeds().map((key) =>
      mutate(
        unstable_serialize(key),
        (pages?: PostPage[]) =>
          pages?.map((page) => ({ ...page, items: page.items.map(swap) })),
        { revalidate: false },
      ),
    ),
  ]);
}

// After a follow or unfollow: profile counts, every loaded follower list, the Following feed
// and Activity (for Follow back).
export async function refreshPeople(mutate: ScopedMutator) {
  const lists = [...profilePaths].filter(([path]) => !path.endsWith("/posts"));
  lists.push(
    [firstPage.following, feedKey.following],
    ["/api/activity", activityKey],
  );
  // As in refreshPosts: drop cached pages so every loaded page is fetched again.
  await mutate(isPageOf(lists.map(([path]) => path)), undefined, {
    revalidate: false,
  });
  await Promise.all([
    mutate(
      (key) =>
        typeof key === "string" &&
        key.startsWith("/api/people/") &&
        !isFeedPage(key),
    ),
    ...lists.map(([, key]) => mutate(unstable_serialize(key))),
  ]);
}

// Sign-in and sign-out drop everything, so no account sees another's private posts.
export async function clearCache(mutate: ScopedMutator) {
  await Promise.all([
    mutate(() => true, undefined, { revalidate: false }),
    ...[
      ...Object.values(feedKey),
      ...profilePaths.values(),
      activityKey,
      moderationKey,
    ].map((key) =>
      mutate(unstable_serialize(key), undefined, {
        revalidate: false,
      }),
    ),
  ]);
}
