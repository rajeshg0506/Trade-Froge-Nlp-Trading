import { createContext, useContext, useState, useEffect, useCallback } from "react";
import { loginUser, registerUser, logoutUser, getProfile, googleLogin } from "../api/auth";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser]       = useState(null);
  const [loading, setLoading] = useState(true);

  // Restore session on page reload
  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (token) {
      getProfile()
        .then(({ data }) => setUser(data))
        .catch(() => localStorage.clear())
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  const register = useCallback(async (payload) => {
    const { data } = await registerUser(payload);
    localStorage.setItem("access_token",  data.tokens.access);
    localStorage.setItem("refresh_token", data.tokens.refresh);
    setUser(data.user);
    return data;
  }, []);

  const login = useCallback(async (payload) => {
    const { data } = await loginUser(payload);
    localStorage.setItem("access_token",  data.tokens.access);
    localStorage.setItem("refresh_token", data.tokens.refresh);
    setUser(data.user);
    return data;
  }, []);

  /**
   * Called after Google returns an access token.
   * Returns the full response data so the caller can check
   * data.needs_username and redirect accordingly:
   *   - needs_username === true  → navigate to /complete-profile
   *   - needs_username === false → navigate to /dashboard
   */
  const googleSignIn = useCallback(async (googleAccessToken) => {
    const { data } = await googleLogin(googleAccessToken);
    // Save tokens immediately — /complete-profile needs auth to call set-username
    localStorage.setItem("access_token",  data.tokens.access);
    localStorage.setItem("refresh_token", data.tokens.refresh);
    if (data.avatar) localStorage.setItem("user_avatar", data.avatar);
    setUser(data.user);
    return data; // caller reads data.needs_username
  }, []);

  /**
   * Called by CompleteProfile page after username is saved.
   * Updates the in-memory user object so Sidebar shows the real username.
   */
  const updateUser = useCallback((updatedUser) => {
    setUser(updatedUser);
  }, []);

  const logout = useCallback(async () => {
    const refresh = localStorage.getItem("refresh_token");
    try { await logoutUser(refresh); } catch {}
    localStorage.clear();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{
      user, loading,
      register, login, googleSignIn, updateUser, logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
};