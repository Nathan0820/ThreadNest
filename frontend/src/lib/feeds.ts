import type { ScopedMutator } from "swr";
import { unstable_serialize } from "swr/infinite";
import type { FeedScope, PostPage } from "@/lib/types";

const scopes: FeedScope[] = ["home", "mine", "drafts"];
const firstPage: Record<FeedScope, string> = {
  home: "/api/posts?paged=true",
  mine: "/api/posts/mine?published=true&paged=true",
  drafts: "/api/posts/mine?published=false&paged=true",
};
// One stable getKey per feed, so unstable_serialize finds the same list again.
export const feedKey = Object.fromEntries(
  scopes.map((scope) => [
    scope,
    (index: number, previous: PostPage | null) =>
      index === 0
        ? firstPage[scope]
        : previous?.next_cursor
          ? `${firstPage[scope]}&cursor=${encodeURIComponent(previous.next_cursor)}`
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
  Object.values(firstPage).some((path) => key.startsWith(path));

// Filtered mutate() skips useSWRInfinite lists, so each feed is named by its own key.
export async function refreshPosts(mutate: ScopedMutator) {
  // Drop cached pages first, so every loaded page is fetched again, not only page 1.
  await mutate(isFeedPage, undefined, { revalidate: false });
  await Promise.all([
    mutate((key) => isPostKey(key) && !isFeedPage(key)),
    ...scopes.map((scope) => mutate(unstable_serialize(feedKey[scope]))),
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
