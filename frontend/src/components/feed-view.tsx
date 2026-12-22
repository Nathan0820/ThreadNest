"use client";
import { apiDate } from "@/lib/api-date";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Fragment, useState } from "react";
import useSWR from "swr";
import useSWRInfinite from "swr/infinite";
import {
  LockKeyhole,
  ArrowLeft,
  ArrowUp,
  ArrowRight,
  CircleAlert,
  EyeOff,
  FilePenLine,
  UsersRound,
  Loader2,
  RefreshCw,
  Shuffle,
  SquarePen,
} from "lucide-react";
import { useApp } from "@/components/app-shell";
import { Comments } from "@/components/comments";
import { PostCard } from "@/components/post-card";
import { prompts } from "@/components/landing";
import { UserAvatar } from "@/components/user-avatar";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ClientError, clientRequest, errorMessage } from "@/lib/client-api";
import { feedKey } from "@/lib/feeds";
import type { FeedScope, Post, PostPage, Profile } from "@/lib/types";
import { cn } from "@/lib/utils";

// Varied line lengths so a loading feed reads like posts, not a grid of blocks.
const skeletonShapes = [
  { title: "58%", lines: ["100%", "72%"] },
  { title: "44%", lines: ["94%", "100%", "38%"] },
  { title: "66%", lines: ["81%"] },
];
export function FeedSkeleton({
  count = 3,
  detail = false,
}: {
  count?: number;
  detail?: boolean;
}) {
  return (
    <div role="status" aria-label="Loading posts">
      {Array.from({ length: count }, (_, key) => {
        const shape = skeletonShapes[key % skeletonShapes.length];
        const lines = detail ? ["100%", "96%", "100%", "64%"] : shape.lines;
        return (
          <div className="post-card skeleton-post" key={key} aria-hidden="true">
            <Skeleton className="size-10 shrink-0 rounded-full" />
            <div className="post-main">
              <div className="post-byline">
                <Skeleton className="h-3 w-24" />
                <Skeleton className="h-2.5 w-10" />
              </div>
              <div className="skeleton-title">
                <Skeleton style={{ width: shape.title }} />
              </div>
              {lines.map((width, line) => (
                <div className="skeleton-line" key={line}>
                  <Skeleton style={{ width }} />
                </div>
              ))}
              <div className="post-actions">
                <Skeleton className="h-2.5 w-16" />
                <Skeleton className="h-2.5 w-20" />
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
export function ErrorState({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  const pathname = usePathname();
  const expired = error instanceof ClientError && error.status === 401;
  // A 404 won't change on retry, so offer a way out instead.
  const missing = error instanceof ClientError && error.status === 404;
  return (
    <div className="empty-state error-state" role="alert">
      <span className="empty-icon">
        <CircleAlert size={24} />
      </span>
      <h2>
        {expired
          ? "Let’s get you signed in."
          : missing
            ? "Nothing to read here."
            : "A little interruption."}
      </h2>
      <p>{errorMessage(error)}</p>
      {expired ? (
        <Button asChild>
          <Link href={`/login?reason=expired&next=${pathname}`}>
            Sign in again
          </Link>
        </Button>
      ) : missing ? (
        <Button asChild variant="outline">
          <Link href="/">
            <ArrowLeft size={15} />
            Back to Home
          </Link>
        </Button>
      ) : (
        <Button variant="outline" onClick={retry}>
          <RefreshCw size={15} />
          Try again
        </Button>
      )}
    </div>
  );
}
// Retry, Load more or the end of the list, under every paged list.
export function FeedFooter({
  error,
  retry,
  hasMore,
  loadingMore,
  more,
  label = "Load more",
  end,
}: {
  error: unknown;
  retry: () => void;
  hasMore: boolean;
  loadingMore: boolean;
  more: () => void;
  label?: string;
  end?: string;
}) {
  return error ? (
    <div className="feed-more" role="alert">
      <p>
        <CircleAlert size={15} />
        {errorMessage(error)}
      </p>
      <Button variant="outline" onClick={retry}>
        <RefreshCw size={15} />
        Try again
      </Button>
    </div>
  ) : hasMore ? (
    <div className="feed-more">
      <Button variant="outline" onClick={more} disabled={loadingMore}>
        {loadingMore && <Loader2 className="animate-spin" size={15} />}
        {loadingMore ? "Loading…" : label}
      </Button>
    </div>
  ) : end ? (
    <div className="feed-end">
      <span />
      {end}
      <span />
    </div>
  ) : null;
}
const copy = {
  home: {
    title: "Home",
    description: "Newest first. Only signed-in members can read this feed.",
    empty: "A quiet start.",
    hint: "Be the first to put a thought out into the world.",
    action: "Write the first post",
  },
  following: {
    title: "Home",
    description: "Newest posts from the people you follow.",
    empty: "No one here yet",
    hint: "Tap a name on any post to see their profile and follow them. Their new posts show up here.",
    action: "Find people on Home",
  },
  mine: {
    title: "Your posts",
    description: "Everything you’ve written, shared or private.",
    empty: "Your story starts here.",
    hint: "The posts you share will have a home right here.",
    action: "Write a post",
  },
  drafts: {
    title: "Your posts",
    description: "Everything you’ve written, shared or private.",
    empty: "Room for a work in progress.",
    hint: "Save a thought as a draft. It stays private until you’re ready to share.",
    action: "Start a draft",
  },
};
function dayLabel(value: string, today: Date) {
  const date = apiDate(value);
  if (date.toDateString() === today.toDateString()) return "Today";
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
  return date.toLocaleDateString(undefined, {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}
export function FeedView({ scope }: { scope: FeedScope }) {
  const { user, compose, unavailable, writing } = useApp();
  const info = copy[scope];
  const home = scope === "home" || scope === "following";
  // Shares the profile's cache key, so following someone updates this count too.
  const { data: me } = useSWR<Profile>(
    user && scope === "following" ? `/api/people/${user.username}` : null,
    clientRequest,
  );
  const followed = me?.following_count;
  const router = useRouter();
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<PostPage>(
      user ? feedKey[scope] : () => null,
      clientRequest,
      // Home doesn't reshuffle under a reader; the "new posts" check below asks first.
      { shouldRetryOnError: false, revalidateOnFocus: scope !== "home" },
    );
  const posts = data?.flatMap((page) => page.items) ?? [];
  const today = new Date();
  const days = posts.map((post) => dayLabel(post.created_at, today));
  const { data: latest } = useSWR<PostPage>(
    user && scope === "home" && data ? "/api/posts?limit=20" : null,
    clientRequest,
    { refreshInterval: 60_000, shouldRetryOnError: false },
  );
  const seen = new Set(posts.map((post) => post.id));
  const fresh =
    latest && posts.length
      ? latest.items.filter(
          (post) =>
            !seen.has(post.id) && post.created_at >= posts[0].created_at,
        ).length
      : 0;
  function showFresh() {
    mutate();
    window.scrollTo({ top: 0 });
  }
  const hasMore = !!data?.at(-1)?.next_cursor;
  const loadingMore = !!data && size > data.length && !error;
  const [prompt, setPrompt] = useState(0);
  return (
    <>
      <header className="feed-header">
        <div>
          <h1>{info.title}</h1>
          {!home && <p>{info.description}</p>}
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Refresh posts"
          onClick={() => mutate()}
          disabled={isValidating}
        >
          <RefreshCw className={cn(isValidating && "animate-spin")} size={17} />
        </Button>
      </header>
      {home && (
        <div className="personal-tabs">
          <Link
            href="/"
            aria-current={scope === "home" ? "page" : undefined}
            className={cn(scope === "home" && "selected")}
          >
            Everyone
          </Link>
          <Link
            href="/following"
            aria-current={scope === "following" ? "page" : undefined}
            className={cn(scope === "following" && "selected")}
          >
            Following
          </Link>
        </div>
      )}
      {home && (
        <p className="visibility">
          <UsersRound size={14} />
          {scope === "following" && followed
            ? `Newest posts from the ${followed === 1 ? "person" : `${followed} people`} you follow.`
            : info.description}
        </p>
      )}
      {scope === "following" ? null : scope === "home" ? (
        <>
          <div className="feed-composer">
            <UserAvatar
              name={user?.username || "You"}
              pictureId={user?.picture_id}
            />
            <button
              onClick={() => compose(undefined, prompts[prompt])}
              className="composer-prompt"
            >
              <span key={prompt}>{prompts[prompt]}</span>
              <small>
                <LockKeyhole size={12} /> Private until you post
              </small>
            </button>
            <button
              type="button"
              className="composer-shuffle"
              aria-label="Show another writing prompt"
              onClick={() => setPrompt((prompt + 1) % prompts.length)}
            >
              <Shuffle size={15} />
            </button>
            <Button
              onClick={() => compose(undefined, prompts[prompt])}
              className="composer-post-button"
            >
              Write
            </Button>
          </div>
        </>
      ) : (
        <>
          <div className="personal-tabs">
            <Link
              href="/mine"
              aria-current={scope === "mine" ? "page" : undefined}
              className={cn(scope === "mine" && "selected")}
            >
              <UsersRound size={15} /> Published {writing?.published_total}
            </Link>
            <Link
              href="/drafts"
              aria-current={scope === "drafts" ? "page" : undefined}
              className={cn(scope === "drafts" && "selected")}
            >
              <LockKeyhole size={14} /> Drafts {writing?.draft_total}
            </Link>
          </div>
          <p className="visibility">
            {scope === "drafts" ? (
              <>
                <LockKeyhole size={14} />
                Only you can see drafts, even with the link.
              </>
            ) : (
              <>
                <UsersRound size={14} />
                {user?.is_private
                  ? "Only followers you approve can read these posts."
                  : "Only signed-in members can read these posts."}
              </>
            )}
          </p>
        </>
      )}
      {unavailable && !user ? (
        <ErrorState
          error={
            new ClientError(
              503,
              "We can’t verify your session right now. Please try again.",
            )
          }
          retry={() => router.refresh()}
        />
      ) : isLoading || !user ? (
        <FeedSkeleton />
      ) : error && !data ? (
        <ErrorState error={error} retry={() => mutate()} />
      ) : posts.length ? (
        <div className="post-list" aria-busy={isValidating}>
          <div className="fresh-posts" role="status">
            {fresh > 0 && (
              <Button size="sm" onClick={showFresh}>
                <ArrowUp size={14} />
                {fresh === 1
                  ? "1 new post"
                  : `${fresh}${latest?.next_cursor && fresh === latest.items.length ? "+" : ""} new posts`}
              </Button>
            )}
          </div>
          {posts.map((post, index) => (
            <Fragment key={post.id}>
              {home && days[index] !== days[index - 1] && (
                <h2 className="day">{days[index]}</h2>
              )}
              <PostCard post={post} />
            </Fragment>
          ))}
          <FeedFooter
            error={error}
            retry={() => mutate()}
            hasMore={hasMore}
            loadingMore={loadingMore}
            more={() => setSize(size + 1)}
            end={
              scope === "drafts"
                ? "That’s every draft."
                : scope === "following"
                  ? "You’re all caught up with the people you follow"
                  : "You’re all caught up"
            }
          />
        </div>
      ) : (
        <div className="empty-state">
          <span className="empty-icon">
            {scope === "following" ? (
              <UsersRound size={26} />
            ) : scope === "drafts" ? (
              <FilePenLine size={26} />
            ) : (
              <SquarePen size={26} />
            )}
          </span>
          <h2>{followed ? "Nothing new yet" : info.empty}</h2>
          <p>
            {followed
              ? "The people you follow haven’t shared a post yet."
              : info.hint}
          </p>
          {scope === "following" ? (
            <Button asChild>
              <Link href="/">{info.action}</Link>
            </Button>
          ) : (
            <Button variant="outline" onClick={() => compose()}>
              {info.action}
              <ArrowRight size={15} />
            </Button>
          )}
        </div>
      )}
    </>
  );
}
export function PostDetail({ id }: { id: string }) {
  const { user } = useApp();
  const { data, error, isLoading, mutate } = useSWR<{ data: Post }>(
    user ? `/api/posts/${id}` : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
  const post = data?.data;
  const mine = !!user && post?.author_id === user.id;
  // Your own setting is fresher than the one cached with the post.
  const isPrivate = mine ? user.is_private : post?.author_is_private;
  return (
    <>
      <header className="detail-header">
        <Link href="/">
          <ArrowLeft size={17} /> Home
        </Link>
      </header>
      {isLoading ? (
        <FeedSkeleton count={1} detail />
      ) : error ? (
        <ErrorState error={error} retry={() => mutate()} />
      ) : data ? (
        <>
          <PostCard post={data.data} detail />
          <aside className="post-info">
            <section>
              <h2>About this post</h2>
              <p>Who can read it</p>
              <strong>
                {data.data.published && data.data.hidden ? (
                  <>
                    <EyeOff size={15} />{" "}
                    {mine
                      ? "Only you and operators"
                      : "Its author and operators"}
                  </>
                ) : data.data.published ? (
                  <>
                    <UsersRound size={15} />{" "}
                    {!isPrivate
                      ? "Signed-in members"
                      : mine
                        ? "Followers you approve"
                        : "Followers the author approves"}
                  </>
                ) : (
                  <>
                    <LockKeyhole size={15} /> Only you
                  </>
                )}
              </strong>
              <p>Who can change it</p>
              <strong>{mine ? "Only you" : "Only the author"}</strong>
              <p>
                {data.data.published && !data.data.hidden
                  ? isPrivate
                    ? "Sharing the link won’t let anyone else in."
                    : "Sharing the link still requires sign-in."
                  : "Sharing the link won’t give anyone access."}
              </p>
            </section>
          </aside>
          <Comments post={data.data} />
        </>
      ) : null}
    </>
  );
}
