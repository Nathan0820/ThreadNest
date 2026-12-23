import { ClientError } from "@/lib/client-api";

export const MAX_PHOTOS = 4;
const LONG_EDGE = 2048;
// Matches the cap in app/api/photos/route.ts.
export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

// Photo links are API paths served through the gateway, except S3 ones, which are full URLs.
export function photoSrc(url: string) {
  return url.startsWith("/") ? "/api" + url : url;
}

/** Upright, at most 2,048 px and re-encoded as JPEG, which also drops the file's metadata. */
export async function preparePhoto(file: File) {
  if (
    !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
    file.size > 25 * 1024 * 1024
  )
    throw new Error("Choose a JPG, PNG or WebP photo up to 25 MB.");
  const image = await createImageBitmap(file, {
    imageOrientation: "from-image",
  }).catch(() => {
    throw new Error("We couldn’t read that photo. Try another one.");
  });
  try {
    const scale = Math.min(1, LONG_EDGE / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Photo processing is unavailable.");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    // Busy photos can pass the gateway's cap at high quality: step down until one fits.
    for (const quality of [0.88, 0.75, 0.6]) {
      const blob = await new Promise<Blob>((resolve, reject) =>
        canvas.toBlob(
          (result) =>
            result
              ? resolve(result)
              : reject(new Error("We couldn’t prepare that photo.")),
          "image/jpeg",
          quality,
        ),
      );
      if (blob.size <= MAX_UPLOAD_BYTES) return blob;
    }
    throw new Error("That photo is too detailed to upload. Try another one.");
  } finally {
    image.close();
  }
}

export async function uploadPhoto(blob: Blob) {
  let response: Response;
  try {
    response = await fetch("/api/photos", {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: { "Content-Type": "image/jpeg" },
      body: blob,
    });
  } catch {
    throw new ClientError(
      503,
      "You appear to be offline. Check your connection and try again.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new ClientError(
      response.status,
      data?.message || "We couldn’t upload that photo. Please try again.",
    );
  return data as { id: string; width: number; height: number };
}
