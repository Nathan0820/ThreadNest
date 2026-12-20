import {
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
  withPage,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
export async function GET(request: Request, context: Context) {
  try {
    const name = username((await context.params).username);
    return json(
      await backend(withPage(request, `/users/${name}/following`), {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(memberError(error), true);
  }
}
