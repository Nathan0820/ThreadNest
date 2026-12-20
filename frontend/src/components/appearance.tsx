"use client";
import { useHydrated } from "@/lib/use-hydrated";
import { Moon, Sun, Monitor } from "lucide-react";
import { useTheme } from "next-themes";

export function ThemeChoices() {
  const { theme, setTheme } = useTheme();
  const hydrated = useHydrated();
  return (
    <div className="themes">
      {(
        [
          ["light", "Light", Sun],
          ["dark", "Dark", Moon],
          ["system", "Match device", Monitor],
        ] as const
      ).map(([value, label, Icon]) => (
        <button
          key={value}
          aria-pressed={hydrated && theme === value}
          onClick={() => setTheme(value)}
        >
          <Icon size={19} />
          {label}
        </button>
      ))}
    </div>
  );
}

export function Appearance({ label = "Dark mode" }: { label?: string }) {
  const { resolvedTheme, setTheme } = useTheme();
  const hydrated = useHydrated();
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
