import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  postId,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { hiddenSchema } from "@/lib/validation";
type Context = { params: Promise<{ id: string }> };
// An operator hides or un-hides a post with a reason; FastAPI checks the role.
export async function PUT(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(`/posts/${postId((await context.params).id)}/hidden`, {
        method: "PUT",
        token: access,
        body: await readBody(request, hiddenSchema),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
