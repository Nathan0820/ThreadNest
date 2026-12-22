"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  Bell,
  EyeOff,
  FilePenLine,
  House,
  LogOut,
  Plus,
  SquarePen,
  UserRound,
  UsersRound,
  LockKeyhole,
  CircleAlert,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";
import { clearCache, unreadKey } from "@/lib/feeds";
import { Appearance } from "@/components/appearance";
import { Landing, prompts } from "@/components/landing";
import { Brand } from "@/components/brand";

import { UserAvatar } from "@/components/user-avatar";
import { FollowingRail } from "@/components/following-rail";
import { ComposerDialog, forgetComposer } from "@/components/composer-dialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { clientRequest, errorMessage } from "@/lib/client-api";
import type { Post, Session, OwnerPostPage } from "@/lib/types";
import { cn } from "@/lib/utils";

type AppContextValue = Session & {
  writing?: OwnerPostPage;
  writingError?: boolean;
  compose: (post?: Post, prompt?: string) => void;
  logout: () => Promise<void>;
  loggingOut: boolean;
};
const AppContext = createContext<AppContextValue>({
  user: null,
  unavailable: false,
  compose: () => {},
  logout: async () => {},
  loggingOut: false,
});
export function useApp() {
  return useContext(AppContext);
}
const links = [
  { href: "/", label: "Home", icon: House },
  { href: "/activity", label: "Activity", icon: Bell },
  { href: "/mine", label: "Your posts", icon: SquarePen },
  { href: "/drafts", label: "Drafts", icon: FilePenLine },
  { href: "/account", label: "Account", icon: UserRound },
];
// Desktop only: operators review from a larger screen.
const operatorLink = {
  href: "/moderation",
  label: "Moderation",
  icon: ShieldCheck,
};
// Phones swap Drafts for Activity; drafts stay one tab away on Your posts.
const mobileLinks = links.filter(({ href }) => href !== "/drafts");

