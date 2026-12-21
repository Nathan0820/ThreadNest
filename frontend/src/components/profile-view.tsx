"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import useSWR from "swr";
import useSWRInfinite from "swr/infinite";
import { ArrowLeft, LockKeyhole, SquarePen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { FollowButton } from "@/components/follow-button";
import { useApp } from "@/components/app-shell";
import { ErrorState, FeedFooter, FeedSkeleton } from "@/components/feed-view";
import { PostCard } from "@/components/post-card";
import { UserAvatar } from "@/components/user-avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { clientRequest } from "@/lib/client-api";
import { peopleKey } from "@/lib/feeds";
import type { PostPage, Profile } from "@/lib/types";

// A private account's posts and lists are for its owner and approved followers only.
export const isLocked = (profile: Profile | undefined, me?: string) =>
  !!profile &&
  profile.is_private &&
  !profile.followed_by_me &&
  profile.username !== me;

export function Locked({ username }: { username: string }) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <LockKeyhole size={26} />
      </span>
      <h2>This account is private.</h2>
      <p>Follow {username} to see their posts and who they follow.</p>
    </div>
  );
}

export function ProfileView({ username }: { username: string }) {
  const { user } = useApp();
  const profile = useSWR<Profile>(
    user ? `/api/people/${username}` : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
  const locked = isLocked(profile.data, user?.username);
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<PostPage>(
      user && profile.data && !locked
        ? peopleKey(username, "posts")
        : () => null,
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
            <div className="profile-name">
              <h1>{username}</h1>
              {profile.data?.follows_me && (
                <Badge variant="secondary">Follows you</Badge>
              )}
              {profile.data?.is_private && (
                <Badge variant="secondary">
                  <LockKeyhole size={12} /> Private
                </Badge>
              )}
              <div className="profile-counts">
                {!profile.data ? (
                  <Skeleton className="h-3 w-40" />
                ) : (
                  <>
                    <span>
                      <strong>{count}</strong> {count === 1 ? "post" : "posts"}
                    </span>
                    <PeopleCount
                      href={locked ? null : `/people/${username}/followers`}
                    >
                      <strong>{profile.data.follower_count}</strong>{" "}
                      {profile.data.follower_count === 1
                        ? "follower"
                        : "followers"}
                    </PeopleCount>
                    <PeopleCount
                      href={locked ? null : `/people/${username}/following`}
                    >
                      <strong>{profile.data.following_count}</strong> following
                    </PeopleCount>
                  </>
                )}
              </div>
            </div>
            {profile.data && user && user.username !== username && (
              <FollowButton
                username={username}
                following={profile.data.followed_by_me}
                followsMe={profile.data.follows_me}
                requested={profile.data.requested_by_me}
              />
            )}
          </section>
          <h2 className="profile-section">Posts</h2>
          {locked ? (
            <Locked username={username} />
          ) : !profile.data || isLoading ? (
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

// Counts stay visible on a locked profile, but the lists behind them don't open.
function PeopleCount({
  href,
  children,
}: {
  href: string | null;
  children: ReactNode;
}) {
  return href ? <Link href={href}>{children}</Link> : <span>{children}</span>;
}
