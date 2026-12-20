"use client";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { toast } from "sonner";
import { Check, Loader2, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { refreshPeople } from "@/lib/feeds";
import type { Profile } from "@/lib/types";

// Follow, Follow back or Following. Clicking Following unfollows; both are easy to undo.
export function FollowButton({
  username,
  following,
  followsMe,
}: {
  username: string;
  following: boolean;
  followsMe: boolean;
}) {
  const { mutate } = useSWRConfig();
  const [pending, setPending] = useState(false);
  async function toggle() {
    setPending(true);
    try {
      const profile = await clientRequest<Profile>(
        `/api/people/${username}/follow`,
        { method: following ? "DELETE" : "PUT" },
      );
      await mutate(`/api/people/${username}`, profile, { revalidate: false });
      await refreshPeople(mutate);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setPending(false);
    }
  }
  const label = following ? "Following" : followsMe ? "Follow back" : "Follow";
  return (
    <Button
      variant={following ? "outline" : "default"}
      className="follow-button"
      aria-pressed={following}
      disabled={pending}
      onClick={toggle}
    >
      {pending ? (
        <Loader2 className="animate-spin" size={15} />
      ) : following ? (
        <Check size={15} />
      ) : (
        <UserPlus size={15} />
      )}
      {label}
      <span className="sr-only"> {username}</span>
    </Button>
  );
}
