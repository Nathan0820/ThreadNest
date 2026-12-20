"use client";
import Link from "next/link";
import useSWRInfinite from "swr/infinite";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { useApp } from "@/components/app-shell";
import { ErrorState, FeedFooter, FeedSkeleton } from "@/components/feed-view";
import { timeAgo } from "@/components/post-card";
import { Badge } from "@/components/ui/badge";
import { clientRequest } from "@/lib/client-api";
import { moderationKey } from "@/lib/feeds";
import type { ModerationItem, ModerationPage } from "@/lib/types";

export function ModerationView() {
  const { user } = useApp();
  const { data, error, isLoading, isValidating, mutate, size, setSize } =
    useSWRInfinite<ModerationPage>(
      user ? moderationKey : () => null,
      clientRequest,
      { shouldRetryOnError: false },
    );
  const entries = data?.flatMap((page) => page.items) ?? [];
  return (
    <>
      <header className="feed-header">
        <div>
          <Badge className="operators-badge">
            <ShieldCheck size={13} /> Operators only
          </Badge>
          <h1>Moderation log</h1>
          <p>
            Every hide and un-hide, who made it and why. Members can’t see this
            page.
          </p>
        </div>
      </header>
      {error && !data ? (
        <ErrorState error={error} retry={() => mutate()} />
      ) : isLoading || !data ? (
        <FeedSkeleton count={2} />
      ) : entries.length ? (
        <ul className="post-list moderation-list" aria-busy={isValidating}>
          {entries.map((entry) => (
            <Entry key={entry.id} entry={entry} />
          ))}
          <li className="people-footer">
            <FeedFooter
              error={error}
              retry={() => mutate()}
              hasMore={!!data.at(-1)?.next_cursor}
              loadingMore={size > data.length && !error}
              more={() => setSize(size + 1)}
              end="That’s the whole log"
            />
          </li>
        </ul>
      ) : (
        <div className="empty-state">
          <span className="empty-icon">
            <ShieldCheck size={26} />
          </span>
          <h2>No decisions yet.</h2>
          <p>
            Hide a post from its <strong>…</strong> menu and the decision shows
            up here.
          </p>
        </div>
      )}
    </>
  );
}

function Entry({ entry }: { entry: ModerationItem }) {
  const hid = entry.action === "hide";
  const Icon = hid ? EyeOff : Eye;
  return (
    <li className="moderation-entry">
      <div className="moderation-meta">
        <Badge variant="secondary">
          <Icon size={12} /> {hid ? "Hidden" : "Un-hidden"}
        </Badge>
        <span>
          by {entry.operator_username ?? "a removed operator"} ·{" "}
          <time dateTime={entry.created_at}>{timeAgo(entry.created_at)}</time>
        </span>
        {entry.post_title && (
          <Link href={`/post/${entry.post_id}`}>Open post</Link>
        )}
      </div>
      <blockquote>
        {entry.post_title ? (
          <>
            <small>by {entry.post_author_username ?? "a former member"}</small>
            <strong>{entry.post_title}</strong>
            {entry.post_hidden && <small>Still hidden</small>}
          </>
        ) : (
          <small>
            {entry.post_id
              ? "Moved to drafts by its author"
              : "Deleted by its author"}
          </small>
        )}
      </blockquote>
      <p>Reason: “{entry.reason}”</p>
    </li>
  );
}
