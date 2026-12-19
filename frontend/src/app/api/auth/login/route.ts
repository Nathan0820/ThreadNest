import {
  ApiError,
  assertSameOrigin,
  authenticate,
  errorResponse,
  readBody,
} from "@/lib/server/api";
import { loginSchema } from "@/lib/validation";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    return await authenticate(await readBody(request, loginSchema));
  } catch (error) {
    return errorResponse(
      error instanceof ApiError && error.status === 401
        ? new ApiError(
            401,
            "The email or password isn’t right. Please try again.",
          )
        : error,
    );
  }
}
