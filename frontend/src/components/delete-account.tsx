"use client";
import { useState } from "react";
import {
  AlertDialog,
  AlertDialogTrigger,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { clientRequest, errorMessage } from "@/lib/client-api";
import { forgetComposer } from "@/components/composer-dialog";

export function DeleteAccount({ username }: { username: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <AlertDialog
      open={open}
      onOpenChange={(value) => {
        if (!busy) {
          setOpen(value);
          setError("");
        }
      }}
    >
      <AlertDialogTrigger asChild>
        <Button variant="destructive" className="w-full">
          Delete account
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete @{username}?</AlertDialogTitle>
          <AlertDialogDescription>
            This permanently deletes your account, published posts, private
            drafts, and your likes and comments on other posts. You can’t undo
            this.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <form
          className="grid gap-4"
          onSubmit={async (event) => {
            event.preventDefault();
            if (busy) return;
            const password = new FormData(event.currentTarget).get("password");
            setBusy(true);
            setError("");
            try {
              await clientRequest("/api/account/delete", {
                method: "POST",
                body: { username, password },
              });
              forgetComposer();
              window.location.replace("/");
            } catch (e) {
              setError(errorMessage(e));
              setBusy(false);
            }
          }}
        >
          <label className="grid gap-2 text-sm">
            Current password
            <Input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              disabled={busy}
            />
          </label>
          {error && (
            <p className="text-sm text-destructive" role="alert">
              {error}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel type="button" disabled={busy}>
              Cancel
            </AlertDialogCancel>
            <Button type="submit" variant="destructive" disabled={busy}>
              {busy ? "Deleting…" : "Permanently delete"}
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
