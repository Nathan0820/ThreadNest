import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  errorResponse,
  postId,
  requiredToken,
} from "@/lib/server/api";
import { historyPath } from "../path";
type Context = { params: Promise<{ kind: string; id: string }> };
export async function DELETE(request: Request, context: Context) {
  try {
    assertSameOrigin(request);
    const path = `${await historyPath(context)}/${postId((await context.params).id)}`;
    await backend(path, { method: "DELETE", token: await requiredToken() });
    return new NextResponse(null, {
      status: 204,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    return errorResponse(error, true);
  }
}
