"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  FilePenLine,
  House,
  LogOut,
  Plus,
  SquarePen,
  UserRound,
  ArrowUpRight,
  CircleAlert,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import { useSWRConfig } from "swr";
import { clearCache } from "@/lib/feeds";
import { Appearance } from "@/components/appearance";
import { Landing } from "@/components/landing";
import { Brand } from "@/components/brand";
import { Landscape } from "@/components/landscape";
import { UserAvatar } from "@/components/user-avatar";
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
import type { Post, Session } from "@/lib/types";
import { cn } from "@/lib/utils";

type AppContextValue = Session & {
  compose: (post?: Post) => void;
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
  { href: "/mine", label: "Your posts", icon: SquarePen },
  { href: "/drafts", label: "Drafts", icon: FilePenLine },
  { href: "/account", label: "Account", icon: UserRound },
];

export function AppShell({
  session,
  children,
}: {
  session: Session;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [composer, setComposer] = useState<{ post?: Post } | null>(null);
  const [joinOpen, setJoinOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const previousFocus = useRef<HTMLElement | null>(null);
  function compose(post?: Post) {
    previousFocus.current = document.activeElement as HTMLElement;
    if (session.unavailable) {
      toast.error("We can’t verify your session right now. Please refresh.");
      return;
    }
    if (!session.user) {
      setJoinOpen(true);
      return;
    }
    setComposer({ post });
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
  // "n" opens a new post, unless the person is typing or a dialog is open.
  const signedIn = !!session.user;
  useEffect(() => {
    if (!signedIn) return;
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (
        event.key !== "n" ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey ||
        event.repeat ||
        target.closest(
          'input, textarea, select, [contenteditable]:not([contenteditable="false"])',
        ) ||
        document.querySelector(
          '[role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"]',
        )
      )
        return;
      event.preventDefault();
      previousFocus.current = target;
      setComposer({});
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [signedIn]);
  const authPage = pathname === "/login" || pathname === "/register";
  const welcome = pathname === "/" && !session.user && !session.unavailable;
  return (
    <AppContext.Provider value={{ ...session, compose, logout, loggingOut }}>
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      {welcome ? (
        <Landing />
      ) : (
        <>
          <div className="app-grid">
            <aside className="desktop-rail" aria-label="Main navigation">
              <Link
                href="/"
                className="brand-link"
                aria-label="Threadnest home"
              >
                <Brand />
              </Link>
              <nav className="desktop-navigation">
                {links.map(({ href, label, icon: Icon }) => (
                  <Link
                    key={href}
                    href={href}
                    className={cn(
                      "nav-link",
                      pathname === href && "nav-link-active",
                    )}
                    aria-current={pathname === href ? "page" : undefined}
                  >
                    <Icon
                      aria-hidden="true"
                      size={22}
                      strokeWidth={pathname === href ? 2.2 : 1.7}
                    />
                    <span>{label}</span>
                  </Link>
                ))}
              </nav>
              <Button
                className="rail-compose"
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
                <Appearance />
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
                <div className="rail-footnote">
                  <button onClick={() => setAboutOpen(true)}>
                    About Threadnest
                  </button>
                  <span>A little more human.</span>
                </div>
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
              <main
                id="main-content"
                className={cn("main-panel", authPage && "auth-panel")}
              >
                {children}
              </main>
              <footer className="page-footer">
                <span>Little thoughts. Real conversations.</span>
                <button onClick={() => setAboutOpen(true)}>About</button>
              </footer>
            </div>
            <aside className="right-rail" aria-label="About your space">
              {session.user ? (
                <>
                  <div className="sidebar-note">
                    <div className="sidebar-vista" aria-hidden="true">
                      <Landscape />
                    </div>
                    <h2>
                      Good to have
                      <br />
                      <em>you here.</em>
                    </h2>
                    <p>
                      Share something on your mind.
                      <br />
                      It doesn’t have to be a big thing.
                    </p>
                    <Button
                      variant="outline"
                      onClick={() => compose()}
                      className="w-full"
                    >
                      Write a post
                      <ArrowUpRight size={15} />
                    </Button>
                  </div>
                  <div className="quiet-tip">
                    <FilePenLine size={17} />
                    <p>
                      Not quite ready to share?
                      <br />
                      <Link href="/drafts">Your drafts</Link> stay just yours.
                    </p>
                  </div>
                </>
              ) : (
                <div className="sidebar-note">
                  <div className="sidebar-vista" aria-hidden="true">
                    <Landscape />
                  </div>
                  <h2>
                    Your next thought
                    <br />
                    <em>belongs here.</em>
                  </h2>
                  <p>
                    A fresh perspective. A passing thought. A conversation worth
                    having.
                  </p>
                  <Button asChild className="w-full">
                    <Link href="/register">
                      Join Threadnest
                      <ArrowUpRight size={15} />
                    </Link>
                  </Button>
                  <p className="sidebar-signin">
                    Already here? <Link href="/login">Sign in</Link>
                  </p>
                </div>
              )}
              <div className="sidebar-wordmark">
                Less noise.
                <br />
                <span>More conversation.</span>
              </div>
            </aside>
          </div>
          <nav className="mobile-navigation" aria-label="Mobile navigation">
            {links.slice(0, 2).map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                aria-label={label}
                aria-current={pathname === href ? "page" : undefined}
                className={cn(pathname === href && "active")}
              >
                <Icon size={23} />
              </Link>
            ))}
            <button
              className="mobile-create"
              aria-label="New post"
              onClick={() => compose()}
            >
              <Plus size={23} />
            </button>
            {links.slice(2).map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                aria-label={label}
                aria-current={pathname === href ? "page" : undefined}
                className={cn(pathname === href && "active")}
              >
                <Icon size={23} />
              </Link>
            ))}
          </nav>
        </>
      )}
      {composer && (
        <ComposerDialog
          initialPost={composer.post}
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
            Only signed-in members can read published posts. Drafts are private
            to their author. You’re always in control of editing or deleting
            your own posts.
          </p>
        </DialogContent>
      </Dialog>
    </AppContext.Provider>
  );
}
