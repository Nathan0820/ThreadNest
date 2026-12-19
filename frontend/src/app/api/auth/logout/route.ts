import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  errorResponse,
  SESSION_COOKIE,
  sessionOptions,
} from "@/lib/server/api";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const response = new NextResponse(null, {
      status: 204,
      headers: { "Cache-Control": "no-store" },
    });
    response.cookies.set(SESSION_COOKIE, "", { ...sessionOptions, maxAge: 0 });
    return response;
  } catch (error) {
    return errorResponse(error);
  }
}
