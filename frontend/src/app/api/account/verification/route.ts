import {
  ApiError,
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  requiredToken,
} from "@/lib/server/api";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    try {
      await backend("/users/me/verification", { method: "POST", token });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409)
        return json({ message: "Your email is already verified." }, 409);
      throw error;
    }
    return json({ sent: true }, 202);
  } catch (error) {
    return errorResponse(error, true);
  }
}
