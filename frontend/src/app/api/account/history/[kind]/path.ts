import { ApiError } from "@/lib/server/api";
export type Context = { params: Promise<{ kind: string; id?: string }> };
// The member's own likes or comments; anything else is a 404.
export async function historyPath(context: Context) {
  const { kind } = await context.params;
  if (kind !== "likes" && kind !== "comments")
    throw new ApiError(404, "Not found.");
  return `/users/me/${kind}`;
}
