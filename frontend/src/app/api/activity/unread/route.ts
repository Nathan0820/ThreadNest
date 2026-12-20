import { backend, errorResponse, json, requiredToken } from "@/lib/server/api";
export async function GET() {
  try {
    return json(
      await backend("/users/me/activity/unread", {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
