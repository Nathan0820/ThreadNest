"use client";
import Link from "next/link";
import { useState, type CSSProperties } from "react";
import { useSWRConfig } from "swr";
import { refreshPosts, updateCachedPost } from "@/lib/feeds";
import { useRouter } from "next/navigation";
import {
  ArrowUpRight,
  Check,
  Copy,
  FilePenLine,
  Heart,
  MessageCircle,
  MessageCircleOff,
  UsersRound,
  LockKeyhole,
  MoreHorizontal,
  Pencil,
  Trash2,
  Loader2,
} from "lucide-react";
import { toast } from "sonner";
import { useApp } from "@/components/app-shell";
import { UserAvatar } from "@/components/user-avatar";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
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
import { clientRequest, errorMessage } from "@/lib/client-api";
import type { Post } from "@/lib/types";

export function timeAgo(value: string) {
  const date = new Date(
    /[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z",
  );
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
  if (!Number.isFinite(seconds)) return "";
  if (seconds < 60) return "just now";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m";
  if (seconds < 86400) return Math.floor(seconds / 3600) + "h";
  if (seconds < 604800) return Math.floor(seconds / 86400) + "d";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
export function PostCard({
  post,
  detail = false,
}: {
  post: Post;
  detail?: boolean;
}) {
  const { user, compose } = useApp();
  const { mutate } = useSWRConfig();
  const router = useRouter();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [copied, setCopied] = useState(false);
  const [liking, setLiking] = useState(false);
  // Counts the likes made here; a new key replays the animation, and loading a liked post plays nothing.
  const [burst, setBurst] = useState(0);
  const mine = !!user && post.author_id === user.id;
  const author =
    post.author_username ||
    (mine
      ? user.username
      : post.author_id === null
        ? "Threadnest archive"
        : `Member #${post.author_id}`);
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(
        `${window.location.origin}/post/${post.id}`,
      );
      setCopied(true);
      toast.success("Link copied.");
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error(
        "Your browser couldn’t copy the link. Open the post to copy its address.",
      );
    }
  }
  async function toggleLike() {
    const liked = !post.liked_by_me;
    if (liked) setBurst((count) => count + 1);
    setLiking(true);
    // Show the change at once; put the old state back if the request fails.
    await updateCachedPost(mutate, post.id, {
      liked_by_me: liked,
      like_count: post.like_count + (liked ? 1 : -1),
    });
    try {
      const { data } = await clientRequest<{ data: Post }>(
        `/api/posts/${post.id}/like`,
        { method: liked ? "PUT" : "DELETE" },
      );
      await updateCachedPost(mutate, post.id, {
        like_count: data.like_count,
        liked_by_me: data.liked_by_me,
      });
    } catch (error) {
      await updateCachedPost(mutate, post.id, {
        like_count: post.like_count,
        liked_by_me: post.liked_by_me,
      });
      toast.error(errorMessage(error));
    } finally {
      setLiking(false);
    }
  }
  async function setCommentsOpen(open: boolean) {
    try {
      const { data } = await clientRequest<{ data: Post }>(
        `/api/posts/${post.id}/comments-open`,
        { method: "PUT", body: { open } },
      );
      await updateCachedPost(mutate, post.id, {
        comments_open: data.comments_open,
      });
      toast.success(
        open
          ? "Comments are open again."
          : "Comments closed. Existing comments stay visible.",
      );
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }
  async function moveToDrafts() {
    try {
      await clientRequest(`/api/posts/${post.id}`, {
        method: "PUT",
        body: { title: post.title, content: post.content, published: false },
      });
      await refreshPosts(mutate);
      toast.success(
        "Moved to drafts. Its likes and comments are hidden too and come back if you publish again.",
      );
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }
  async function remove(event: React.MouseEvent) {
    event.preventDefault();
    setDeleting(true);
    try {
      await clientRequest(`/api/posts/${post.id}`, { method: "DELETE" });
      await refreshPosts(mutate);
      setConfirmDelete(false);
      toast.success("Post deleted.");
      if (detail) router.replace("/mine");
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setDeleting(false);
    }
  }
  return (
    <article className="post-card" aria-label={`Post by ${author}`}>
      <UserAvatar
        name={author}
        pictureId={mine ? user.picture_id : post.author_picture_id}
      />
      <div className="post-main">
        <div className="post-byline">
          <strong>{author}</strong>
          <time
            dateTime={post.created_at}
            title={new Date(post.created_at).toLocaleString()}
          >
            {timeAgo(post.created_at)}
          </time>
          {!post.published && (
            <Badge variant="secondary" className="draft-badge">
              <LockKeyhole size={11} />
              Draft
            </Badge>
          )}
          {mine && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="post-menu"
                  aria-label={`Options for ${post.title}`}
                >
                  <MoreHorizontal size={20} />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => compose(post)}>
                  <Pencil size={15} />
                  {post.published ? "Edit post" : "Edit draft"}
                </DropdownMenuItem>
                {post.published && (
                  <DropdownMenuItem
                    onSelect={() => setCommentsOpen(!post.comments_open)}
                  >
                    {post.comments_open ? (
                      <MessageCircleOff size={15} />
                    ) : (
                      <MessageCircle size={15} />
                    )}
                    {post.comments_open ? "Close comments" : "Reopen comments"}
                  </DropdownMenuItem>
                )}
                {post.published && (
                  <DropdownMenuItem onSelect={moveToDrafts}>
                    <FilePenLine size={15} />
                    Move to drafts
                  </DropdownMenuItem>
                )}
                <DropdownMenuItem onSelect={copyLink}>
                  <Copy size={15} />
                  Copy link
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onSelect={() => setConfirmDelete(true)}
                  className="text-destructive"
                >
                  <Trash2 size={15} />
                  Delete post
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
        {detail ? (
          <h1 className="post-title detail-title">{post.title}</h1>
        ) : (
          <Link href={`/post/${post.id}`} className="post-title-link">
            <h2 className="post-title">{post.title}</h2>
          </Link>
        )}
        <p className="post-content">{post.content}</p>
        <div className="post-actions">
          {!post.published ? (
            <span>
              <LockKeyhole size={13} />
              Only you can see this
            </span>
          ) : (
            <span>
              <UsersRound size={13} />
              Members
            </span>
          )}
          <div>
            {post.published && (
              <span className="like-control">
                <Button
                  size="icon"
                  variant="ghost"
                  className="like-button"
                  onClick={toggleLike}
                  disabled={liking}
                  aria-pressed={post.liked_by_me}
                  aria-label={`Like ${post.title}`}
                >
                  <Heart
                    key={`heart-${burst}`}
                    size={15}
                    className={burst ? "like-heart like-pop" : "like-heart"}
                    fill={post.liked_by_me ? "currentColor" : "none"}
                  />
                  {burst > 0 && (
                    <span
                      key={`burst-${burst}`}
                      className="like-burst"
                      aria-hidden="true"
                    >
                      {[0, 60, 120, 180, 240, 300].map((angle) => (
                        <i
                          key={angle}
                          style={{ "--angle": `${angle}deg` } as CSSProperties}
                        />
                      ))}
                    </span>
                  )}
                </Button>
                <span
                  key={post.like_count}
                  className={burst ? "like-count like-tick" : "like-count"}
                >
                  {post.like_count}
                  <span className="sr-only">
                    {post.like_count === 1 ? " like" : " likes"}
                  </span>
                </span>
              </span>
            )}
            {post.published && !detail && (
              <Link
                href={`/post/${post.id}#comments`}
                className="comment-link"
                aria-label={`${post.comment_count} ${post.comment_count === 1 ? "comment" : "comments"} on ${post.title}`}
              >
                <MessageCircle size={15} />
                {post.comment_count}
              </Link>
            )}
            {!detail && (
              <Link href={`/post/${post.id}`} className="view-post">
                View post
                <ArrowUpRight size={13} />
              </Link>
            )}
            <Button
              size="icon"
              variant="ghost"
              className="share-button"
              onClick={copyLink}
              aria-label="Copy post link"
            >
              {copied ? <Check size={15} /> : <Copy size={15} />}
            </Button>
          </div>
        </div>
      </div>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this post?</AlertDialogTitle>
            <AlertDialogDescription>
              “{post.title}” and its likes and comments will be permanently
              deleted. This can’t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>Keep post</AlertDialogCancel>
            <AlertDialogAction onClick={remove} disabled={deleting}>
              {deleting && <Loader2 className="animate-spin" size={15} />}Delete
              post
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </article>
  );
}
