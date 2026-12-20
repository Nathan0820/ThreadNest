"use client";
import { useState } from "react";
import Link from "next/link";
import { useSWRConfig } from "swr";
import useSWRInfinite from "swr/infinite";
import { CircleAlert, EyeOff, Loader2, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { timeAgo } from "@/components/post-card";
import { Button } from "@/components/ui/button";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { refreshPosts } from "@/lib/feeds";
import type { HistoryItem, HistoryPage } from "@/lib/types";

type Kind = "likes" | "comments";

function HistoryRow({
  kind,
  item,
  reload,
}: {
  kind: Kind;
  item: HistoryItem;
  reload: () => Promise<unknown>;
}) {
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState(false);
  const like = kind === "likes";
  async function remove() {
    setBusy(true);
    try {
      await clientRequest(
        `/api/account/history/${kind}/${like ? item.post_id : item.id}`,
        { method: "DELETE" },
      );
      await Promise.all([reload(), refreshPosts(mutate)]);
      toast.success(like ? "Like removed." : "Comment deleted.");
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  const post =
    item.post_title === null ? (
      <span className="history-hidden">
        <EyeOff size={14} />A post that’s no longer available
      </span>
    ) : (
      <Link href={`/post/${item.post_id}${like ? "" : "#comments"}`}>
        {item.post_title}
      </Link>
    );
  return (
    <li className="history-row">
      <div>
        {like ? post : <p className="comment-content">{item.content}</p>}
        <p className="history-meta">
          {!like && <>On {post} · </>}
          <time dateTime={item.created_at}>{timeAgo(item.created_at)}</time>
        </p>
      </div>
      <Button variant="outline" size="sm" onClick={remove} disabled={busy}>
        {busy && <Loader2 className="animate-spin" size={14} />}
        {like ? "Unlike" : "Delete"}
      </Button>
    </li>
  );
}

function HistoryList({ kind, title }: { kind: Kind; title: string }) {
  const base = `/api/account/history/${kind}`;
  const { data, error, isLoading, size, setSize, mutate } =
    useSWRInfinite<HistoryPage>(
      (index, previous: HistoryPage | null) =>
        index === 0
          ? base
          : previous?.next_cursor
            ? `${base}?cursor=${encodeURIComponent(previous.next_cursor)}`
            : null,
      clientRequest,
      { shouldRetryOnError: false },
    );
  const items = data?.flatMap((page) => page.items) ?? [];
  const loadingMore = !!data && size > data.length && !error;
  return (
    <section className="history" aria-labelledby={`history-${kind}`}>
      <h2 id={`history-${kind}`}>{title}</h2>
      {isLoading ? (
        <p className="comments-note" role="status">
          <Loader2 className="animate-spin" size={15} />
          Loading…
        </p>
      ) : error && !data ? (
        <div className="comments-note" role="alert">
          <CircleAlert size={15} />
          {errorMessage(error)}
          <Button variant="outline" size="sm" onClick={() => mutate()}>
            <RefreshCw size={14} />
            Try again
          </Button>
        </div>
      ) : items.length ? (
        <ol className="history-list">
          {items.map((item) => (
            <HistoryRow
              key={`${item.post_id}-${item.id}`}
              kind={kind}
              item={item}
              reload={() => mutate()}
            />
          ))}
        </ol>
      ) : (
        <p className="comments-note">
          {kind === "likes" ? "No likes yet." : "No comments yet."}
        </p>
      )}
      {data?.at(-1)?.next_cursor && (
        <div className="feed-more">
          <Button
            variant="outline"
            onClick={() => setSize(size + 1)}
            disabled={loadingMore}
          >
            {loadingMore && <Loader2 className="animate-spin" size={15} />}
            {loadingMore ? "Loading…" : "Load more"}
          </Button>
        </div>
      )}
    </section>
  );
}

export function HistoryView() {
  return (
    <>
      <header className="feed-header">
        <div>
          <h1>Your likes and comments</h1>
          <p>
            Only you can see this list. Remove anything here, even on posts that
            are no longer available.
          </p>
        </div>
      </header>
      <HistoryList kind="likes" title="Likes" />
      <HistoryList kind="comments" title="Comments" />
    </>
  );
}
