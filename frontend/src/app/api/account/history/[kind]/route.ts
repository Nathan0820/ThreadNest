import {
  backend,
  errorResponse,
  json,
  requiredToken,
  withPage,
} from "@/lib/server/api";
import { historyPath } from "./path";
type Context = { params: Promise<{ kind: string }> };
export async function GET(request: Request, context: Context) {
  try {
    return json(
      await backend(withPage(request, await historyPath(context)), {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
