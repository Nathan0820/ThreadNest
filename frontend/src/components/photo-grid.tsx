"use client";
import { useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { refreshPosts } from "@/lib/feeds";
import { photoSrc } from "@/lib/photos";
import type { Photo } from "@/lib/types";

export function PhotoGrid({
  photos,
  title,
}: {
  photos: Photo[];
  title: string;
}) {
  const { mutate } = useSWRConfig();
  const refreshed = useRef(false);
  const opener = useRef<HTMLButtonElement | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  // Every refetch signs new links. Keep each one that loaded, or the browser downloads the photo again.
  const [loaded, setLoaded] = useState<Record<string, string | undefined>>({});
  if (!photos.length) return null;
  const single = photos.length === 1 ? photos[0] : null;
  const shown = open === null ? undefined : photos[open];
  const label = (index: number) =>
    single
      ? `Photo from “${title}”`
      : `Photo ${index + 1} of ${photos.length} from “${title}”`;
  const step = (by: number) =>
    setOpen((current) =>
      current === null ? null : (current + by + photos.length) % photos.length,
    );
  const src = (photo: Photo) => photoSrc(loaded[photo.id] ?? photo.url);
  function renewLinks(photo: Photo) {
    setLoaded((links) => ({ ...links, [photo.id]: undefined }));
    // Links last 5 minutes; a photo scrolled into view later gets fresh ones once.
    if (refreshed.current) return;
    refreshed.current = true;
    void refreshPosts(mutate);
  }
  return (
    <>
      <div
        className="post-photos"
        data-count={photos.length}
        style={
          single
            ? { aspectRatio: `${single.width} / ${single.height}` }
            : undefined
        }
      >
        {photos.map((photo, index) => (
          <button
            key={photo.id}
            type="button"
            aria-label={`Open ${label(index).replace("Photo", "photo")}`}
            onClick={(event) => {
              opener.current = event.currentTarget;
              setOpen(index);
            }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- signed links change every load, so the image optimizer can't cache them */}
            <img
              src={src(photo)}
              width={photo.width}
              height={photo.height}
              alt={label(index)}
              loading="lazy"
              decoding="async"
              onLoad={() => {
                refreshed.current = false;
                setLoaded((links) =>
                  links[photo.id] ? links : { ...links, [photo.id]: photo.url },
                );
              }}
              onError={() => renewLinks(photo)}
            />
          </button>
        ))}
      </div>
      <Dialog open={!!shown} onOpenChange={() => setOpen(null)}>
        {shown && open !== null && (
          <DialogContent
            className="photo-viewer"
            aria-describedby={undefined}
            // Without a DialogTrigger, Radix has nothing to hand focus back to.
            onCloseAutoFocus={() => opener.current?.focus()}
            onKeyDown={(event) => {
              if (single) return;
              if (event.key === "ArrowLeft") step(-1);
              if (event.key === "ArrowRight") step(1);
            }}
          >
            <DialogTitle className="sr-only">{label(open)}</DialogTitle>
            {/* eslint-disable-next-line @next/next/no-img-element -- the same signed link as the grid */}
            <img
              src={src(shown)}
              width={shown.width}
              height={shown.height}
              alt={label(open)}
              onError={() => renewLinks(shown)}
            />
            {!single && (
              <div className="photo-viewer-nav">
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Previous photo"
                  onClick={() => step(-1)}
                >
                  <ChevronLeft size={18} />
                </Button>
                <span aria-live="polite">
                  {open + 1} of {photos.length}
                </span>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Next photo"
                  onClick={() => step(1)}
                >
                  <ChevronRight size={18} />
                </Button>
              </div>
            )}
          </DialogContent>
        )}
      </Dialog>
    </>
  );
}
