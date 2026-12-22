import "server-only";
import { cookies, headers } from "next/headers";
import { NextResponse } from "next/server";
import { cache } from "react";
import type { z } from "zod";
import type { Session, User } from "@/lib/types";

export const SESSION_COOKIE = "threadnest_session";
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
const messages: Record<number, string> = {
  401: "Your session has expired. Sign in again to continue.",
  403: "You don’t have permission to do that.",
  404: "This post isn’t available. It may be private or have been deleted.",
  409: "That username or email is already registered.",
  422: "Please check your details and try again.",
};
export const sessionOptions = {
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax" as const,
  path: "/",
};
export function json(data: unknown, status = 200) {
  return NextResponse.json(data, {
    status,
    headers: { "Cache-Control": "no-store", Pragma: "no-cache" },
  });
}
// FastAPI sees only this server, so pass on the browser's address, proven by a shared secret.
async function clientAddressHeaders(): Promise<Record<string, string>> {
  const secret = process.env.GATEWAY_SECRET;
  if (!secret) return {};
  // shortcut: trusts the first X-Forwarded-For entry, which a client can forge to dodge the
  // per-address limit (the per-email limit still holds); use the host's own client-IP header once verified
  const address = (await headers())
    .get("x-forwarded-for")
    ?.split(",")[0]
    ?.trim();
  return address
    ? { "X-Client-Address": address, "X-Gateway-Secret": secret }
    : {};
}
function retryMessage(response: Response) {
  const minutes = Math.ceil(
    Number(response.headers.get("retry-after") || 60) / 60,
  );
  return `Too many attempts. Please try again in ${minutes === 1 ? "a minute" : `${minutes} minutes`}.`;
}
export function errorResponse(error: unknown, clearSession = false) {
  const known = error instanceof ApiError;
  // The visitor gets a general message, so the cause must reach the server log.
  if (!known) console.error(error);
  const response = json(
    {
      message: known
        ? error.message
        : "Something went wrong. Please try again.",
    },
    known ? error.status : 500,
  );
  if (clearSession && known && error.status === 401)
    response.cookies.set(SESSION_COOKIE, "", { ...sessionOptions, maxAge: 0 });
  return response;
}
export async function token() {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}
export async function requiredToken() {
  const value = await token();
  if (!value) throw new ApiError(401, messages[401]);
  return value;
}
export function assertSameOrigin(request: Request) {
  const incoming = new URL(request.url);
  // Next.js normalizes loopback URLs to localhost; Host preserves the browser origin.
  // Public reverse proxies must use APP_ORIGIN, never forwarded host headers.
  const host = request.headers.get("host");
  if (host) incoming.host = host;
  const expected = new URL(process.env.APP_ORIGIN || incoming.origin).origin;
  if (
    request.headers.get("origin") !== expected ||
    request.headers.get("sec-fetch-site") === "cross-site"
  ) {
    throw new ApiError(
      403,
      "This request couldn’t be verified. Refresh the page and try again.",
    );
  }
}
export async function readBytes(request: Request, limit: number) {
  const reader = request.body?.getReader();
  if (!reader) throw new ApiError(400, "Enter the required details.");
  const chunks: Uint8Array[] = [];
  let length = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    length += value.byteLength;
    if (length > limit) {
      await reader.cancel();
      throw new ApiError(413, "That request is too large.");
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return bytes;
}
export async function readBody<T>(
  request: Request,
  schema: z.ZodType<T>,
): Promise<T> {
  if (
    !request.headers
      .get("content-type")
      ?.toLowerCase()
      .startsWith("application/json")
  )
    throw new ApiError(415, "Send a JSON request.");
  const bytes = await readBytes(request, 16384);
  let input: unknown;
  try {
    input = JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    throw new ApiError(400, "Check the request and try again.");
  }
  const parsed = schema.safeParse(input);
  if (!parsed.success)
    throw new ApiError(422, parsed.error.issues[0]?.message || messages[422]);
  return parsed.data;
}
type BackendOptions = { method?: string; token?: string; body?: unknown };
export async function backendResponse(
  path: string,
  options: BackendOptions = {},
) {
  let response: Response;
  try {
    const origin = new URL(process.env.API_BASE_URL || "http://127.0.0.1:8001");
    if (
      !["http:", "https:"].includes(origin.protocol) ||
      origin.username ||
      origin.password ||
      origin.search ||
      origin.hash ||
      origin.pathname !== "/"
    )
      throw new Error("Invalid API origin");
    response = await fetch(new URL(path, origin), {
      method: options.method || "GET",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10000),
      headers: {
        Accept: "application/json, image/jpeg",
        ...(options.body instanceof Blob
          ? { "Content-Type": options.body.type }
          : options.body
            ? { "Content-Type": "application/json" }
            : {}),
        ...(options.token ? { Authorization: `Bearer ${options.token}` } : {}),
        ...(await clientAddressHeaders()),
      },
      body:
        options.body instanceof Blob
          ? options.body
          : options.body
            ? JSON.stringify(options.body)
            : undefined,
    });
  } catch (error) {
    // The kind of failure only: a path can name a member or hold a signed link.
    const { name, cause } = error as Error & { cause?: { code?: string } };
    console.error("API request failed:", name, cause?.code ?? "");
    throw new ApiError(
      503,
      "We can’t reach Threadnest right now. Please try again in a moment.",
    );
  }
  if (response.status === 429) throw new ApiError(429, retryMessage(response));
  if (!response.ok)
    throw new ApiError(
      response.status >= 500 ? 503 : response.status,
      messages[response.status] ||
        "We couldn’t complete that request. Please try again.",
    );
  return response;
}
export async function backend<T>(
  path: string,
  options: BackendOptions = {},
): Promise<T> {
  const response = await backendResponse(path, options);
  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(
      503,
      "Threadnest returned an unexpected response. Please try again.",
    );
  }
}
export const getSession = cache(async (): Promise<Session> => {
  const value = await token();
  if (!value) return { user: null, unavailable: false };
  try {
    return {
      user: await backend<User>("/users/me", { token: value }),
      unavailable: false,
    };
  } catch (error) {
    return {
      user: null,
      unavailable: !(error instanceof ApiError && error.status === 401),
    };
  }
});
export async function authenticate(credentials: {
  email: string;
  password: string;
}) {
  const result = await backend<{ access_token: string; expires_in: number }>(
    "/login",
    { method: "POST", body: credentials },
  );
  if (
    typeof result.access_token !== "string" ||
    !Number.isFinite(result.expires_in) ||
    result.expires_in <= 0
  )
    throw new ApiError(
      503,
      "Sign-in is temporarily unavailable. Please try again.",
    );
  const user = await backend<User>("/users/me", { token: result.access_token });
  const response = json({ user });
  response.cookies.set(SESSION_COOKIE, result.access_token, {
    ...sessionOptions,
    maxAge: Math.min(Math.floor(result.expires_in), 1800),
  });
  return response;
}
// The API's 400 for an emailed link that is unknown, used or expired.
export const expiredLink = (error: unknown) =>
  error instanceof ApiError && error.status === 400
    ? new ApiError(400, "This link has expired or was already used.")
    : error;
export function postId(value: string) {
  if (!/^[1-9]\d*$/.test(value) || Number(value) > 2147483647)
    throw new ApiError(404, messages[404]);
  return value;
}
const missingMember = "We couldn’t find that member.";
export function username(value: string) {
  if (!/^[A-Za-z0-9_]{3,30}$/.test(value))
    throw new ApiError(404, missingMember);
  return value.toLowerCase();
}
// The shared 404 copy talks about posts; on profile routes a 404 means the member.
export const memberError = (error: unknown) =>
  error instanceof ApiError && error.status === 404
    ? new ApiError(404, missingMember)
    : error;
// Forward only the page parameters to a paged FastAPI list; FastAPI validates them.
export function withPage(request: Request, path: string) {
  const incoming = new URL(request.url).searchParams;
  const query = new URLSearchParams();
  for (const name of ["limit", "cursor"]) {
    const value = incoming.get(name);
    if (value !== null) query.set(name, value);
  }
  return query.size ? path + "?" + query : path;
}
