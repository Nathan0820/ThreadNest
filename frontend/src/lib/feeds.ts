import type { ScopedMutator } from "swr";
import { unstable_serialize } from "swr/infinite";
import type { FeedScope, Post, PostPage } from "@/lib/types";

const scopes: FeedScope[] = ["home", "mine", "drafts"];
const firstPage: Record<FeedScope, string> = {
  home: "/api/posts",
  mine: "/api/posts/mine?published=true",
  drafts: "/api/posts/mine?published=false",
};
const cursorPrefix = (path: string) =>
  path + (path.includes("?") ? "&" : "?") + "cursor=";
// One stable getKey per feed, so unstable_serialize finds the same list again.
export const feedKey = Object.fromEntries(
  scopes.map((scope) => [
    scope,
    (index: number, previous: PostPage | null) =>
      index === 0
        ? firstPage[scope]
        : previous?.next_cursor
          ? cursorPrefix(firstPage[scope]) +
            encodeURIComponent(previous.next_cursor)
          : null,
  ]),
) as Record<
  FeedScope,
  (index: number, previous: PostPage | null) => string | null
>;
const isPostKey = (key: unknown) =>
  typeof key === "string" && key.startsWith("/api/posts");
const isFeedPage = (key: unknown) =>
  typeof key === "string" &&
  Object.values(firstPage).some(
    (path) => key === path || key.startsWith(cursorPrefix(path)),
  );

// Filtered mutate() skips useSWRInfinite lists, so each feed is named by its own key.
export async function refreshPosts(mutate: ScopedMutator) {
  // Drop cached pages first, so every loaded page is fetched again, not only page 1.
  await mutate(isFeedPage, undefined, { revalidate: false });
  await Promise.all([
    mutate((key) => isPostKey(key) && !isFeedPage(key)),
    ...scopes.map((scope) => mutate(unstable_serialize(feedKey[scope]))),
  ]);
}

// Copy one post's like state into every cached feed and its detail view, without refetching.
export async function setCachedLikes(
  mutate: ScopedMutator,
  { id, like_count, liked_by_me }: Post,
) {
  const swap = (post: Post) =>
    post.id === id ? { ...post, like_count, liked_by_me } : post;
  await Promise.all([
    mutate(
      `/api/posts/${id}`,
      (current?: { data: Post }) => current && { data: swap(current.data) },
      { revalidate: false },
    ),
    ...scopes.map((scope) =>
      mutate(
        unstable_serialize(feedKey[scope]),
        (pages?: PostPage[]) =>
          pages?.map((page) => ({ ...page, items: page.items.map(swap) })),
        { revalidate: false },
      ),
    ),
  ]);
}

// Sign-in and sign-out drop everything, so no account sees another's private posts.
export async function clearCache(mutate: ScopedMutator) {
  await Promise.all([
    mutate(() => true, undefined, { revalidate: false }),
    ...scopes.map((scope) =>
      mutate(unstable_serialize(feedKey[scope]), undefined, {
        revalidate: false,
      }),
    ),
  ]);
}
