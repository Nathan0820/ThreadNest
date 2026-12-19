"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { clearCache } from "@/lib/feeds";
import { useState } from "react";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { NestMark } from "@/components/brand";
import { Landscape } from "@/components/landscape";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { clientRequest, errorMessage } from "@/lib/client-api";
import {
  loginSchema,
  registrationSchema,
  safeReturnPath,
} from "@/lib/validation";

export function AuthForm({
  mode,
  next,
  expired,
  registered,
}: {
  mode: "login" | "register";
  next?: string;
  expired?: boolean;
  registered?: boolean;
}) {
  const registering = mode === "register";
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = new FormData(event.currentTarget);
    const values = {
      email: String(form.get("email") || ""),
      password: String(form.get("password") || ""),
      ...(registering ? { username: String(form.get("username") || "") } : {}),
    };
    const result = (registering ? registrationSchema : loginSchema).safeParse(
      values,
    );
    if (!result.success) {
      setError(result.error.issues[0].message);
      return;
    }
    setBusy(true);
    try {
      const response = await clientRequest<{ requiresLogin?: boolean }>(
        `/api/auth/${mode}`,
        { method: "POST", body: result.data },
      );
      await clearCache(mutate);
      router.replace(
        response.requiresLogin ? "/login?registered=1" : safeReturnPath(next),
      );
      router.refresh();
    } catch (failure) {
      setError(errorMessage(failure));
      setBusy(false);
    }
  }
  return (
    <section className="auth-content">
      <Link href="/" className="auth-mark" aria-label="Threadnest home">
        <NestMark />
      </Link>
      <div className="auth-heading">
        <h1>{registering ? "Find your people." : "A familiar place."}</h1>
        <p>
          {registering
            ? "A small thought. A fresh perspective. A place for you."
            : "Sign in and pick up the conversation."}
        </p>
      </div>
      {(expired || registered) && (
        <div className="auth-notice" role="status">
          {registered
            ? "Your account is ready. Sign in to make yourself at home."
            : "Your session has ended. Sign in to continue."}
        </div>
      )}
      <form className="auth-form" onSubmit={submit}>
        {registering && (
          <div className="field-group">
            <Label htmlFor="username">Username</Label>
            <Input
              id="username"
              name="username"
              autoComplete="username"
              placeholder="Your name in this little corner"
              minLength={3}
              maxLength={30}
              pattern="[A-Za-z0-9_]{3,30}"
              required
              disabled={busy}
            />
            <p className="field-hint">3–30 letters, numbers, or underscores.</p>
          </div>
        )}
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
        <div className="field-group">
          <Label htmlFor="password">Password</Label>
          <div className="password-field">
            <Input
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete={registering ? "new-password" : "current-password"}
              placeholder={
                registering ? "At least 12 characters" : "Your password"
              }
              minLength={registering ? 12 : 1}
              maxLength={128}
              required
              disabled={busy}
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
            >
              {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </div>
        </div>
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <Button type="submit" className="auth-submit" size="lg" disabled={busy}>
          {busy ? <Loader2 className="animate-spin" size={17} /> : null}
          {registering ? "Create account" : "Sign in"}
          {!busy && <ArrowRight size={16} />}
        </Button>
      </form>
      <p className="auth-switch">
        {registering ? "Already part of the conversation?" : "New around here?"}{" "}
        <Link
          href={
            (registering ? "/login" : "/register") +
            (next ? "?next=" + encodeURIComponent(safeReturnPath(next)) : "")
          }
        >
          {registering ? "Sign in" : "Create an account"}
        </Link>
      </p>
      <div className="auth-divider">
        <span />
        or take a look around
        <span />
      </div>
      <Button asChild variant="ghost" className="auth-browse">
        <Link href="/">
          Discover Threadnest
          <ArrowUpRightIcon />
        </Link>
      </Button>
      <p className="auth-footnote">A little more human. A little more you.</p>
      <div className="auth-vista" aria-hidden="true">
        <Landscape />
      </div>
    </section>
  );
}
function ArrowUpRightIcon() {
  return (
    <svg
      aria-hidden="true"
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
    >
      <path d="M7 17 17 7M7 7h10v10" />
    </svg>
  );
}
