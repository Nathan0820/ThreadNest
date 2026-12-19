import { cn } from "@/lib/utils";
export function NestMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
      className={cn("size-10", className)}
    >
      <g stroke="currentColor" strokeWidth="2.7" strokeLinecap="round">
        <path d="M13 17c2-9 20-10 23 2 3 12-11 21-19 12-7-8 5-19 13-10 8 10-3 20-11 17" />
        <path d="M12 25c-4 12 9 19 17 13" />
      </g>
    </svg>
  );
}
export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className="brand">
      <NestMark />
      {!compact && (
        <span>
          threadnest<span className="brand-stop">.</span>
        </span>
      )}
    </span>
  );
}
