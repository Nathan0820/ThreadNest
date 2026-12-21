import {
  ApiError,
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBytes,
  requiredToken,
} from "@/lib/server/api";

// The browser shrinks photos to 2,048 px before upload; the API re-encodes them again.
const MAX_BYTES = 4 * 1024 * 1024;
const messages: Record<number, string> = {
  413: "That photo is too large to upload. Try another one.",
  415: "Choose a JPG, PNG or WebP photo.",
  422: "We couldn’t read that photo. Try another one.",
};

export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    if (request.headers.get("content-type") !== "image/jpeg")
      throw new ApiError(415, "Choose a JPG, PNG or WebP photo.");
    const body = new Blob([await readBytes(request, MAX_BYTES)], {
      type: "image/jpeg",
    });
    return json(await backend("/photos", { method: "POST", token, body }), 201);
  } catch (error) {
    if (error instanceof ApiError && messages[error.status])
      error = new ApiError(error.status, messages[error.status]);
    return errorResponse(error, true);
  }
}
