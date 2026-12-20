"use client";
import { DeleteAccount } from "@/components/delete-account";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ErrorState } from "@/components/feed-view";
import useSWR from "swr";
import {
  ArrowUpRight,
  CalendarDays,
  FilePenLine,
  Heart,
  LockKeyhole,
  Mail,
  LogOut,
  SquarePen,
} from "lucide-react";
import { useApp } from "@/components/app-shell";
import { ProfilePicture } from "@/components/profile-picture";
import { Button } from "@/components/ui/button";
import { ClientError, clientRequest } from "@/lib/client-api";
import type { OwnerPostPage } from "@/lib/types";
export function AccountView() {
  const { user, compose, unavailable, logout, loggingOut } = useApp();
  const router = useRouter();
  const { data, error } = useSWR<OwnerPostPage>(
    user ? "/api/posts/mine?limit=1" : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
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
        <Button
          variant="ghost"
          size="icon"
          aria-label="Sign out of account"
          onClick={logout}
          disabled={loggingOut}
        >
          <LogOut size={19} />
        </Button>
      </header>
      <section className="account-content">
        <div className="account-identity">
          <ProfilePicture key={user.id} user={user} />
          <h2>{user.username}</h2>
          <p>@{user.username}</p>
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
              {new Date(user.created_at).toLocaleDateString(undefined, {
                year: "numeric",
                month: "long",
                day: "numeric",
              })}
            </dd>
          </div>
        </dl>
        <div className="account-shortcuts">
          <Link href="/mine">
            <SquarePen size={20} />
            <div>
              <strong>Your posts</strong>
              <span>Revisit what you’ve shared.</span>
            </div>
            <ArrowUpRight size={16} />
          </Link>
          <Link href="/drafts">
            <FilePenLine size={20} />
            <div>
              <strong>Private drafts</strong>
              <span>Good thoughts take their time.</span>
            </div>
            <ArrowUpRight size={16} />
          </Link>
          <Link href="/history">
            <Heart size={20} />
            <div>
              <strong>Likes and comments</strong>
              <span>Your private history.</span>
            </div>
            <ArrowUpRight size={16} />
          </Link>
        </div>
        <div className="account-note">
          <LockKeyhole size={17} />
          <p>
            You can edit or delete your own posts at any time. Drafts stay
            private until you publish them.
          </p>
        </div>
        <Button className="w-full" onClick={() => compose()}>
          Write something new
          <ArrowUpRight size={16} />
        </Button>
        <DeleteAccount username={user.username} />
      </section>
    </>
  );
}
