import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  errorResponse,
  requiredToken,
} from "@/lib/server/api";
// Mark all as read. Safe to repeat.
export async function PUT(request: Request) {
  try {
    assertSameOrigin(request);
    await backend("/users/me/activity/read", {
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
