import { ApiError, errorResponse } from "@/lib/server/api";
// The shared 409 message is about registration; for comments a 409 means they're closed.
export function commentError(error: unknown) {
  return errorResponse(
    error instanceof ApiError && error.status === 409
      ? new ApiError(409, "Comments are closed on this post.")
      : error,
    true,
  );
}
