"use client";
import { useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";

const noop = () => () => {};

// Follows the device until flipped; then the explicit choice is remembered.
export function Appearance({ label = "Dark mode" }: { label?: string }) {
  const { resolvedTheme, setTheme } = useTheme();
  // The theme is only known in the browser; render unchecked until hydrated.
  const hydrated = useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
  const dark = hydrated && resolvedTheme === "dark";
  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      className="appearance"
      aria-label={label}
      onClick={() => setTheme(dark ? "light" : "dark")}
    >
      <Sun size={18} className="dark:hidden" />
      <Moon size={18} className="hidden dark:block" />
      <span>{label}</span>
      <i className="appearance-switch" aria-hidden="true" />
    </button>
  );
}
