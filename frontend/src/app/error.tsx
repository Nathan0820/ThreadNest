"use client";
import { CircleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="empty-state" role="alert">
      <span className="empty-icon">
        <CircleAlert size={25} />
      </span>
      <h1>Let’s try that again.</h1>
      <p>This page couldn’t be loaded. Your posts are still yours.</p>
      <Button onClick={reset} variant="outline">
        Try again
      </Button>
    </div>
  );
}
