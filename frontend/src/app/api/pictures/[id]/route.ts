import { backendResponse, errorResponse } from "@/lib/server/api";
export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  if (!/^[0-9a-f]{32}$/.test(id)) return new Response(null, { status: 404 });
  try {
    const photo = await backendResponse("/users/pictures/" + id);
    if (photo.headers.get("content-type") !== "image/jpeg")
      return new Response(null, { status: 502 });
    return new Response(photo.body, {
      headers: {
        "Content-Type": "image/jpeg",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch (error) {
    return errorResponse(error);
  }
}
