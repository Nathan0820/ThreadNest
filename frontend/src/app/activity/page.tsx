import { redirect } from "next/navigation";
import { ActivityView } from "@/components/activity-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Activity" };
export default async function ActivityPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/activity");
  return <ActivityView />;
}
