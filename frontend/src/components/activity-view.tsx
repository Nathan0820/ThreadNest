"use client";
import Link from "next/link";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import useSWRInfinite from "swr/infinite";
import { toast } from "sonner";
import {
  Bell,
  CheckCheck,
  Clock,
  Heart,
  House,
  LockKeyhole,
  MessageCircle,
  UserPlus,
} from "lucide-react";
import { useApp } from "@/components/app-shell";
import { ErrorState, FeedFooter, FeedSkeleton } from "@/components/feed-view";
import { FollowButton } from "@/components/follow-button";
import { timeAgo } from "@/components/post-card";
import { Button } from "@/components/ui/button";
import { UserAvatar } from "@/components/user-avatar";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { activityKey, refreshPeople, unreadKey } from "@/lib/feeds";
import type { ActivityItem, ActivityPage } from "@/lib/types";

const icons = {
  follow: UserPlus,
  follow_request: Clock,
  like: Heart,
  comment: MessageCircle,
};
const verbs = {
  follow: "started following you",
  follow_request: "asked to follow you",
  like: "liked",
  comment: "commented on",
};

export function ActivityView() {
  const { user } = useApp();
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<ActivityPage>(
      user ? activityKey : () => null,
      clientRequest,
      {
        shouldRetryOnError: false,
      },
    );
  const { mutate: refresh } = useSWRConfig();
  const { data: unread } = useSWR<{ count: number }>(
    user ? unreadKey : null,
    clientRequest,
  );
  const [marking, setMarking] = useState(false);
  const entries = data?.flatMap((page) => page.items) ?? [];
  const anyUnread = !!unread?.count || entries.some((entry) => !entry.read);
  // Unread entries first, each section newest first.
  const sections = [
    ["New", entries.filter((entry) => !entry.read)],
    ["Earlier", entries.filter((entry) => entry.read)],
  ] as const;

  // Opening an entry marks only that one read. The page is left behind, so a failure stays quiet:
  // the entry simply shows as new again next time.
  function open(entry: ActivityItem) {
    if (entry.read) return;
    showRead((item) => item.id === entry.id);
    clientRequest(`/api/activity/${entry.id}/read`, {
      method: "PUT",
      // Survives the page unloading, e.g. a reload right after opening the entry.
      keepalive: true,
    }).then(
      () => refresh(unreadKey),
      () => mutate(),
    );
  }
  function showRead(match: (item: ActivityItem) => boolean) {
    void mutate(
      (pages) =>
        pages?.map((page) => ({
          ...page,
          items: page.items.map((item) =>
            match(item) ? { ...item, read: true } : item,
          ),
        })),
      { revalidate: false },
    );
  }
  // Approving turns the entry into "started following you"; declining removes it.
  const [answering, setAnswering] = useState<number | null>(null);
  async function answer(entry: ActivityItem, approve: boolean) {
    open(entry);
    setAnswering(entry.id);
    try {
      await clientRequest(
        `/api/account/follow-requests/${entry.actor_username}`,
        { method: approve ? "PUT" : "DELETE" },
      );
      toast.success(
        approve
          ? `${entry.actor_username} can now see your posts.`
          : `Declined ${entry.actor_username}’s request.`,
      );
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setAnswering(null);
      await Promise.all([mutate(), refresh(unreadKey), refreshPeople(refresh)]);
    }
  }
  async function markAll() {
    setMarking(true);
    try {
      await clientRequest("/api/activity/read", { method: "PUT" });
      showRead(() => true);
      await refresh(unreadKey, { count: 0 }, { revalidate: false });
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setMarking(false);
    }
  }

  return (
    <>
      <header className="feed-header">
        <div>
          <h1>Activity</h1>
          <p>
            <LockKeyhole size={15} />
            Only you can see this.
          </p>
        </div>
        {anyUnread && (
          <Button
            variant="outline"
            className="mark-all"
            onClick={markAll}
            disabled={marking}
          >
            <CheckCheck size={15} />
            Mark all as read
          </Button>
        )}
      </header>
      {error && !data ? (
        <ErrorState error={error} retry={() => mutate()} />
      ) : isLoading || !data ? (
        <FeedSkeleton count={2} />
      ) : entries.length ? (
        <ul className="post-list activity-list" aria-busy={isValidating}>
          {sections.map(
            ([label, items]) =>
              items.length > 0 && (
                <li key={label}>
                  <h2 className="activity-section">{label}</h2>
                  <ul>
                    {items.map((entry) => (
                      <Entry
                        key={entry.id}
                        entry={entry}
                        open={open}
                        answer={answer}
                        answering={answering === entry.id}
                      />
                    ))}
                  </ul>
                </li>
              ),
          )}
          <li className="people-footer">
            <FeedFooter
              error={error}
              retry={() => mutate()}
              hasMore={!!data.at(-1)?.next_cursor}
              loadingMore={size > data.length && !error}
              more={() => setSize(size + 1)}
              end="You’re all caught up"
            />
          </li>
        </ul>
      ) : (
        <div className="empty-state">
          <span className="empty-icon">
            <Bell size={26} />
          </span>
          <h2>Nothing here yet.</h2>
          <p>
            When someone follows you, asks to follow you, or likes or comments
            on your posts, you’ll see it here.
          </p>
          <Button asChild variant="outline">
            <Link href="/">
              <House size={15} />
              Go to Home
            </Link>
          </Button>
        </div>
      )}
    </>
  );
}

function Entry({
  entry,
  open,
  answer,
  answering,
}: {
  entry: ActivityItem;
  open: (entry: ActivityItem) => void;
  answer: (entry: ActivityItem, approve: boolean) => void;
  answering: boolean;
}) {
  const Icon = icons[entry.kind];
  const href =
    entry.kind === "follow" || entry.kind === "follow_request"
      ? `/people/${entry.actor_username}`
      : `/post/${entry.post_id}`;
  return (
    <li className="activity-entry" data-unread={!entry.read || undefined}>
      <span className="activity-avatar">
        <UserAvatar
          name={entry.actor_username}
          pictureId={entry.actor_picture_id}
        />
        <Icon size={13} aria-hidden="true" data-kind={entry.kind} />
      </span>
      <div>
        <Link href={href} onClick={() => open(entry)}>
          {!entry.read && <span className="sr-only">New: </span>}
          <strong>{entry.actor_username}</strong> {verbs[entry.kind]}
          {entry.post_title && <strong> {entry.post_title}</strong>}
        </Link>
        <time dateTime={entry.created_at}>{timeAgo(entry.created_at)}</time>
        {entry.comment_content && (
          <blockquote>{entry.comment_content}</blockquote>
        )}
      </div>
      {entry.kind === "follow_request" && (
        <div className="request-actions">
          <Button disabled={answering} onClick={() => answer(entry, true)}>
            Approve
            <span className="sr-only"> {entry.actor_username}</span>
          </Button>
          <Button
            variant="outline"
            disabled={answering}
            onClick={() => answer(entry, false)}
          >
            Decline
            <span className="sr-only"> {entry.actor_username}</span>
          </Button>
        </div>
      )}
      {entry.kind === "follow" && (
        <FollowButton
          username={entry.actor_username}
          following={entry.followed_by_me}
          followsMe
        />
      )}
    </li>
  );
}
