import { getSession } from "@/lib/server/api";
import { notFound, redirect } from "next/navigation";
import { ProfileView } from "@/components/profile-view";
export async function generateMetadata({
  params,
}: {
  params: Promise<{ username: string }>;
}) {
  return { title: (await params).username };
}
export default async function ProfilePage({
  params,
}: {
  params: Promise<{ username: string }>;
}) {
  const { username } = await params;
  if (!/^[A-Za-z0-9_]{3,30}$/.test(username)) notFound();
  const session = await getSession();
  if (!session.user && !session.unavailable)
    redirect("/login?next=/people/" + username);
  return <ProfileView key={username} username={username.toLowerCase()} />;
}
