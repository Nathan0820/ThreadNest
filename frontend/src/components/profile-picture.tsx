"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { refreshPosts } from "@/lib/feeds";
import { Camera, Upload } from "lucide-react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarImage, AvatarFallback } from "@/components/ui/avatar";
import { UserAvatar } from "@/components/user-avatar";
import type { User } from "@/lib/types";
import { errorMessage } from "@/lib/client-api";

async function thumbnail(file: File) {
  if (
    !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
    file.size > 5 * 1024 * 1024
  )
    throw new Error("Choose a JPG, PNG or WebP up to 5 MB.");
  const image = await createImageBitmap(file).catch(() => {
    throw new Error("Unable to read this image. Try another photo.");
  });
  try {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 256;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Image processing is unavailable.");
    const side = Math.min(image.width, image.height);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, 256, 256);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(
      image,
      (image.width - side) / 2,
      (image.height - side) / 2,
      side,
      side,
      0,
      0,
      256,
      256,
    );
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (blob) =>
          blob ? resolve(blob) : reject(new Error("Unable to prepare photo.")),
        "image/jpeg",
        0.9,
      ),
    );
  } finally {
    image.close();
  }
}

export function ProfilePicture({ user }: { user: User }) {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [change, setChange] = useState<{ blob: Blob; url: string } | null>(
    null,
  );
  const [remove, setRemove] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(
    () => () => {
      if (change) URL.revokeObjectURL(change.url);
    },
    [change],
  );
  function reset() {
    setChange(null);
    setError("");
    setRemove(false);
  }
  async function choose(file: File) {
    reset();
    setBusy(true);
    try {
      const blob = await thumbnail(file);
      setChange({ blob, url: URL.createObjectURL(blob) });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/account/picture", {
        method: remove ? "DELETE" : "PUT",
        headers: { "X-Profile-User": String(user.id) },
        body: remove ? undefined : change?.blob,
      }).catch(() => {
        throw new Error(
          "You appear to be offline. Check your connection and try again.",
        );
      });
      if (response.status === 409)
        throw new Error("Your account changed. Reload before continuing.");
      if (!response.ok)
        throw new Error(
          response.status === 401
            ? "Sign in again to update your picture."
            : "Couldn’t update your picture. Please try again.",
        );
      router.refresh();
      void refreshPosts(mutate);
      toast.success(
        remove ? "Profile picture removed." : "Profile picture updated.",
      );
      setOpen(false);
      reset();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const preview = remove
    ? null
    : change?.url || (user.picture_id && "/api/pictures/" + user.picture_id);
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) {
          reset();
          setOpen(next);
        }
      }}
    >
      <DialogTrigger asChild>
        <button
          className="picture-trigger"
          type="button"
          aria-label="Edit profile picture"
          title="Edit profile picture"
        >
          <UserAvatar
            name={user.username}
            pictureId={user.picture_id}
            className="account-avatar"
          />
          <span>
            <Camera size={15} />
          </span>
        </button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Profile picture</DialogTitle>
          <DialogDescription>
            Your picture is public and appears alongside your posts.
          </DialogDescription>
        </DialogHeader>
        <Avatar className="mx-auto size-32">
          {preview && (
            <AvatarImage
              key={preview}
              src={preview}
              alt="Profile picture preview"
            />
          )}
          <AvatarFallback className="text-4xl">
            {user.username[0].toUpperCase()}
          </AvatarFallback>
        </Avatar>
        <input
          type="file"
          hidden
          ref={input}
          aria-label="Upload profile picture"
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void choose(file);
          }}
        />
        <div className="grid gap-2 text-center">
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            <Upload />
            Choose photo
          </Button>
          <p className="text-xs text-muted-foreground">
            JPG, PNG or WebP · Up to 5 MB · Center crop
          </p>
          {user.picture_id && !remove && (
            <Button
              variant="ghost"
              className="text-destructive"
              disabled={busy}
              onClick={() => {
                reset();
                setRemove(true);
              }}
            >
              Remove photo
            </Button>
          )}
          {error && (
            <p className="text-sm text-destructive" role="alert">
              {error}
            </p>
          )}
        </div>
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => setOpen(false)}
          >
            Cancel
          </Button>
          <Button disabled={busy || (!change && !remove)} onClick={save}>
            {remove ? "Confirm removal" : "Save picture"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