export function AppShell({
  session,
  promptDay,
  children,
}: {
  session: Session;
  promptDay: number;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [composer, setComposer] = useState<{
    post?: Post;
    prompt?: string;
  } | null>(null);
  const [joinOpen, setJoinOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const previousFocus = useRef<HTMLElement | null>(null);
  const { data: writing, error: writingError } = useSWR<OwnerPostPage>(
    session.user ? "/api/posts/mine?published=false&limit=2" : null,
    clientRequest,
    { shouldRetryOnError: false },
  );
  // Refreshed on focus (SWR's default) and every minute; sign-out clears it with the rest of the cache.
  const { data: unread } = useSWR<{ count: number }>(
    session.user ? unreadKey : null,
    clientRequest,
    { refreshInterval: 60_000, shouldRetryOnError: false },
  );
  const unreadCount = unread?.count ?? 0;
  const linkLabel = (href: string, label: string) =>
    href === "/activity" && unreadCount
      ? `${label}, ${unreadCount} unread`
      : label;
  const unreadPill = (href: string) =>
    href === "/activity" && unreadCount > 0 ? (
      <span className="unread-pill" aria-hidden="true">
        {unreadCount > 99 ? "99+" : unreadCount}
      </span>
    ) : null;
  function compose(post?: Post, prompt?: string) {
    previousFocus.current = document.activeElement as HTMLElement;
    if (session.unavailable) {
      toast.error("We can’t verify your session right now. Please refresh.");
      return;
    }
    if (!session.user) {
      setJoinOpen(true);
      return;
    }
    setComposer({ post, prompt });
  }
  async function logout() {
    setLoggingOut(true);
    try {
      await clientRequest("/api/auth/logout", { method: "POST" });
      forgetComposer();
      await clearCache(mutate);
      router.replace("/");
      router.refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setLoggingOut(false);
    }
  }
  // The Following tab is part of Home.
  const current = (href: string) =>
    pathname === href || (href === "/" && pathname === "/following");
  const authPage = [
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
  ].includes(pathname);
  useEffect(() => {
    if (!session.user || authPage) return;
    function shortcut(event: KeyboardEvent) {
      if (
        event.key !== "n" ||
        event.ctrlKey ||
        event.altKey ||
        event.metaKey ||
        event.defaultPrevented ||
        event.repeat ||
        document.querySelector(
          '[role="dialog"],[role="alertdialog"],[role="menu"],[role="listbox"]',
        ) ||
        (event.target instanceof HTMLElement &&
          event.target.closest("input,textarea,select,[contenteditable]"))
      )
        return;
      event.preventDefault();
      previousFocus.current = document.activeElement as HTMLElement;
      setComposer({});
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [session.user, authPage]);
  const dailyPrompt = prompts[promptDay % prompts.length];
  const welcome = pathname === "/" && !session.user && !session.unavailable;
  return (
    <AppContext.Provider
      value={{
        ...session,
        writing,
        writingError: !!writingError,
        compose,
        logout,
        loggingOut,
      }}
    >
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      {welcome ? (
        <Landing />
      ) : authPage ? (
        <main id="main-content" className="auth-panel">
          <div className="auth-art" aria-hidden="true">
            Little thoughts.
            <br />
            <em>Big connections.</em>
            <svg viewBox="0 0 600 360" preserveAspectRatio="none">
              <path
                fill="var(--far)"
                d="M0 90C90 35 165 75 250 28S450 52 600 12V360H0Z"
              />
              <path
                fill="var(--mid)"
                d="M0 150C120 105 180 150 290 100S480 130 600 88V360H0Z"
              />
              <path
                fill="var(--near)"
                d="M0 200C100 165 205 205 320 170S500 184 600 160V360H0Z"
              />
              <path fill="var(--forest)" d="M0 236Q300 246 600 233V360H0Z" />
              <path fill="var(--water)" d="M0 258Q300 265 600 250V360H0Z" />
              <path
                fill="var(--shore)"
                d="M0 305C160 284 360 320 600 298V360H0Z"
              />
            </svg>
          </div>
          {children}
        </main>
      ) : (
        <>
          <div
            className={cn(
              "app-grid",
              pathname === "/account" && "account-grid",
              /^\/people\/[^/]+$/.test(pathname) && "profile-grid",
            )}
          >
            <aside className="desktop-rail" aria-label="Main navigation">
              <Link
                href="/"
                className="brand-link"
                aria-label="Threadnest home"
              >
                <Brand />
              </Link>
              <nav className="desktop-navigation">
                {(session.user?.is_operator
                  ? [...links, operatorLink]
                  : links
                ).map(({ href, label, icon: Icon }) => (
                  <Link
                    key={href}
                    aria-label={linkLabel(href, label)}
                    href={href}
                    className={cn(
                      "nav-link",
                      current(href) && "nav-link-active",
                    )}
                    aria-current={current(href) ? "page" : undefined}
                  >
                    <Icon aria-hidden="true" size={19} strokeWidth={1.8} />
                    <span>{label}</span>
                    <span className="nav-total">
                      {href === "/mine"
                        ? writing?.published_total
                        : href === "/drafts"
                          ? writing?.draft_total
                          : unreadPill(href)}
                    </span>
                  </Link>
                ))}
              </nav>
              <Button
                className="rail-compose"
                aria-label="New post"
                onClick={() => compose()}
                aria-keyshortcuts={session.user ? "n" : undefined}
              >
                <Plus size={18} aria-hidden="true" />
                <span>New post</span>
                {session.user && (
                  <kbd className="rail-kbd" aria-hidden="true">
                    N
                  </kbd>
                )}
              </Button>
              <div className="rail-bottom">
                {session.user ? (
                  <div className="rail-user">
                    <UserAvatar
                      name={session.user.username}
                      pictureId={session.user.picture_id}
                    />
                    <Link href="/account" className="rail-user-name">
                      <strong>{session.user.username}</strong>
                      <span>Your account</span>
                    </Link>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label="Sign out"
                      onClick={logout}
                      disabled={loggingOut}
                    >
                      <LogOut size={17} />
                    </Button>
                  </div>
                ) : (
                  <Button asChild variant="outline" className="rail-login">
                    <Link href="/login">Sign in</Link>
                  </Button>
                )}
                <Appearance />
              </div>
            </aside>
            <div className="center-column">
              <header className="mobile-header">
                <Link href="/" aria-label="Threadnest home">
                  <Brand />
                </Link>
                <Appearance />
                {session.user ? (
                  <Link href="/account" aria-label="Your account">
                    <UserAvatar
                      name={session.user.username}
                      pictureId={session.user.picture_id}
                    />
                  </Link>
                ) : (
                  <Button asChild variant="outline" size="sm">
                    <Link href="/login">Sign in</Link>
                  </Button>
                )}
              </header>
              {session.unavailable && (
                <div className="connection-banner" role="status">
                  <CircleAlert size={16} />
                  <span>We’re having trouble connecting.</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => router.refresh()}
                  >
                    <RefreshCw size={14} />
                    Retry
                  </Button>
                </div>
              )}
              <main id="main-content" className="main-panel">
                {children}
              </main>
              <footer className="page-footer">
                <span>Little thoughts. Real conversations.</span>
                <button onClick={() => setAboutOpen(true)}>About</button>
              </footer>
            </div>
            {session.user && pathname === "/" && (
              <aside className="right-rail">
                {!!writing?.items.length && (
                  <section>
                    <h2>Pick up where you left off</h2>
                    <p>
                      <LockKeyhole size={13} /> {writing.draft_total} private{" "}
                      {writing.draft_total === 1 ? "draft" : "drafts"}
                    </p>
                    {writing.items.map((post) => (
                      <button
                        className="resume"
                        key={post.id}
                        onClick={() => compose(post)}
                      >
                        {post.title}
                      </button>
                    ))}
                  </section>
                )}
                <section className="daily">
                  <h2>Today’s prompt</h2>
                  <blockquote>{dailyPrompt}</blockquote>
                  <Button
                    variant="outline"
                    onClick={() => compose(undefined, dailyPrompt)}
                  >
                    Write about it
                  </Button>
                </section>
              </aside>
            )}
            {session.user && pathname === "/following" && (
              <aside className="right-rail">
                <FollowingRail username={session.user.username} />
              </aside>
            )}
            {session.user && /^\/people\/[^/]+$/.test(pathname) && (
              <aside className="right-rail">
                <section className="members-see">
                  <h2>What members see</h2>
                  <p>
                    <UsersRound size={15} /> Username, published posts, and who
                    follows whom.
                  </p>
                  <p>
                    <LockKeyhole size={15} /> Never an email address, and never
                    drafts.
                  </p>
                  <p>
                    <LockKeyhole size={15} /> On a private account, posts and
                    lists are for approved followers only.
                  </p>
                </section>
              </aside>
            )}
            {session.user && pathname === "/moderation" && (
              <aside className="right-rail">
                <section className="members-see">
                  <h2>When you hide a post</h2>
                  <p>
                    <EyeOff size={15} /> It leaves every feed, profile, count
                    and Activity list. Its author still sees it, marked hidden.
                  </p>
                  <p>
                    <ShieldCheck size={15} /> Your decision is logged with your
                    name, the time and your reason.
                  </p>
                </section>
              </aside>
            )}
            {session.user && pathname === "/activity" && (
              <aside className="right-rail">
                <section className="members-see">
                  <h2>What shows up here</h2>
                  <p>
                    <Bell size={15} /> New followers, follow requests, and likes
                    and comments on your posts.
                  </p>
                  <p>
                    <EyeOff size={15} /> Not your own actions. Anything undone,
                    deleted or moved to drafts disappears.
                  </p>
                </section>
              </aside>
            )}
            {(pathname === "/mine" || pathname === "/drafts") && (
              <aside className="right-rail">
                <section>
                  <h2>Your writing</h2>
                  <div className="writing-counts">
                    <Link href="/mine">
                      <strong>{writing?.published_total ?? "—"}</strong>Shared
                      with{" "}
                      {session.user?.is_private ? "your followers" : "members"}
                    </Link>
                    <Link href="/drafts">
                      <strong>{writing?.draft_total ?? "—"}</strong>Private
                      drafts
                    </Link>
                  </div>
                  <p>
                    Changed your mind about a post? Open its menu and choose
                    Move to drafts. You can publish it again anytime.
                  </p>
                </section>
              </aside>
            )}
          </div>
          <nav className="mobile-navigation" aria-label="Mobile navigation">
            {mobileLinks.slice(0, 2).map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                aria-label={linkLabel(href, label)}
                aria-current={current(href) ? "page" : undefined}
                className={cn(current(href) && "active")}
              >
                <Icon size={21} />
                {unreadPill(href)}
                {label === "Your posts" ? "Posts" : label}
              </Link>
            ))}
            <button
              className="mobile-create"
              aria-label="New post"
              onClick={() => compose()}
            >
              <Plus size={23} />
            </button>
            {mobileLinks.slice(2).map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                aria-label={linkLabel(href, label)}
                aria-current={current(href) ? "page" : undefined}
                className={cn(current(href) && "active")}
              >
                <Icon size={21} />
                {unreadPill(href)}
                {label === "Your posts" ? "Posts" : label}
              </Link>
            ))}
          </nav>
        </>
      )}
      {composer && (
        <ComposerDialog
          initialPost={composer.post}
          prompt={composer.prompt}
          onClose={() => {
            setComposer(null);
            previousFocus.current?.focus();
          }}
        />
      )}
      <Dialog open={joinOpen} onOpenChange={setJoinOpen}>
        <DialogContent className="join-dialog">
          <DialogHeader>
            <Brand compact />
            <DialogTitle>A thought can start something.</DialogTitle>
            <DialogDescription>
              Join Threadnest to share your own posts, keep private drafts, and
              make this space yours.
            </DialogDescription>
          </DialogHeader>
          <Button asChild size="lg">
            <Link href="/register">Create an account</Link>
          </Button>
          <Button asChild variant="outline" size="lg">
            <Link href="/login">I already have an account</Link>
          </Button>
        </DialogContent>
      </Dialog>
      <Dialog open={aboutOpen} onOpenChange={setAboutOpen}>
        <DialogContent>
          <DialogHeader>
            <Brand />
            <DialogTitle>A little more human.</DialogTitle>
            <DialogDescription>
              Threadnest is a place for short posts and real conversations.
            </DialogDescription>
          </DialogHeader>
          <p className="text-sm leading-7 text-muted-foreground">
            Only signed-in members can read published posts, or only followers
            you approve if your account is private. Drafts are private to their
            author. You’re always in control of editing or deleting your own
            posts.
          </p>
        </DialogContent>
      </Dialog>
    </AppContext.Provider>
  );
}
