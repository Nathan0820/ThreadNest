import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  errorResponse,
  postId,
  requiredToken,
} from "@/lib/server/api";
type Context = { params: Promise<{ id: string }> };
// Marks one of your Activity entries read. Safe to repeat.
export async function PUT(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const id = postId((await context.params).id);
    await backend(`/users/me/activity/${id}/read`, {
      method: "PUT",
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
