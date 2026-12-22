"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { Clock, KeyRound, Loader2, Mail } from "lucide-react";
import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ClientError, clientRequest, errorMessage } from "@/lib/client-api";
import { clearCache } from "@/lib/feeds";
import { recoverySchema, resetSchema } from "@/lib/validation";

const RESEND_SECONDS = 60;

function useCountdown() {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (left <= 0) return;
    const timer = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);
  return [left, () => setLeft(RESEND_SECONDS)] as const;
}
const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

// The emailed token sits in the fragment; read it once, then drop it from the address bar and history.
// A repeat run (dev StrictMode) finds the fragment gone, so it keeps the token already read.
function useLinkToken() {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const value = new URLSearchParams(window.location.hash.slice(1)).get(
      "token",
    );
    if (value) window.history.replaceState(null, "", window.location.pathname);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the fragment exists only in the browser, after hydration
    setToken((previous) => value ?? previous ?? null);
  }, []);
  return token;
}

function Shell({
  title,
  lead,
  children,
}: {
  title: string;
  lead: string;
  children: React.ReactNode;
}) {
  return (
    <section className="auth-content">
      <Link href="/" className="auth-mark" aria-label="Threadnest home">
        <Brand />
      </Link>
      <div className="auth-heading">
        <h1>{title}</h1>
        <p>{lead}</p>
      </div>
      {children}
    </section>
  );
}

function ExpiredLink({ signedIn = false }: { signedIn?: boolean }) {
  return (
    <Shell
      title="This link has expired."
      lead="Links work once and only for a short time. Ask for a new one and use the newest email."
    >
      <p className="auth-switch">
        <Link href={signedIn ? "/account" : "/forgot-password"}>
          {signedIn ? "Send a new link from Your account" : "Send a new link"}
        </Link>
      </p>
    </Shell>
  );
}

export function ForgotPassword() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [left, startCountdown] = useCountdown();
  async function send(email: string) {
    setError(null);
    const result = recoverySchema.safeParse({ email });
    if (!result.success) return setError(result.error.issues[0].message);
    setBusy(true);
    try {
      await clientRequest("/api/auth/forgot-password", {
        method: "POST",
        body: result.data,
      });
      setSentTo(result.data.email);
      startCountdown();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }
  const alert = error && (
    <div className="form-error" role="alert">
      {error}
    </div>
  );
  if (sentTo !== null)
    return (
      <Shell
        title="Check your email"
        lead="If that email belongs to an account, a link is on its way. It works once, for 30 minutes."
      >
        <div className="auth-form">
          <p className="auth-notice access-notice" role="status">
            <Mail size={16} aria-hidden="true" />
            Nothing there? Check spam, or send another link when the timer runs
            out.
          </p>
          {alert}
          <Button
            type="button"
            variant="outline"
            className="auth-submit"
            size="lg"
            disabled={busy || left > 0}
            onClick={() => send(sentTo)}
          >
            {left > 0 ? (
              <>
                <Clock size={16} aria-hidden="true" />
                Send again in {clock(left)}
              </>
            ) : (
              "Send again"
            )}
          </Button>
        </div>
        <p className="auth-switch">
          <button
            type="button"
            className="link-button"
            onClick={() => {
              setSentTo(null);
              setError(null);
            }}
          >
            Use a different email
          </button>
        </p>
      </Shell>
    );
  return (
    <Shell
      title="Forgot your password?"
      lead="Enter the email you signed up with and we’ll send a link to choose a new one."
    >
      <form
        className="auth-form"
        onSubmit={(event) => {
          event.preventDefault();
          send(String(new FormData(event.currentTarget).get("email") || ""));
        }}
      >
        <div className="field-group">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            maxLength={254}
            required
            disabled={busy}
          />
        </div>
        {alert}
        <Button type="submit" className="auth-submit" size="lg" disabled={busy}>
          {busy && <Loader2 className="animate-spin" size={17} />}
          Send reset link
        </Button>
      </form>
      <p className="auth-switch">
        <Link href="/login">Back to sign in</Link>
      </p>
    </Shell>
  );
}

