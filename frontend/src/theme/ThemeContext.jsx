import { createContext, useContext, useState, useEffect, useCallback } from "react";

// "dark" | "light" | "system" — "system" tracks the OS preference live.
const STORAGE_KEY = "nlp_theme";

const ThemeContext = createContext(undefined);

function getSystemTheme() {
  if (typeof window === "undefined" || !window.matchMedia) return "dark";
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function resolveTheme(mode) {
  return mode === "system" ? getSystemTheme() : mode;
}

function loadStoredMode() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === "light" || stored === "dark" || stored === "system" ? stored : "dark";
  } catch {
    return "dark";
  }
}

export function ThemeProvider({ children }) {
  // `mode` is what the user chose. `resolvedTheme` is what's actually
  // applied — the two differ only when mode === "system".
  const [mode, setModeState] = useState(loadStoredMode);
  const resolvedTheme = resolveTheme(mode);

  // Apply to <html data-theme="..."> and persist whenever the mode changes.
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", resolveTheme(mode));
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      // Storage unavailable — theme still applies for this session, just won't persist.
    }
  }, [mode]);

  // If the user picked "system", keep listening for OS-level changes mid-session.
  useEffect(() => {
    if (mode !== "system" || typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const handleChange = () => document.documentElement.setAttribute("data-theme", getSystemTheme());
    mq.addEventListener("change", handleChange);
    return () => mq.removeEventListener("change", handleChange);
  }, [mode]);

  const setMode = useCallback((next) => setModeState(next), []);

  const toggleTheme = useCallback(() => {
    setModeState((prev) => (resolveTheme(prev) === "dark" ? "light" : "dark"));
  }, []);

  return (
    <ThemeContext.Provider value={{ mode, resolvedTheme, setMode, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

// Usage: const { resolvedTheme, toggleTheme, setMode } = useTheme();
export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme() must be called inside <ThemeProvider>");
  return ctx;
}