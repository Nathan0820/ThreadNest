import { redirect } from "next/navigation";
import { AccountView } from "@/components/account-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Your account" };
export default async function AccountPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/account");
  return <AccountView />;
}
