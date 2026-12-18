import { redirect } from "next/navigation";
import { FeedView } from "@/components/feed-view";
import { getSession } from "@/lib/server/api";
export const metadata = { title: "Your posts" };
export default async function MyPostsPage() {
  const session = await getSession();
  if (!session.user && !session.unavailable) redirect("/login?next=/mine");
  return <FeedView scope="mine" />;
}
