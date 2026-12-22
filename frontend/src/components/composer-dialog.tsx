"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { refreshPosts } from "@/lib/feeds";
import { UsersRound, Loader2, LockKeyhole, ImagePlus, X } from "lucide-react";
import { toast } from "sonner";
import { useApp } from "@/components/app-shell";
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
import { MAX_PHOTOS, photoSrc, preparePhoto, uploadPhoto } from "@/lib/photos";
import type { Post } from "@/lib/types";

// A photo in the composer: `id` is set once the upload has finished.
type DraftPhoto = {
  key: string;
  id?: string;
  preview: string;
  local?: boolean;
};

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
  prompt,
  onClose,
}: {
  initialPost?: Post;
  prompt?: string;
  onClose: () => void;
}) {
  const [published, setPublished] = useState(initialPost?.published ?? false);
  const { mutate } = useSWRConfig();
  const router = useRouter();
  const { user } = useApp();
  const isPrivate = !!user?.is_private;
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
  const [photos, setPhotos] = useState<DraftPhoto[]>(() =>
    (initialPost?.photos ?? []).map((photo) => ({
      key: photo.id,
      id: photo.id,
      preview: photoSrc(photo.url),
    })),
  );
  const previews = useRef(new Set<string>());
  useEffect(() => {
    const urls = previews.current;
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, []);
  const picker = useRef<HTMLInputElement>(null);
  const uploading = photos.some((photo) => !photo.id);
  function dropPhoto(key: string) {
    setPhotos((current) => {
      const photo = current.find((item) => item.key === key);
      if (photo?.local) {
        URL.revokeObjectURL(photo.preview);
        previews.current.delete(photo.preview);
      }
      return current.filter((item) => item.key !== key);
    });
  }
  async function addPhotos(files: File[]) {
    const room = MAX_PHOTOS - photos.length;
    setError(files.length > room ? `Add up to ${MAX_PHOTOS} photos.` : null);
    await Promise.all(
      files.slice(0, Math.max(0, room)).map(async (file) => {
        const key = crypto.randomUUID();
        setPhotos((current) => [...current, { key, preview: "" }]);
        try {
          const blob = await preparePhoto(file);
          const preview = URL.createObjectURL(blob);
          previews.current.add(preview);
          setPhotos((current) =>
            current.map((item) =>
              item.key === key ? { ...item, preview, local: true } : item,
            ),
          );
          const { id } = await uploadPhoto(blob);
          setPhotos((current) =>
            current.map((item) => (item.key === key ? { ...item, id } : item)),
          );
        } catch (failure) {
          dropPhoto(key);
          setError(errorMessage(failure));
          setExpired(failure instanceof ClientError && failure.status === 401);
        }
      }),
    );
  }
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [discardOpen, setDiscardOpen] = useState(false);
  const photoIds = photos.map((photo) => photo.id ?? "");
  const changed =
    title !== (initialPost?.title || "") ||
    content !== (initialPost?.content || "") ||
    photoIds.join() !==
      (initialPost?.photos ?? []).map((photo) => photo.id).join();
  const empty = !title.trim() || !content.trim();
  const titleLength = characters(title.trim());
  const contentLength = characters(content.trim());
  function close() {
    if (saving) return;
    if (changed) setDiscardOpen(true);
    else onClose();
  }
  async function save() {
    const parsed = postSchema.safeParse({
      title,
      content,
      published,
      photo_ids: photoIds,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0].message);
      return;
    }
    setSaving(true);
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
      setSaving(false);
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
                ? isPrivate
                  ? "Approved followers only"
                  : "Members only"
                : initialPost || restored
                  ? "Picking up where you left off."
                  : prompt || "Private until you post"}
            </DialogDescription>
          </DialogHeader>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (!saving && !empty && !uploading) void save();
            }}
            className="composer-form"
          >
            <fieldset disabled={saving} className="audience">
              <legend>Who can read it</legend>
              <div>
                <label>
                  <input
                    type="radio"
                    name="visibility"
                    checked={!published}
                    onChange={() => setPublished(false)}
                  />
                  <LockKeyhole size={16} />
                  <span>
                    Only you<small>Save a private draft</small>
                  </span>
                </label>
                <label>
                  <input
                    type="radio"
                    name="visibility"
                    checked={published}
                    onChange={() => setPublished(true)}
                  />
                  <UsersRound size={16} />
                  <span>
                    {isPrivate ? "Followers" : "Members"}
                    <small>
                      {isPrivate
                        ? "Only ones you approve"
                        : "Share in the feed"}
                    </small>
                  </span>
                </label>
              </div>
            </fieldset>
            {initialPost?.published && !published && (
              <p className="rounded-xl bg-secondary p-3 text-sm" role="status">
                Saving this draft hides the post, likes and comments from other
                members. If you publish again, any remaining likes and comments
                will reappear.
              </p>
            )}
            <div className="field-group">
              <Label htmlFor="post-title">Title</Label>
              <Input
                id="post-title"
                autoFocus
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                aria-describedby="post-title-count"
                placeholder="Give your thought a title"
                disabled={saving}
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
                disabled={saving}
              />
              <span
                id="post-content-count"
                className="character-count"
                data-over={contentLength > 2000 || undefined}
              >
                {contentLength.toLocaleString()} / 2,000
              </span>
            </div>
            <div className="field-group composer-photos">
              <div className="composer-photos-head">
                <span>Photos</span>
                <span className="character-count">
                  {photos.length} / {MAX_PHOTOS}
                </span>
              </div>
              {photos.length > 0 && (
                <ul aria-label="Photos in this post">
                  {photos.map((photo, index) => (
                    <li key={photo.key} data-uploading={!photo.id || undefined}>
                      {photo.preview && (
                        // eslint-disable-next-line @next/next/no-img-element -- local previews and signed links
                        <img src={photo.preview} alt={`Photo ${index + 1}`} />
                      )}
                      {!photo.id && (
                        <span className="photo-state" role="status">
                          <Loader2 className="animate-spin" size={16} />
                          <span className="sr-only">Uploading photo</span>
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => dropPhoto(photo.key)}
                        disabled={saving || !photo.id}
                        aria-label={`Remove photo ${index + 1}`}
                      >
                        <X size={14} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <input
                ref={picker}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                multiple
                hidden
                aria-label="Choose photos"
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  event.target.value = "";
                  if (files.length) void addPhotos(files);
                }}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => picker.current?.click()}
                disabled={saving || photos.length >= MAX_PHOTOS}
              >
                <ImagePlus size={15} />
                Add photos
              </Button>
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
                {isPrivate
                  ? "Only followers you approve can read published posts"
                  : "Only members can read published posts"}
              </span>
              <div>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={close}
                  disabled={saving}
                >
                  Cancel
                </Button>
                <Button type="submit" disabled={empty || saving || uploading}>
                  {saving && <Loader2 className="animate-spin" size={15} />}
                  {!published
                    ? "Save draft"
                    : initialPost?.published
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
