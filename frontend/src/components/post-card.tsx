"use client";
import { apiDate } from "@/lib/api-date";
import Link from "next/link";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { refreshPosts } from "@/lib/feeds";
import { useRouter } from "next/navigation";
import {
  ArrowUpRight,
  Check,
  Copy,
  FilePenLine,
  Link2,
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
import { characters } from "@/lib/validation";
import type { Post } from "@/lib/types";

function timeAgo(value: string) {
  const date = apiDate(value);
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
  const [updating, setUpdating] = useState(false);
  async function changeVisibility(published: boolean) {
    setUpdating(true);
    try {
      await clientRequest(`/api/posts/${post.id}`, {
        method: "PUT",
        body: { title: post.title, content: post.content, published },
      });
      await refreshPosts(mutate);
      toast.success(
        published
          ? "Published to members."
          : "Moved to drafts. Only you can see it now.",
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
          <strong>{author}</strong>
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
              <Button
                variant="ghost"
                className="share-button"
                onClick={copyLink}
                aria-label="Copy post link"
              >
                {copied ? <Check size={16} /> : <Link2 size={16} />}{" "}
                {detail && (copied ? "Copied" : "Copy link")}
              </Button>
              {!detail && (
                <Link href={`/post/${post.id}`} className="view-post">
                  Open post
                  <ArrowUpRight size={14} />
                </Link>
              )}
            </>
          )}
        </div>
      </div>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this post?</AlertDialogTitle>
            <AlertDialogDescription>
              “{post.title}” will be permanently deleted. This can’t be undone.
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
