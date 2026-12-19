import { redirect } from "next/navigation";
import { FeedView } from "@/components/feed-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Your drafts" };
export default async function DraftsPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/drafts");
  return <FeedView scope="drafts" />;
}