export function ResetPassword() {
  const token = useLinkToken();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [busy, setBusy] = useState(false);
  if (token === undefined) return null;
  if (!token || expired) return <ExpiredLink />;
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") || "");
    if (password !== String(form.get("confirm") || ""))
      return setError("The two passwords don’t match.");
    const result = resetSchema.safeParse({ token, password });
    if (!result.success) return setError(result.error.issues[0].message);
    setBusy(true);
    try {
      const response = await clientRequest<{ requiresLogin?: boolean }>(
        "/api/auth/reset-password",
        { method: "POST", body: result.data },
      );
      await clearCache(mutate);
      router.replace(response.requiresLogin ? "/login?reset=1" : "/");
      router.refresh();
    } catch (failure) {
      if (failure instanceof ClientError && failure.status === 400)
        setExpired(true);
      else setError(errorMessage(failure));
      setBusy(false);
    }
  }
  return (
    <Shell
      title="Choose a new password"
      lead="Pick something you haven’t used here before."
    >
      <form className="auth-form" onSubmit={submit}>
        <div className="field-group">
          <Label htmlFor="password">New password</Label>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
            required
            disabled={busy}
            aria-describedby="password-hint"
          />
          <p className="field-hint" id="password-hint">
            At least 12 characters
          </p>
        </div>
        <div className="field-group">
          <Label htmlFor="confirm">Type it again</Label>
          <Input
            id="confirm"
            name="confirm"
            type="password"
            autoComplete="new-password"
            maxLength={128}
            required
            disabled={busy}
          />
        </div>
        <p className="field-hint access-note">
          <KeyRound size={15} aria-hidden="true" />
          Saving signs you out on every other device.
        </p>
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <Button type="submit" className="auth-submit" size="lg" disabled={busy}>
          {busy && <Loader2 className="animate-spin" size={17} />}
          Save and sign in
        </Button>
      </form>
    </Shell>
  );
}

export function VerifyEmail({ signedIn }: { signedIn: boolean }) {
  const token = useLinkToken();
  const router = useRouter();
  const [result, setResult] = useState<"working" | "done" | "failed">(
    "working",
  );
  const state = token === null ? "failed" : result;
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);
  const verify = useCallback(() => {
    clientRequest("/api/auth/verify-email", {
      method: "POST",
      body: { token },
    })
      .then(() => {
        setResult("done");
        router.refresh();
      })
      .catch((failure) => {
        if (!(failure instanceof ClientError && failure.status === 400))
          setError(errorMessage(failure));
        setResult("failed");
      });
  }, [token, router]);
  useEffect(() => {
    // A ref, not state: a dev-mode double effect must not spend the single-use link twice.
    if (!token || sent.current) return;
    sent.current = true;
    verify();
  }, [token, verify]);
  if (state === "failed" && !error) return <ExpiredLink signedIn={signedIn} />;
  return (
    <Shell
      title={
        state === "done"
          ? "Your email is verified."
          : error
            ? "That didn’t go through."
            : "Verifying your email…"
      }
      lead={
        state === "done"
          ? "If you ever forget your password, we can send you a link to get back in."
          : error
            ? "Your link should still work. Give it another go."
            : "This takes a moment."
      }
    >
      {error && (
        <div className="auth-form">
          <div className="form-error" role="alert">
            {error}
          </div>
          <Button
            type="button"
            className="auth-submit"
            size="lg"
            onClick={() => {
              setError(null);
              setResult("working");
              verify();
            }}
          >
            Try again
          </Button>
        </div>
      )}
      {state === "done" && (
        <p className="auth-switch">
          <Link href={signedIn ? "/" : "/login"}>
            {signedIn ? "Back to your feed" : "Sign in"}
          </Link>
        </p>
      )}
    </Shell>
  );
}

export function VerifyBanner() {
  const [left, startCountdown] = useCountdown();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function send() {
    setError(null);
    setBusy(true);
    try {
      await clientRequest("/api/account/verification", { method: "POST" });
      setSent(true);
      startCountdown();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="verify-banner" role="status">
      <Mail size={18} aria-hidden="true" />
      <p>
        {sent
          ? "Check your inbox for the link. It works once, for 24 hours."
          : "Verify your email so you can get back in if you forget your password."}
        {error && (
          <span className="verify-error" role="alert">
            {error}
          </span>
        )}
      </p>
      <Button
        type="button"
        size="sm"
        onClick={send}
        disabled={busy || left > 0}
      >
        {left > 0
          ? `Send again in ${clock(left)}`
          : sent
            ? "Send again"
            : "Send link"}
      </Button>
    </div>
  );
}
