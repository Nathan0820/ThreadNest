import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  json,
  postId,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { commentEditSchema } from "@/lib/validation";
import { commentError } from "../errors";
type Context = { params: Promise<{ id: string; commentId: string }> };
async function commentPath(context: Context) {
  const { id, commentId } = await context.params;
  return `/posts/${postId(id)}/comments/${postId(commentId)}`;
}
export async function PUT(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(await commentPath(context), {
        method: "PUT",
        token: access,
        body: await readBody(request, commentEditSchema),
      }),
    );
  } catch (error) {
    return commentError(error);
  }
}
export async function DELETE(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    await backend(await commentPath(context), {
      method: "DELETE",
      token: await requiredToken(),
    });
    return new NextResponse(null, {
      status: 204,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    return commentError(error);
  }
}
