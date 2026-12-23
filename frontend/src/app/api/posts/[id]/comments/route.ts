import {
  assertSameOrigin,
  backend,
  json,
  postId,
  readBody,
  requiredToken,
  withPage,
} from "@/lib/server/api";
import { commentSchema } from "@/lib/validation";
import { commentError } from "./errors";
type Context = { params: Promise<{ id: string }> };
export async function GET(request: Request, context: Context) {
  try {
    const path = `/posts/${postId((await context.params).id)}/comments`;
    return json(
      await backend(withPage(request, path), {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return commentError(error);
  }
}
export async function POST(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(`/posts/${postId((await context.params).id)}/comments`, {
        method: "POST",
        token: access,
        body: await readBody(request, commentSchema),
      }),
      201,
    );
  } catch (error) {
    return commentError(error);
  }
}
