import { VerifyEmail } from "@/components/account-access";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Verify your email", referrer: "no-referrer" };
export default async function VerifyEmailPage() {
  const session = await getSession();
  return <VerifyEmail signedIn={!!session.user} />;
}
