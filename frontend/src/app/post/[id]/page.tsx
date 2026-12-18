import { notFound } from "next/navigation";
import { PostDetail } from "@/components/feed-view";
export const metadata = { title: "Post" };
export default async function PostPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!/^[1-9]\d*$/.test(id) || Number(id) > 2147483647) notFound();
  return <PostDetail key={id} id={id} />;
}
