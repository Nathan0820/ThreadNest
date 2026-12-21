"use client";
import { useRef } from "react";
import { useSWRConfig } from "swr";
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
  if (!photos.length) return null;
  const single = photos.length === 1 ? photos[0] : null;
  return (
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
        // eslint-disable-next-line @next/next/no-img-element -- signed links change every load, so the image optimizer can't cache them
        <img
          key={photo.id}
          src={photoSrc(photo.url)}
          width={photo.width}
          height={photo.height}
          alt={
            photos.length === 1
              ? `Photo from “${title}”`
              : `Photo ${index + 1} of ${photos.length} from “${title}”`
          }
          loading="lazy"
          decoding="async"
          onError={() => {
            // Links last 5 minutes; a photo scrolled into view later gets fresh ones once.
            if (refreshed.current) return;
            refreshed.current = true;
            void refreshPosts(mutate);
          }}
        />
      ))}
    </div>
  );
}
