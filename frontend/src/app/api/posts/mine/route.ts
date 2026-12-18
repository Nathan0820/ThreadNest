import {
  ApiError,
  backend,
  errorResponse,
  json,
  requiredToken,
} from "@/lib/server/api";
export async function GET(request: Request) {
  try {
    const published = new URL(request.url).searchParams.get("published");
    if (published !== null && !["true", "false"].includes(published))
      throw new ApiError(400, "Choose a valid post filter.");
    return json(
      await backend(
        "/posts/mine" + (published === null ? "" : "?published=" + published),
        { token: await requiredToken() },
      ),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
