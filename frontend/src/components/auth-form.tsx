"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { clearCache } from "@/lib/feeds";
import { useState } from "react";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { Brand } from "@/components/brand";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ClientError, clientRequest, errorMessage } from "@/lib/client-api";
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
  reset,
}: {
  mode: "login" | "register";
  next?: string;
  expired?: boolean;
  registered?: boolean;
  reset?: boolean;
}) {
  const registering = mode === "register";
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [error, setError] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setLimited(false);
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
      setLimited(
        !registering &&
          failure instanceof ClientError &&
          failure.status === 429,
      );
      setBusy(false);
    }
  }
  return (
    <section className="auth-content">
      <Link href="/" className="auth-mark" aria-label="Threadnest home">
        <Brand />
      </Link>
      <div className="auth-heading">
        <h1>{registering ? "Find your people." : "Welcome back."}</h1>
        <p>
          {registering
            ? "A small thought. A fresh perspective. A place for you."
            : "Sign in to see what members are sharing."}
        </p>
      </div>
      {(expired || registered || reset) && (
        <div className="auth-notice" role="status">
          {registered
            ? "Your account is ready. Sign in to make yourself at home."
            : reset
              ? "Your password has changed. Sign in with the new one."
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
          {!registering && (
            <Link href="/forgot-password" className="forgot-link">
              Forgot password?
            </Link>
          )}
        </div>
        {error && (
          <div className="form-error" role="alert">
            {error}
            {limited && (
              <>
                {" "}
                <Link href="/forgot-password">Reset your password</Link>
              </>
            )}
          </div>
        )}
        <Button type="submit" className="auth-submit" size="lg" disabled={busy}>
          {busy ? <Loader2 className="animate-spin" size={17} /> : null}
          {registering ? "Create account" : "Sign in"}
          {!busy && <ArrowRight size={16} />}
        </Button>
      </form>
      <p className="auth-switch">
        {registering ? "Already part of the conversation?" : "New here?"}{" "}
        <Link
          href={
            (registering ? "/login" : "/register") +
            (next ? "?next=" + encodeURIComponent(safeReturnPath(next)) : "")
          }
        >
          {registering ? "Sign in" : "Create an account"}
        </Link>
      </p>
    </section>
  );
}
