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
export const postSchema = z
  .object({
    title: z.string().trim().min(1, "Give your post a title.").max(120),
    content: z
      .string()
      .trim()
      .min(1, "Add a thought before posting.")
      .max(2000),
    published: z.boolean(),
  })
  .strict();

export function safeReturnPath(value: string | null | undefined) {
  return value &&
    (/^\/(mine|drafts|account)$/.test(value) ||
      /^\/post\/[1-9]\d*$/.test(value))
    ? value
    : "/";
}
