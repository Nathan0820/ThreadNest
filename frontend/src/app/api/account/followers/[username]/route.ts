import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
// Remove someone from your followers. They can ask again.
export async function DELETE(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    await backend(
      `/users/me/followers/${username((await context.params).username)}`,
      { method: "DELETE", token },
    );
    return json({ ok: true });
  } catch (error) {
    return errorResponse(memberError(error), true);
  }
}
