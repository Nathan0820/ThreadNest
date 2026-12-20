import { getSession } from "@/lib/server/api";
import { notFound, redirect } from "next/navigation";
import { ConnectionsView } from "@/components/connections-view";
type Params = Promise<{ username: string; list: string }>;
export async function generateMetadata({ params }: { params: Params }) {
  const { username, list } = await params;
  return { title: `${username} · ${list}` };
}
export default async function ConnectionsPage({ params }: { params: Params }) {
  const { username, list } = await params;
  if (
    !/^[A-Za-z0-9_]{3,30}$/.test(username) ||
    (list !== "followers" && list !== "following")
  )
    notFound();
  const session = await getSession();
  if (!session.user && !session.unavailable)
    redirect(`/login?next=/people/${username}/${list}`);
  return (
    <ConnectionsView
      key={username + list}
      username={username.toLowerCase()}
      list={list}
    />
  );
}
