import {
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
export async function GET(_request: Request, context: Context) {
  try {
    return json(
      await backend("/users/" + username((await context.params).username), {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(memberError(error), true);
  }
}
