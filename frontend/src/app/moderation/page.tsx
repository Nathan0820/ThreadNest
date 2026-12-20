import { notFound, redirect } from "next/navigation";
import { ModerationView } from "@/components/moderation-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Moderation log" };
export default async function ModerationPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable)
    redirect("/login?next=/moderation");
  // Members get the ordinary not-found page, so they can't tell it exists.
  if (session.user && !session.user.is_operator) notFound();
  return <ModerationView />;
}
