"use client";
import { useHydrated } from "@/lib/use-hydrated";
import { Moon, Sun, Monitor } from "lucide-react";
import { useTheme } from "next-themes";
import { flushSync } from "react-dom";

// The new theme spreads out in a circle from the control that changed it.
function reveal(button: HTMLElement, change: () => void) {
  if (
    !document.startViewTransition ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return change();
  const { left, top, width, height } = button.getBoundingClientRect();
  const x = left + width / 2;
  const y = top + height / 2;
  const radius = Math.hypot(
    Math.max(x, innerWidth - x),
    Math.max(y, innerHeight - y),
  );
  const root = document.documentElement;
  root.classList.add("theme-reveal");
  const transition = document.startViewTransition(() => flushSync(change));
  transition.ready.then(() =>
    root.animate(
      {
        clipPath: [
          `circle(0px at ${x}px ${y}px)`,
          `circle(${radius}px at ${x}px ${y}px)`,
        ],
      },
      {
        duration: 750,
        easing: "cubic-bezier(0.65, 0, 0.35, 1)",
        pseudoElement: "::view-transition-new(root)",
      },
    ),
  );
  transition.finished.finally(() => root.classList.remove("theme-reveal"));
}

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
          onClick={(event) =>
            reveal(event.currentTarget, () => setTheme(value))
          }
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
      onClick={(event) =>
        reveal(event.currentTarget, () => setTheme(dark ? "light" : "dark"))
      }
    >
      <Sun size={18} className="dark:hidden" />
      <Moon size={18} className="hidden dark:block" />
      <span>{label}</span>
      <i className="appearance-switch" aria-hidden="true" />
    </button>
  );
}
