"use client";

import type * as React from "react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type EditorialTheme = "light" | "dark";

export interface ThemeContextValue {
  /** Active editorial theme ("light" paper edition or "dark" Édition Nuit). */
  theme: EditorialTheme;
  /** Convenience boolean equal to `theme === "dark"`. */
  isDark: boolean;
  /** True once the client has hydrated and synced with `prefers-color-scheme`. */
  mounted: boolean;
  /** Explicitly overrides the theme for the current in-memory session only. */
  setTheme: (next: EditorialTheme) => void;
  /** Toggles between light and dark themes for the current in-memory session. */
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

/**
 * In-memory editorial theme provider for Edition I / Édition Nuit.
 *
 * Privacy and CNIL / GDPR Art. 9 compliance:
 * - Zero cookies and zero client-side browser persistence are read or written.
 * - Before any explicit reader override, `data-theme` is intentionally left
 *   unset on `<html>` so CSS `@media (prefers-color-scheme: dark)` rules paint
 *   dark mode during initial SSR render with zero FOUC and zero hydration drift.
 * - Explicit overrides live strictly in React memory for the active page load
 *   and apply `data-theme` + `color-scheme` directly on `document.documentElement`.
 */
export function ThemeProvider({
  children,
}: {
  children: ReactNode;
}): React.JSX.Element {
  const [systemTheme, setSystemTheme] = useState<EditorialTheme>("light");
  const [override, setOverride] = useState<EditorialTheme | null>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      typeof window.matchMedia !== "function"
    ) {
      setMounted(true);
      return;
    }

    const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    setSystemTheme(mediaQuery.matches ? "dark" : "light");
    setMounted(true);

    // Once the reader picks an explicit theme, stop following OS changes.
    if (override !== null) {
      return;
    }

    const handleChange = (event: MediaQueryListEvent) => {
      setSystemTheme(event.matches ? "dark" : "light");
    };

    if (typeof mediaQuery.addEventListener === "function") {
      mediaQuery.addEventListener("change", handleChange);
      return () => {
        mediaQuery.removeEventListener("change", handleChange);
      };
    }

    mediaQuery.addListener(handleChange);
    return () => {
      mediaQuery.removeListener(handleChange);
    };
  }, [override]);

  useEffect(() => {
    if (override === null) {
      return;
    }
    document.documentElement.dataset.theme = override;
    document.documentElement.style.colorScheme = override;
  }, [override]);

  const setTheme = useCallback((next: EditorialTheme) => {
    setOverride(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setOverride((prev) => {
      const current: EditorialTheme =
        prev ??
        (typeof window !== "undefined" &&
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : systemTheme);
      return current === "dark" ? "light" : "dark";
    });
  }, [systemTheme]);

  const theme: EditorialTheme = override ?? systemTheme;
  const isDark = theme === "dark";

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      isDark,
      mounted,
      setTheme,
      toggleTheme,
    }),
    [theme, isDark, mounted, setTheme, toggleTheme],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

/**
 * Access the active editorial theme state and in-memory toggle controls.
 */
export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
