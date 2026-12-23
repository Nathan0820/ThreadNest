"use client";
import Link from "next/link";
import { useState } from "react";
import { useSWRConfig } from "swr";
import useSWRInfinite from "swr/infinite";
import { CircleAlert, Loader2, LockKeyhole, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useApp } from "@/components/app-shell";
import { FeedFooter } from "@/components/feed-view";
import { timeAgo } from "@/components/post-card";
import { UserAvatar } from "@/components/user-avatar";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { apiDate } from "@/lib/api-date";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { updateCachedPost } from "@/lib/feeds";
import type { Comment, CommentPage, Post } from "@/lib/types";
import { characters, commentEditSchema, commentSchema } from "@/lib/validation";

function CommentText({
  id,
  value,
  onChange,
  disabled,
  label,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  disabled: boolean;
  label: string;
}) {
  const length = characters(value.trim());
  return (
    <>
      <Label htmlFor={id} className="sr-only">
        {label}
      </Label>
      <Textarea
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-describedby={`${id}-count`}
        placeholder="Add a comment…"
        rows={3}
        disabled={disabled}
      />
      <span
        id={`${id}-count`}
        className="character-count"
        data-over={length > 1000 || undefined}
      >
        {length.toLocaleString()} / 1,000
      </span>
    </>
  );
}

function CommentItem({
  comment,
  post,
  onChanged,
}: {
  comment: Comment;
  post: Post;
  // The saved comment after an edit, or null once it is deleted.
  onChanged: (saved: Comment | null) => Promise<unknown>;
}) {
  const { user } = useApp();
  const { mutate } = useSWRConfig();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(comment.content);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const mine = !!user && comment.author_id === user.id;
  const path = `/api/posts/${post.id}/comments/${comment.id}`;
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const parsed = commentEditSchema.safeParse({ content: draft });
    if (!parsed.success) {
      toast.error(parsed.error.issues[0].message);
      return;
    }
    setBusy(true);
    try {
      const { data } = await clientRequest<{ data: Comment }>(path, {
        method: "PUT",
        body: parsed.data,
      });
      await onChanged(data);
      setEditing(false);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  async function remove(event: React.MouseEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await clientRequest(path, { method: "DELETE" });
      await Promise.all([
        onChanged(null),
        updateCachedPost(mutate, post.id, {
          comment_count: Math.max(0, post.comment_count - 1),
        }),
      ]);
      setConfirmDelete(false);
      toast.success("Comment deleted.");
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <li
      className="comment"
      aria-label={`Comment by ${comment.author_username}`}
    >
      <UserAvatar
        name={comment.author_username}
        pictureId={mine ? user.picture_id : comment.author_picture_id}
      />
      <div className="comment-main">
        <div className="post-byline">
          <strong>
            <Link
              href={`/people/${comment.author_username}`}
              className="author-link"
            >
              {comment.author_username}
            </Link>
          </strong>
          <time
            dateTime={comment.created_at}
            title={apiDate(comment.created_at).toLocaleString()}
          >
            {timeAgo(comment.created_at)}
          </time>
          {comment.updated_at && <span className="comment-edited">edited</span>}
        </div>
        {editing ? (
          <form onSubmit={save} className="comment-form">
            <CommentText
              id={`comment-edit-${comment.id}`}
              label="Edit your comment"
              value={draft}
              onChange={setDraft}
              disabled={busy}
            />
            <div className="comment-form-actions">
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setDraft(comment.content);
                  setEditing(false);
                }}
                disabled={busy}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={busy}>
                {busy && <Loader2 className="animate-spin" size={15} />}
                Save
              </Button>
            </div>
          </form>
        ) : (
          <p className="comment-content">{comment.content}</p>
        )}
        {mine && !editing && (
          <div className="comment-actions">
            {post.comments_open && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setDraft(comment.content);
                  setEditing(true);
                }}
              >
                Edit
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setConfirmDelete(true)}
            >
              Delete
            </Button>
          </div>
        )}
      </div>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this comment?</AlertDialogTitle>
            <AlertDialogDescription>
              Your comment will be permanently deleted. This can’t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>Keep comment</AlertDialogCancel>
            <AlertDialogAction onClick={remove} disabled={busy}>
              {busy && <Loader2 className="animate-spin" size={15} />}Delete
              comment
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </li>
  );
}

