import {
  ApiError,
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBytes,
  requiredToken,
} from "@/lib/server/api";

// Reject a stale editor if the browser signed into another account in a second tab.
async function pictureToken(request: Request) {
  assertSameOrigin(request);
  const token = await requiredToken();
  const current = await backend<{ id: number }>("/users/me", { token });
  if (request.headers.get("X-Profile-User") !== String(current.id))
    throw new ApiError(409, "Account changed.");
  return token;
}

export async function PUT(request: Request) {
  try {
    const token = await pictureToken(request);
    if (request.headers.get("content-type") !== "image/jpeg")
      throw new ApiError(415, "Choose a JPEG thumbnail.");
    const body = new Blob([await readBytes(request, 96 * 1024)], {
      type: "image/jpeg",
    });
    return json(
      await backend("/users/me/picture", { method: "PUT", token, body }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
export async function DELETE(request: Request) {
  try {
    await backend("/users/me/picture", {
      method: "DELETE",
      token: await pictureToken(request),
    });
    return new Response(null, { status: 204 });
  } catch (error) {
    return errorResponse(error, true);
  }
}
