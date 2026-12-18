import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  postId,
  readBody,
  requiredToken,
  token,
} from "@/lib/server/api";
import { postSchema } from "@/lib/validation";
type Context = { params: Promise<{ id: string }> };
export async function GET(_request: Request, context: Context) {
  try {
    return json(
      await backend("/posts/" + postId((await context.params).id), {
        token: await token(),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
export async function PUT(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend("/posts/" + postId((await context.params).id), {
        method: "PUT",
        token: access,
        body: await readBody(request, postSchema),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
export async function DELETE(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    await backend("/posts/" + postId((await context.params).id), {
      method: "DELETE",
      token: await requiredToken(),
    });
    return new NextResponse(null, {
      status: 204,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    return errorResponse(error, true);
  }
}
