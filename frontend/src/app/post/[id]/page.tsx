import { getSession } from "@/lib/server/api";
import { notFound, redirect } from "next/navigation";
import { PostDetail } from "@/components/feed-view";
export const metadata = { title: "Post" };
export default async function PostPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!/^[1-9]\d*$/.test(id) || Number(id) > 2147483647) notFound();
  const session = await getSession();
  if (!session.user && !session.unavailable)
    redirect("/login?next=/post/" + id);
  return <PostDetail key={id} id={id} />;
}
