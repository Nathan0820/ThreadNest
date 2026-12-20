import {
  backend,
  errorResponse,
  json,
  requiredToken,
  withPage,
} from "@/lib/server/api";
export async function GET(request: Request) {
  try {
    return json(
      await backend(withPage(request, "/moderation/actions"), {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
