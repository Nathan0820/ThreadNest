"use client";
import Link from "next/link";
import useSWR from "swr";
import useSWRInfinite from "swr/infinite";
import { ArrowLeft, SquarePen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useApp } from "@/components/app-shell";
import { ErrorState, FeedFooter, FeedSkeleton } from "@/components/feed-view";
import { PostCard } from "@/components/post-card";
import { UserAvatar } from "@/components/user-avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { clientRequest } from "@/lib/client-api";
import { profileFeedKey } from "@/lib/feeds";
import type { PostPage, Profile } from "@/lib/types";

export function ProfileView({ username }: { username: string }) {
  const { user } = useApp();
  const profile = useSWR<Profile>(
    user ? `/api/people/${username}` : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<PostPage>(
      user && profile.data ? profileFeedKey(username) : () => null,
      clientRequest,
      { shouldRetryOnError: false },
    );
  const posts = data?.flatMap((page) => page.items) ?? [];
  const count = profile.data?.post_count;
  return (
    <>
      <header className="detail-header">
        <Link href="/">
          <ArrowLeft size={17} /> Home
        </Link>
      </header>
      {profile.error ? (
        <ErrorState error={profile.error} retry={() => profile.mutate()} />
      ) : (
        <>
          <section className="profile-card" aria-busy={!profile.data}>
            <UserAvatar
              name={username}
              pictureId={profile.data?.picture_id}
              className="profile-avatar"
            />
            <div>
              <h1>{username}</h1>
              <div className="profile-counts">
                {count === undefined ? (
                  <Skeleton className="h-3 w-16" />
                ) : (
                  <>
                    <strong>{count}</strong> {count === 1 ? "post" : "posts"}
                  </>
                )}
              </div>
            </div>
          </section>
          <h2 className="profile-section">Posts</h2>
          {!profile.data || isLoading ? (
            <FeedSkeleton />
          ) : error && !data ? (
            <ErrorState error={error} retry={() => mutate()} />
          ) : posts.length ? (
            <div className="post-list" aria-busy={isValidating}>
              {posts.map((post) => (
                <PostCard post={post} key={post.id} />
              ))}
              <FeedFooter
                error={error}
                retry={() => mutate()}
                hasMore={!!data?.at(-1)?.next_cursor}
                loadingMore={!!data && size > data.length && !error}
                more={() => setSize(size + 1)}
                end="That’s every post."
              />
            </div>
          ) : (
            <div className="empty-state">
              <span className="empty-icon">
                <SquarePen size={26} />
              </span>
              <h2>Nothing shared yet.</h2>
              <p>
                {user?.username === username
                  ? "Your published posts will show up here."
                  : `When ${username} publishes a post, it’ll show up here.`}
              </p>
              <Button asChild variant="outline">
                <Link href="/">
                  <ArrowLeft size={15} />
                  Back to Home
                </Link>
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
