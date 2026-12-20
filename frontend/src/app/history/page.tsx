import { redirect } from "next/navigation";
import { HistoryView } from "@/components/history-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Your likes and comments" };
export default async function HistoryPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/history");
  return <HistoryView />;
}
