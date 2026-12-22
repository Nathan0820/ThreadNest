"use client";
import { apiDate } from "@/lib/api-date";
import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  ViewTransition,
  type CSSProperties,
} from "react";
import { useSWRConfig } from "swr";
import { refreshPosts, updateCachedPost } from "@/lib/feeds";
import { useRouter } from "next/navigation";
import {
  ArrowUpRight,
  Check,
  Copy,
  FilePenLine,
  Link2,
  Heart,
  MessageCircle,
  MessageCircleOff,
  Eye,
  EyeOff,
  LockKeyhole,
  MoreHorizontal,
  Pencil,
  Trash2,
  Loader2,
} from "lucide-react";
import { toast } from "sonner";
import { useApp } from "@/components/app-shell";
import { PhotoGrid } from "@/components/photo-grid";
import { UserAvatar } from "@/components/user-avatar";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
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
import { characters } from "@/lib/validation";
import type { Post } from "@/lib/types";

export function timeAgo(value: string) {
  const date = apiDate(value);
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
  if (!Number.isFinite(seconds)) return "";
  if (seconds < 60) return "just now";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m";
  if (seconds < 86400) return Math.floor(seconds / 3600) + "h";
  if (seconds < 604800) return Math.floor(seconds / 86400) + "d";
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    // Without the year, last year's post reads like one from this year.
    year:
      date.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
  });
}
// One shared clock, so every "5m" on screen moves forward together.
const listeners = new Set<() => void>();
let now = Date.now();
let clock: ReturnType<typeof setInterval> | undefined;
function subscribe(listener: () => void) {
  listeners.add(listener);
  clock ??= setInterval(() => {
    now = Date.now();
    listeners.forEach((notify) => notify());
  }, 30_000);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) {
      clearInterval(clock);
      clock = undefined;
    }
  };
}
const useMinuteClock = () =>
  useSyncExternalStore(
    subscribe,
    () => now,
    () => now,
  );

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
  const [moderating, setModerating] = useState(false);
  const [reason, setReason] = useState("");
  const [savingHidden, setSavingHidden] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [copied, setCopied] = useState(false);
  const [liking, setLiking] = useState(false);
  const [likeFailure, setLikeFailure] = useState<{
    liked: boolean;
    message: string;
  } | null>(null);
  // Counts the likes made here; a new key replays the animation, and loading a liked post plays nothing.
  const [burst, setBurst] = useState(0);
  const mine = !!user && post.author_id === user.id;
  // Operators can hide or un-hide any published post; drafts never reach them.
  const operator = !!user?.is_operator && post.published;
  useMinuteClock();
  // Lists clamp every body; "Read more" shows only when the clamp actually cuts text.
  const body = useRef<HTMLParagraphElement>(null);
  const [folded, setFolded] = useState(false);
  useEffect(() => {
    const element = body.current;
    if (detail || !element) return;
    const measure = () =>
      setFolded(element.scrollHeight > element.clientHeight + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [detail, post.content]);
  // Hand the post to the detail page so it opens without a loading state.
  function seed() {
    mutate(`/api/posts/${post.id}`, { data: post }, { revalidate: false });
  }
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
    setLikeFailure(null);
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
      setLikeFailure({ liked, message: errorMessage(error) });
    } finally {
      setLiking(false);
    }
  }
  async function setHidden() {
    const hidden = !post.hidden;
    setSavingHidden(true);
    try {
      await clientRequest(`/api/posts/${post.id}/hidden`, {
        method: "PUT",
        body: { hidden, reason },
      });
      setModerating(false);
      setReason("");
      await updateCachedPost(mutate, post.id, { hidden });
      await refreshPosts(mutate);
      toast.success(
        hidden
          ? "Post hidden. It’s in the moderation log."
          : "Post is visible again. It’s in the moderation log.",
      );
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSavingHidden(false);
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
  const [updating, setUpdating] = useState(false);
  const audience = user?.is_private ? "your followers" : "members";
  async function changeVisibility(published: boolean, undo = false) {
    setUpdating(true);
    try {
      await clientRequest(`/api/posts/${post.id}`, {
        method: "PUT",
        body: { title: post.title, content: post.content, published },
      });
      await refreshPosts(mutate);
      toast.success(
        published
          ? undo
            ? `It’s back with ${audience}.`
            : `Published to ${audience}.`
          : "Moved to drafts. Its likes and comments are hidden too and come back if you publish again.",
        published
          ? undefined
          : {
              action: {
                label: "Undo",
                onClick: () => {
                  void changeVisibility(true, true);
                },
              },
            },
      );
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setUpdating(false);
    }
  }
  async function remove(event: React.MouseEvent) {
    event.preventDefault();
    setDeleting(true);
    try {
      await clientRequest(`/api/posts/${post.id}`, { method: "DELETE" });
      await refreshPosts(mutate, post.id);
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
    <article
      className="post-card"
      data-detail={detail || undefined}
      data-draft={!post.published || undefined}
      aria-label={`Post by ${author}`}
    >
      <UserAvatar
        name={author}
        pictureId={mine ? user.picture_id : post.author_picture_id}
      />
      <div className="post-main">
        <div className="post-byline">
          <strong>
            {post.author_username ? (
              <Link
                href={`/people/${post.author_username}`}
                className="author-link"
              >
                {author}
              </Link>
            ) : (
              author
            )}
          </strong>
          <time
            dateTime={post.created_at}
            title={apiDate(post.created_at).toLocaleString()}
          >
            {timeAgo(post.created_at)}
          </time>
          {!post.published && (
            <Badge variant="secondary" className="draft-badge">
              <LockKeyhole size={11} />
              Draft
            </Badge>
          )}
          {post.hidden && (
            <Badge variant="secondary" className="draft-badge">
              <EyeOff size={11} />
              Hidden by an operator
            </Badge>
          )}
          {(mine || operator) && (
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
                {operator && (
                  <DropdownMenuItem onSelect={() => setModerating(true)}>
                    {post.hidden ? <Eye size={15} /> : <EyeOff size={15} />}
                    {post.hidden ? "Un-hide post" : "Hide post"}
                  </DropdownMenuItem>
                )}
                {operator && mine && <DropdownMenuSeparator />}
                {mine && (
                  <>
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
                        {post.comments_open
                          ? "Close comments"
                          : "Reopen comments"}
                      </DropdownMenuItem>
                    )}
                    {post.published && (
                      <DropdownMenuItem
                        disabled={updating}
                        onSelect={() => changeVisibility(false)}
                      >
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
                  </>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
        <ViewTransition
          name={`post-title-${post.id}`}
          share="morph"
          default="none"
        >
          {detail ? (
            <h1 className="post-title detail-title">{post.title}</h1>
          ) : (
            <Link
              href={`/post/${post.id}`}
              className="post-title-link"
              onClick={seed}
            >
              <h2 className="post-title">{post.title}</h2>
            </Link>
          )}
        </ViewTransition>
        <p
          ref={body}
          className="post-content"
          data-clamp={detail ? undefined : ""}
        >
          {post.content}
        </p>
        <PhotoGrid photos={post.photos ?? []} title={post.title} />
        {folded && (
          <Link
            href={`/post/${post.id}`}
            className="read-more"
            onClick={seed}
            aria-label={`Read more of ${post.title}`}
          >
            Read more
          </Link>
        )}
        <div className="post-actions">
          {!detail && !post.published && mine ? (
            <>
              <Button
                variant="outline"
                onClick={() => compose(post)}
                disabled={updating}
              >
                <Pencil size={15} /> Continue
                <span className="hidden sm:inline">writing</span>
              </Button>
              <Button
                onClick={() => changeVisibility(true)}
                disabled={updating}
              >
                {updating && <Loader2 className="animate-spin" />}Publish
              </Button>
              <small>{characters(post.content)} characters</small>
            </>
          ) : (
            <>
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
                            style={
                              { "--angle": `${angle}deg` } as CSSProperties
                            }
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
              <Button
                variant="ghost"
                size={detail ? "default" : "icon"}
                className="share-button"
                onClick={copyLink}
                aria-label="Copy post link"
              >
                {copied ? <Check size={16} /> : <Link2 size={16} />}{" "}
                {detail && (copied ? "Copied" : "Copy link")}
              </Button>
              {!detail && (
                <Link
                  href={`/post/${post.id}`}
                  className="view-post"
                  onClick={seed}
                >
                  Open post
                  <ArrowUpRight size={14} />
                </Link>
              )}
            </>
          )}
        </div>
        {post.published &&
          likeFailure &&
          likeFailure.liked !== post.liked_by_me && (
            <div
              className="form-error flex flex-wrap items-center justify-between gap-2"
              role="alert"
            >
              <span>{likeFailure.message}</span>
              <Button variant="outline" size="sm" onClick={toggleLike}>
                {likeFailure.liked ? "Retry like" : "Retry unlike"}
              </Button>
            </div>
          )}
      </div>
      <AlertDialog open={moderating} onOpenChange={setModerating}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {post.hidden ? "Un-hide this post?" : "Hide this post?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {post.hidden
                ? `“${post.title}” will show up again for every member.`
                : `“${post.title}” will leave every feed, profile and Activity list. Its author still sees it, marked hidden.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="grid gap-2">
            <Label htmlFor={`hide-reason-${post.id}`}>
              Reason (members never see it)
            </Label>
            <Textarea
              id={`hide-reason-${post.id}`}
              value={reason}
              maxLength={500}
              onChange={(event) => setReason(event.target.value)}
            />
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={savingHidden}>
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={(event) => {
                // Stay open until the request finishes, so a failure keeps the reason.
                event.preventDefault();
                void setHidden();
              }}
              disabled={savingHidden || !reason.trim()}
            >
              {savingHidden && <Loader2 className="animate-spin" size={15} />}
              {post.hidden ? "Un-hide post" : "Hide post"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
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
