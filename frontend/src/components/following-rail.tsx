"use client";
import Link from "next/link";
import useSWR from "swr";
import { UserAvatar } from "@/components/user-avatar";
import { clientRequest } from "@/lib/client-api";
import type { ConnectionPage, Profile } from "@/lib/types";

// "You follow N people" beside the Following feed: the newest five, then a link to the rest.
export function FollowingRail({ username }: { username: string }) {
  const { data: me } = useSWR<Profile>(
    `/api/people/${username}`,
    clientRequest,
  );
  const { data: people } = useSWR<ConnectionPage>(
    `/api/people/${username}/following?limit=5`,
    clientRequest,
  );
  if (!me?.following_count || !people) return null;
  const count = me.following_count;
  return (
    <section className="following-rail">
      <h2>You follow {count === 1 ? "1 person" : `${count} people`}</h2>
      <ul>
        {people.items.map((person) => (
          <li key={person.username}>
            <UserAvatar name={person.username} pictureId={person.picture_id} />
            <Link href={`/people/${person.username}`}>{person.username}</Link>
            {person.follows_me && <small>Follows you</small>}
          </li>
        ))}
      </ul>
      <Link href={`/people/${username}/following`} className="following-all">
        See everyone you follow
      </Link>
    </section>
  );
}
