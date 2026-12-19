import { NextResponse } from "next/server";
import {
  assertSameOrigin,
  backend,
  errorResponse,
  readBody,
  requiredToken,
  SESSION_COOKIE,
  sessionOptions,
  ApiError,
  json,
} from "@/lib/server/api";
import { loginSchema, registrationSchema } from "@/lib/validation";

const confirmation = loginSchema
  .pick({ password: true })
  .extend({ username: registrationSchema.shape.username });
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    const body = await readBody(request, confirmation);
    try {
      await backend("/users/me/delete", { method: "POST", token, body });
    } catch (error) {
      if (error instanceof ApiError && error.status === 403)
        return json({ message: "The current password is incorrect." }, 403);
      if (error instanceof ApiError && error.status === 409)
        return json(
          { message: "Your account changed. Reload before continuing." },
          409,
        );
      throw error;
    }
    const response = new NextResponse(null, {
      status: 204,
      headers: { "Cache-Control": "no-store" },
    });
    response.cookies.set(SESSION_COOKIE, "", { ...sessionOptions, maxAge: 0 });
    return response;
  } catch (error) {
    return errorResponse(error, true);
  }
}
