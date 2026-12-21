"use client";
import { apiDate } from "@/lib/api-date";
import { DeleteAccount } from "@/components/delete-account";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ErrorState } from "@/components/feed-view";
import { ThemeChoices } from "./appearance";
import {
  CalendarDays,
  Heart,
  ArrowUpRight,
  LockKeyhole,
  Mail,
  LogOut,
  UsersRound,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { useHydrated } from "@/lib/use-hydrated";
import { VerifyBanner } from "@/components/account-access";
import { useApp } from "@/components/app-shell";
import { ProfilePicture } from "@/components/profile-picture";
import { Button } from "@/components/ui/button";
import { ClientError, clientRequest, errorMessage } from "@/lib/client-api";

export function AccountView() {
  const {
    user,
    writing: data,
    writingError: error,
    unavailable,
    logout,
    loggingOut,
  } = useApp();
  const router = useRouter();
  const hydrated = useHydrated();

  if (!user)
    return unavailable ? (
      <ErrorState
        error={new ClientError(503, "Your account is temporarily unavailable.")}
        retry={() => router.refresh()}
      />
    ) : null;
  return (
    <>
      <header className="feed-header">
        <div>
          <h1>Your account</h1>
          <p>The person behind your posts.</p>
        </div>
      </header>
      {!user.email_verified && <VerifyBanner />}
      <section className="account-content">
        <section>
          <div className="account-identity">
            <ProfilePicture key={user.id} user={user} />
            <h2>{user.username}</h2>
            <p>
              Your photo appears next to your posts. Anyone with its link can
              see it.
            </p>
          </div>
          <div className="account-stats">
            <Link href="/mine">
              <strong>{data ? data.published_total : "—"}</strong>
              <span>Published posts</span>
            </Link>
            <Link href="/drafts">
              <strong>{data ? data.draft_total : "—"}</strong>
              <span>Private drafts</span>
            </Link>
          </div>
          {error && (
            <p className="account-stats-error" role="status">
              Post totals are temporarily unavailable.
            </p>
          )}
        </section>
        <div className="settings">
          <section>
            <h2>Details</h2>
            <dl className="account-details">
              <div>
                <dt>
                  <Mail size={17} />
                  Email
                </dt>
                <dd>
                  {user.email}
                  <span>Only visible to you</span>
                </dd>
              </div>
              <div>
                <dt>
                  <CalendarDays size={17} />
                  Joined
                </dt>
                <dd>
                  {apiDate(user.created_at).toLocaleDateString(
                    hydrated ? undefined : "en-US",
                    {
                      timeZone: hydrated ? undefined : "UTC",
                      year: "numeric",
                      month: "long",
                      day: "numeric",
                    },
                  )}
                </dd>
              </div>
            </dl>
          </section>
          <Privacy key={String(user.is_private)} initial={!!user.is_private} />
          <section>
            <h2>Appearance</h2>
            <p>This browser remembers your choice.</p>
            <ThemeChoices />
          </section>
          <Link className="history-shortcut" href="/history">
            <Heart size={20} />
            <span>
              <strong>Likes and comments</strong>
              <small>Your private history</small>
            </span>
            <ArrowUpRight size={16} />
          </Link>
          <section className="leave">
            <div>
              <h2>Leave Threadnest</h2>
              <p>
                Deleting your account permanently removes all your posts,
                drafts, likes and comments. We’ll ask for your password.
              </p>
            </div>
            <DeleteAccount username={user.username} />
          </section>
          <Button
            variant="ghost"
            aria-label="Sign out of account"
            onClick={logout}
            disabled={loggingOut}
          >
            <LogOut size={17} /> Sign out
          </Button>
        </div>
      </section>
    </>
  );
}

// Public or private (P11). Both stay members-only; private asks you to approve each new follower.
function Privacy({ initial }: { initial: boolean }) {
  const router = useRouter();
  const [isPrivate, setPrivate] = useState(initial);
  const [saving, setSaving] = useState(false);
  async function choose(value: boolean) {
    if (value === isPrivate) return;
    setSaving(true);
    try {
      await clientRequest("/api/account/privacy", {
        method: "PUT",
        body: { private: value },
      });
      setPrivate(value);
      toast.success(
        value
          ? "Your account is private. New followers need your approval."
          : "Your account is public. Waiting requests were approved.",
      );
      router.refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  }
  return (
    <section>
      <h2>Who can see your posts</h2>
      <p>
        Only signed-in members, either way. People who already follow you keep
        following you.
      </p>
      <div className="themes privacy">
        {(
          [
            [false, "All members", UsersRound],
            [true, "Followers you approve", LockKeyhole],
          ] as const
        ).map(([value, label, Icon]) => (
          <button
            key={label}
            aria-pressed={isPrivate === value}
            disabled={saving}
            onClick={() => choose(value)}
          >
            <Icon size={19} />
            {label}
          </button>
        ))}
      </div>
    </section>
  );
}
