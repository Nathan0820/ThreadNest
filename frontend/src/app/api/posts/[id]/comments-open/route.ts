import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  postId,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { commentsOpenSchema } from "@/lib/validation";
type Context = { params: Promise<{ id: string }> };
// The post's author closes or reopens comments; FastAPI checks ownership.
export async function PUT(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(
        `/posts/${postId((await context.params).id)}/comments-open`,
        {
          method: "PUT",
          token: access,
          body: await readBody(request, commentsOpenSchema),
        },
      ),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
