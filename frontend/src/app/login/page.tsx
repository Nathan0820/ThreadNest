import { redirect } from "next/navigation";
import { AuthForm } from "@/components/auth-form";
import { getSession } from "@/lib/server/api";
import { safeReturnPath } from "@/lib/validation";
export const metadata = { title: "Sign in" };
export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{
    next?: string;
    reason?: string;
    registered?: string;
    reset?: string;
  }>;
}) {
  const [params, session] = await Promise.all([searchParams, getSession()]);
  if (session.user) redirect(safeReturnPath(params.next));
  return (
    <AuthForm
      mode="login"
      next={params.next}
      expired={params.reason === "expired"}
      registered={params.registered === "1"}
      reset={params.reset === "1"}
    />
  );
}
