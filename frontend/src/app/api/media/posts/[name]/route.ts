import { backendResponse, errorResponse } from "@/lib/server/api";

// Photo links on Vercel, in local runs and in tests. On AWS they point straight at S3.
// The signature in the query is the permission, as with an S3 presigned link.
export async function GET(
  request: Request,
  context: { params: Promise<{ name: string }> },
) {
  const { name } = await context.params;
  const incoming = new URL(request.url).searchParams;
  const expires = incoming.get("expires") || "";
  const signature = incoming.get("signature") || "";
  if (
    !/^[0-9a-f]{32}\.jpg$/.test(name) ||
    !/^\d{1,12}$/.test(expires) ||
    !/^[0-9a-f]{64}$/.test(signature)
  )
    return new Response(null, { status: 404 });
  try {
    const query = new URLSearchParams({ expires, signature });
    const photo = await backendResponse(`/media/posts/${name}?${query}`);
    if (photo.headers.get("content-type") !== "image/jpeg")
      return new Response(null, { status: 502 });
    return new Response(photo.body, {
      headers: {
        "Content-Type": "image/jpeg",
        "Cache-Control": photo.headers.get("cache-control") || "no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch (error) {
    return errorResponse(error);
  }
}
