"use client";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { toast } from "sonner";
import { Check, Clock, Loader2, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { refreshPeople } from "@/lib/feeds";
import type { Profile } from "@/lib/types";

// Follow, Follow back, Requested (a private account hasn't approved yet) or Following.
// Clicking Following unfollows and clicking Requested cancels; both are easy to undo.
export function FollowButton({
  username,
  following,
  followsMe,
  requested = false,
}: {
  username: string;
  following: boolean;
  followsMe: boolean;
  requested?: boolean;
}) {
  const { mutate } = useSWRConfig();
  const [pending, setPending] = useState(false);
  // Lists don't carry request state, so keep the last answer until the props themselves change.
  // Then drop it for good: a declined request brings back the props from before the click.
  const [latest, setLatest] = useState<Profile | null>(null);
  const basis = `${following}|${requested}`;
  const [seen, setSeen] = useState(basis);
  if (seen !== basis) {
    setSeen(basis);
    setLatest(null);
  }
  const isFollowing = latest ? latest.followed_by_me : following;
  const isRequested = latest ? latest.requested_by_me : requested;
  async function toggle() {
    setPending(true);
    try {
      const profile = await clientRequest<Profile>(
        `/api/people/${username}/follow`,
        { method: isFollowing || isRequested ? "DELETE" : "PUT" },
      );
      setLatest(profile);
      if (profile.requested_by_me)
        toast.success(
          `Request sent. You’ll see ${username}’s posts once they approve it.`,
        );
      await mutate(`/api/people/${username}`, profile, { revalidate: false });
      await refreshPeople(mutate);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setPending(false);
    }
  }
  const label = isFollowing
    ? "Following"
    : isRequested
      ? "Requested"
      : followsMe
        ? "Follow back"
        : "Follow";
  return (
    <Button
      variant={isFollowing || isRequested ? "outline" : "default"}
      className="follow-button"
      aria-pressed={isFollowing || isRequested}
      disabled={pending}
      onClick={toggle}
    >
      {pending ? (
        <Loader2 className="animate-spin" size={15} />
      ) : isFollowing ? (
        <Check size={15} />
      ) : isRequested ? (
        <Clock size={15} />
      ) : (
        <UserPlus size={15} />
      )}
      {label}
      <span className="sr-only"> {username}</span>
    </Button>
  );
}
