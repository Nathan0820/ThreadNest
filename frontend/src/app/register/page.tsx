import { redirect } from "next/navigation";
import { AuthForm } from "@/components/auth-form";
import { getSession } from "@/lib/server/api";
import { safeReturnPath } from "@/lib/validation";
export const metadata = { title: "Join the conversation" };
export default async function RegisterPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const [params, session] = await Promise.all([searchParams, getSession()]);
  if (session.user) redirect(safeReturnPath(params.next));
  return <AuthForm mode="register" next={params.next} />;
}
