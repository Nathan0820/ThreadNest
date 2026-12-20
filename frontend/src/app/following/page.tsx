import { redirect } from "next/navigation";
import { FeedView } from "@/components/feed-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Following" };
export default async function FollowingPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/following");
  return <FeedView scope="following" />;
}
