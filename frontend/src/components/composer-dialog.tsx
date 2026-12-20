"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { refreshPosts } from "@/lib/feeds";
import { UsersRound, Loader2, LockKeyhole } from "lucide-react";
import { toast } from "sonner";
import { useApp } from "@/components/app-shell";
import { UserAvatar } from "@/components/user-avatar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { ClientError, clientRequest, errorMessage } from "@/lib/client-api";
import { characters, postSchema } from "@/lib/validation";
import type { Post } from "@/lib/types";

const draftPrefix = "threadnest:composer:";
// Unsent words live only in this browser; sign-out and account deletion clear them.
export function forgetComposer() {
  try {
    for (const key of Object.keys(localStorage))
      if (key.startsWith(draftPrefix)) localStorage.removeItem(key);
  } catch {}
}
function readSaved(key: string | null) {
  try {
    const saved = key && JSON.parse(localStorage.getItem(key) || "null");
    return saved && typeof saved.title === "string" ? saved : null;
  } catch {
    return null;
  }
}

export function ComposerDialog({
  initialPost,
  onClose,
}: {
  initialPost?: Post;
  onClose: () => void;
}) {
  const { user } = useApp();
  const { mutate } = useSWRConfig();
  const router = useRouter();
  const savedKey = !initialPost && user ? draftPrefix + user.id : null;
  const [restored] = useState(() => readSaved(savedKey));
  const [title, setTitle] = useState(
    initialPost?.title || restored?.title || "",
  );
  const [content, setContent] = useState(
    initialPost?.content || restored?.content || "",
  );
  useEffect(() => {
    if (!savedKey) return;
    try {
      if (title || content)
        localStorage.setItem(savedKey, JSON.stringify({ title, content }));
      else localStorage.removeItem(savedKey);
    } catch {}
  }, [savedKey, title, content]);
  function forget() {
    try {
      if (savedKey) localStorage.removeItem(savedKey);
    } catch {}
  }
  const [saving, setSaving] = useState<"draft" | "publish" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [discardOpen, setDiscardOpen] = useState(false);
  const changed =
    title !== (initialPost?.title || "") ||
    content !== (initialPost?.content || "");
  const empty = !title.trim() || !content.trim();
  const titleLength = characters(title.trim());
  const contentLength = characters(content.trim());
  function close() {
    if (saving) return;
    if (changed) setDiscardOpen(true);
    else onClose();
  }
  async function save(published: boolean) {
    const parsed = postSchema.safeParse({ title, content, published });
    if (!parsed.success) {
      setError(parsed.error.issues[0].message);
      return;
    }
    setSaving(published ? "publish" : "draft");
    setError(null);
    setExpired(false);
    try {
      await clientRequest(
        initialPost ? `/api/posts/${initialPost.id}` : "/api/posts",
        { method: initialPost ? "PUT" : "POST", body: parsed.data },
      );
      await refreshPosts(mutate);
      toast.success(
        published
          ? initialPost?.published
            ? "Your post is updated."
            : "Your thought is out there."
          : "Draft saved. Just for you.",
      );
      forget();
      onClose();
      router.refresh();
    } catch (failure) {
      setError(errorMessage(failure));
      setExpired(failure instanceof ClientError && failure.status === 401);
    } finally {
      setSaving(null);
    }
  }
  return (
    <>
      <Dialog
        open
        onOpenChange={(open) => {
          if (!open) close();
        }}
      >
        <DialogContent
          className="composer-dialog"
          onInteractOutside={(event) => {
            if (saving) event.preventDefault();
          }}
        >
          <DialogHeader>
            <DialogTitle>
              {initialPost
                ? initialPost.published
                  ? "Edit post"
                  : "Edit draft"
                : "New post"}
            </DialogTitle>
            <DialogDescription>
              {initialPost?.published
                ? "Make it sound a little more like you."
                : restored
                  ? "Picking up where you left off."
                  : "A small thought is a good place to start."}
            </DialogDescription>
          </DialogHeader>
          <div className="composer-author">
            <UserAvatar
              name={user?.username || "You"}
              pictureId={user?.picture_id}
            />
            <div>
              <strong>{user?.username}</strong>
              <span>
                {initialPost?.published ? (
                  <>
                    <UsersRound size={12} />
                    Members only
                  </>
                ) : (
                  <>
                    <LockKeyhole size={12} />
                    Private until you post
                  </>
                )}
              </span>
            </div>
          </div>
          <form
            onSubmit={(event) => event.preventDefault()}
            className="composer-form"
          >
            <div className="field-group">
              <Label htmlFor="post-title">Title</Label>
              <Input
                id="post-title"
                autoFocus
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                aria-describedby="post-title-count"
                placeholder="Give your thought a title"
                disabled={!!saving}
              />
              <span
                id="post-title-count"
                className="character-count"
                data-over={titleLength > 120 || undefined}
              >
                {titleLength} / 120
              </span>
            </div>
            <div className="field-group">
              <Label htmlFor="post-content">Your thought</Label>
              <Textarea
                id="post-content"
                value={content}
                onChange={(event) => setContent(event.target.value)}
                aria-describedby="post-content-count"
                placeholder="What’s on your mind?"
                rows={7}
                disabled={!!saving}
              />
              <span
                id="post-content-count"
                className="character-count"
                data-over={contentLength > 2000 || undefined}
              >
                {contentLength.toLocaleString()} / 2,000
              </span>
            </div>
            {error && (
              <div role="alert" className="form-error">
                {error}
                {expired && (
                  <>
                    {" "}
                    <Link
                      href="/login"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="underline"
                    >
                      Sign in in a new tab
                    </Link>
                    , then come back and retry. Your text will stay here.
                  </>
                )}
              </div>
            )}
            <div className="composer-actions">
              <span className="composer-privacy">
                <UsersRound size={14} />
                Only members can read published posts
              </span>
              <div>
                {!initialPost?.published && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => save(false)}
                    disabled={empty || !!saving}
                  >
                    {saving === "draft" && (
                      <Loader2 className="animate-spin" size={15} />
                    )}
                    Save draft
                  </Button>
                )}
                <Button
                  type="button"
                  onClick={() => save(true)}
                  disabled={empty || !!saving}
                >
                  {saving === "publish" && (
                    <Loader2 className="animate-spin" size={15} />
                  )}
                  {initialPost?.published
                    ? "Save changes"
                    : initialPost
                      ? "Publish"
                      : "Post"}
                </Button>
              </div>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      <AlertDialog open={discardOpen} onOpenChange={setDiscardOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Leave this thought behind?</AlertDialogTitle>
            <AlertDialogDescription>
              Your unsaved changes will be discarded. You can keep writing and
              save a draft instead.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep writing</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                forget();
                onClose();
              }}
            >
              Discard changes
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