export function Comments({ post }: { post: Post }) {
  const { mutate: mutateCache } = useSWRConfig();
  const base = `/api/posts/${post.id}/comments`;
  const { data, error, isLoading, mutate, size, setSize } =
    useSWRInfinite<CommentPage>(
      (index, previous: CommentPage | null) =>
        index === 0
          ? base
          : previous?.next_cursor
            ? `${base}?cursor=${encodeURIComponent(previous.next_cursor)}`
            : null,
      clientRequest,
      { shouldRetryOnError: false },
    );
  const [text, setText] = useState("");
  // Kept until the comment is saved, so resending after a failure can't post twice.
  const [clientId, setClientId] = useState(() => crypto.randomUUID());
  const [sending, setSending] = useState(false);
  const [formError, setFormError] = useState("");
  const comments = data?.flatMap((page) => page.items) ?? [];
  // Pages load oldest first, so a comment sent from page 1 of a long thread shows here until its page loads.
  const [sent, setSent] = useState<Comment[]>([]);
  const waiting = sent.filter(
    (item) => !comments.some((comment) => comment.id === item.id),
  );
  async function send(event: React.FormEvent) {
    event.preventDefault();
    const parsed = commentSchema.safeParse({
      content: text,
      client_id: clientId,
    });
    if (!parsed.success) {
      setFormError(parsed.error.issues[0].message);
      return;
    }
    setSending(true);
    setFormError("");
    try {
      const { data: saved } = await clientRequest<{ data: Comment }>(base, {
        method: "POST",
        body: parsed.data,
      });
      setSent((current) => [...current, saved]);
      setText("");
      setClientId(crypto.randomUUID());
      await Promise.all([
        mutate(),
        updateCachedPost(mutateCache, post.id, {
          comment_count: post.comment_count + 1,
        }),
      ]);
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setSending(false);
    }
  }
  const list = (items: Comment[]) => (
    <ol className="comment-list">
      {items.map((comment) => (
        <CommentItem
          key={comment.id}
          comment={comment}
          post={post}
          onChanged={(saved) => {
            setSent((current) =>
              current.flatMap((item) =>
                item.id !== comment.id ? [item] : saved ? [saved] : [],
              ),
            );
            return mutate();
          }}
        />
      ))}
    </ol>
  );
  return (
    <section
      className="comments"
      id="comments"
      aria-labelledby="comments-title"
    >
      <h2 id="comments-title">
        Comments <span className="comment-total">{post.comment_count}</span>
      </h2>
      {isLoading ? (
        <p className="comments-note" role="status">
          <Loader2 className="animate-spin" size={15} />
          Loading comments…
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
      ) : comments.length ? (
        list(comments)
      ) : post.published && !post.hidden && post.comments_open ? (
        <p className="comments-note">
          No comments yet. Start the conversation.
        </p>
      ) : null}
      {data && (
        <FeedFooter
          error={error}
          retry={() => mutate()}
          hasMore={!!data.at(-1)?.next_cursor}
          loadingMore={size > data.length && !error}
          more={() => setSize(size + 1)}
          label="Load more comments"
        />
      )}
      {data && waiting.length > 0 && list(waiting)}
      {!post.published ? (
        <p className="comments-note">
          <LockKeyhole size={14} />
          Publish this post to let members comment.
        </p>
      ) : post.hidden ? (
        <p className="comments-note">
          <LockKeyhole size={14} />
          No one can comment while this post is hidden.
        </p>
      ) : !post.comments_open ? (
        <p className="comments-note">
          <LockKeyhole size={14} />
          Comments are closed.
        </p>
      ) : (
        <form onSubmit={send} className="comment-form">
          <CommentText
            id="comment-new"
            label="Add a comment"
            value={text}
            onChange={(value) => {
              setText(value);
              // Edited text is a new comment, not a retry of the last one.
              setClientId(crypto.randomUUID());
            }}
            disabled={sending}
          />
          {formError && (
            <div role="alert" className="form-error">
              {formError}
            </div>
          )}
          <div className="comment-form-actions">
            <Button type="submit" disabled={sending || !text.trim()}>
              {sending && <Loader2 className="animate-spin" size={15} />}
              Comment
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
