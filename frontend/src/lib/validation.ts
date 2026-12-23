import { z } from "zod";

export const loginSchema = z
  .object({
    email: z.string().trim().email("Enter a valid email address.").max(254),
    password: z.string().min(1, "Enter your password.").max(128),
  })
  .strict();
export const registrationSchema = loginSchema.extend({
  username: z
    .string()
    .regex(
      /^[A-Za-z0-9_]{3,30}$/,
      "Use 3–30 letters, numbers, or underscores.",
    ),
  password: z
    .string()
    .min(12, "Use at least 12 characters.")
    .max(128)
    .refine(
      (value) => value.trim().length > 0,
      "Choose a password with more than spaces.",
    ),
});
export const recoverySchema = loginSchema.pick({ email: true }).strict();
// Tokens are URL-safe base64 from the API's secrets.token_urlsafe(32).
const linkToken = z
  .string()
  .regex(/^[A-Za-z0-9_-]{20,128}$/, "This link is incomplete.");
export const linkSchema = z.object({ token: linkToken }).strict();
export const resetSchema = z
  .object({ token: linkToken, password: registrationSchema.shape.password })
  .strict();
// The counter counts code points, as zod's max() and the API (Python len) do, so an emoji counts once.
export const characters = (value: string) => [...value].length;
export const postSchema = z
  .object({
    title: z
      .string()
      .trim()
      .min(1, "Give your post a title.")
      .max(120, "Keep the title to 120 characters or fewer."),
    content: z
      .string()
      .trim()
      .min(1, "Add a thought before posting.")
      .max(2000, "Keep your thought to 2,000 characters or fewer."),
    published: z.boolean(),
    photo_ids: z
      .array(z.string().regex(/^[0-9a-f]{32}$/))
      .max(4, "Add up to 4 photos.")
      .optional(),
  })
  .strict();
const commentText = z
  .string()
  .trim()
  .min(1, "Write something before sending.")
  .max(1000, "Keep your comment to 1,000 characters or fewer.");
export const commentEditSchema = z.object({ content: commentText }).strict();
// client_id is chosen once per comment and resent on retry, so a retry can't post twice.
export const commentSchema = commentEditSchema
  .extend({ client_id: z.string().regex(/^[A-Za-z0-9-]{8,64}$/) })
  .strict();
export const privacySchema = z.object({ private: z.boolean() }).strict();
export const commentsOpenSchema = z.object({ open: z.boolean() }).strict();
export const hiddenSchema = z
  .object({
    hidden: z.boolean(),
    reason: z
      .string()
      .trim()
      .min(1, "Give a reason.")
      .max(500, "Keep the reason under 500 characters."),
  })
  .strict();

export function safeReturnPath(value: string | null | undefined) {
  return value &&
    (/^\/(mine|drafts|account|following|activity|history|moderation)$/.test(
      value,
    ) ||
      /^\/post\/[1-9]\d*$/.test(value) ||
      /^\/people\/[A-Za-z0-9_]{3,30}(\/(followers|following))?$/.test(value))
    ? value
    : "/";
}
