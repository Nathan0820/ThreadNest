"use client";
import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { toast } from "sonner";
import useSWRInfinite from "swr/infinite";
import { ArrowLeft, UsersRound } from "lucide-react";
import { useApp } from "@/components/app-shell";
import { ErrorState, FeedFooter, FeedSkeleton } from "@/components/feed-view";
import { FollowButton } from "@/components/follow-button";
import { isLocked, Locked } from "@/components/profile-view";
import { Button } from "@/components/ui/button";
import { UserAvatar } from "@/components/user-avatar";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { peopleKey } from "@/lib/feeds";
import type { ConnectionPage, Profile } from "@/lib/types";
import { cn } from "@/lib/utils";

export function ConnectionsView({
  username,
  list,
}: {
  username: string;
  list: "followers" | "following";
}) {
  const { user } = useApp();
  const profile = useSWR<Profile>(
    user ? `/api/people/${username}` : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
  const locked = isLocked(profile.data, user?.username);
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<ConnectionPage>(
      user && profile.data && !locked ? peopleKey(username, list) : () => null,
      clientRequest,
      { shouldRetryOnError: false },
    );
  // Only you can remove people from your own followers.
  const removable = list === "followers" && user?.username === username;
  const [removing, setRemoving] = useState<string | null>(null);
  async function remove(name: string) {
    setRemoving(name);
    try {
      await clientRequest(`/api/account/followers/${name}`, {
        method: "DELETE",
      });
      toast.success(`${name} no longer follows you.`);
      await Promise.all([mutate(), profile.mutate()]);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setRemoving(null);
    }
  }
  const people = data?.flatMap((page) => page.items) ?? [];
  const tabs = [
    ["followers", "Followers", profile.data?.follower_count],
    ["following", "Following", profile.data?.following_count],
  ] as const;
  return (
    <>
      <header className="detail-header">
        <Link href={`/people/${username}`}>
          <ArrowLeft size={17} /> {username}
        </Link>
      </header>
      <header className="feed-header">
        <div>
          <h1>{username}’s people</h1>
          <p>
            <UsersRound size={15} />
            {profile.data?.is_private
              ? `Only ${username} and approved followers can see these lists.`
              : "Signed-in members can see who follows whom."}
          </p>
        </div>
      </header>
      <nav className="personal-tabs" aria-label="Followers and following">
        {tabs.map(([href, label, total]) => (
          <Link
            key={href}
            href={`/people/${username}/${href}`}
            aria-current={list === href ? "page" : undefined}
            className={cn(list === href && "selected")}
          >
            {label} {total}
          </Link>
        ))}
      </nav>
      {locked ? (
        <Locked username={username} />
      ) : profile.error ? (
        <ErrorState error={profile.error} retry={() => profile.mutate()} />
      ) : error && !data ? (
        <ErrorState error={error} retry={() => mutate()} />
      ) : isLoading || !data ? (
        <FeedSkeleton count={2} />
      ) : people.length ? (
        <ul className="post-list people-list" aria-busy={isValidating}>
          {people.map((person) => (
            <li key={person.username}>
              <UserAvatar
                name={person.username}
                pictureId={person.picture_id}
              />
              <div>
                <Link href={`/people/${person.username}`}>
                  {person.username}
                </Link>
                {person.follows_me && <small>Follows you</small>}
              </div>
              {removable && (
                <Button
                  variant="ghost"
                  disabled={removing === person.username}
                  onClick={() => remove(person.username)}
                >
                  Remove
                  <span className="sr-only"> {person.username}</span>
                </Button>
              )}
              {person.username === user?.username ? (
                <span className="people-you">That’s you</span>
              ) : (
                <FollowButton
                  username={person.username}
                  following={person.followed_by_me}
                  followsMe={person.follows_me}
                />
              )}
            </li>
          ))}
          <li className="people-footer">
            <FeedFooter
              error={error}
              retry={() => mutate()}
              hasMore={!!data.at(-1)?.next_cursor}
              loadingMore={size > data.length && !error}
              more={() => setSize(size + 1)}
              end="That’s everyone."
            />
          </li>
        </ul>
      ) : (
        <div className="empty-state">
          <span className="empty-icon">
            <UsersRound size={26} />
          </span>
          <h2>
            {list === "followers"
              ? "No followers yet."
              : "Not following anyone yet."}
          </h2>
          <p>
            {list === "followers"
              ? `When someone follows ${username}, they’ll show up here.`
              : `When ${username} follows someone, they’ll show up here.`}
          </p>
          <Button asChild variant="outline">
            <Link href={`/people/${username}`}>
              <ArrowLeft size={15} />
              Back to {username}
            </Link>
          </Button>
        </div>
      )}
    </>
  );
}
