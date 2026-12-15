"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

interface ModeMasqueContextValue {
  /** When true, faces, names, parties, and identifying cues are veiled across views. */
  masked: boolean;
  setMasked: (next: boolean) => void;
  toggleMasked: () => void;
  /** Increments every time the reader triggers "Bas les masques" to animate unmask bloom. */
  unmaskVersion: number;
}

const ModeMasqueContext = createContext<ModeMasqueContextValue | null>(null);

export function ModeMasqueProvider({ children }: { children: ReactNode }) {
  const [masked, setMaskedState] = useState(false);
  const [unmaskVersion, setUnmaskVersion] = useState(0);

  const setMasked = useCallback((next: boolean) => {
    setMaskedState((prev) => {
      if (prev && !next) {
        setUnmaskVersion((v) => v + 1);
      }
      return next;
    });
  }, []);

  const toggleMasked = useCallback(() => {
    setMaskedState((prev) => {
      const next = !prev;
      if (prev && !next) {
        setUnmaskVersion((v) => v + 1);
      }
      return next;
    });
  }, []);

  useEffect(() => {
    document.body.dataset.masked = masked ? "true" : "false";
    return () => {
      document.body.dataset.masked = "false";
    };
  }, [masked]);

  const value = useMemo(
    () => ({ masked, setMasked, toggleMasked, unmaskVersion }),
    [masked, setMasked, toggleMasked, unmaskVersion],
  );

  return (
    <ModeMasqueContext.Provider value={value}>
      {children}
    </ModeMasqueContext.Provider>
  );
}

export function useModeMasque(): ModeMasqueContextValue {
  const ctx = useContext(ModeMasqueContext);
  if (!ctx) {
    throw new Error("useModeMasque must be used inside ModeMasqueProvider");
  }
  return ctx;
}
