import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiRequest, clearTokens, readTokens, saveTokens } from "./api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [tokens, setTokens] = useState(readTokens);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const signOut = useCallback(() => {
    clearTokens();
    setTokens(null);
    setUser(null);
  }, []);

  useEffect(() => {
    let active = true;
    const expireSession = () => {
      clearTokens();
      if (active) {
        setTokens(null);
        setUser(null);
      }
    };

    window.addEventListener("auth:expired", expireSession);
    if (!tokens?.access) {
      setLoading(false);
    } else {
      apiRequest("/api/auth/profile/")
        .then((data) => {
          if (active) setUser(data.user);
        })
        .catch(expireSession)
        .finally(() => {
          if (active) setLoading(false);
        });
    }

    return () => {
      active = false;
      window.removeEventListener("auth:expired", expireSession);
    };
  }, []);

  const signIn = useCallback(async (credentials) => {
    const data = await apiRequest("/api/auth/login/", {
      method: "POST",
      body: credentials,
      authenticated: false,
    });
    saveTokens(data);
    setTokens(data);
    try {
      const profile = await apiRequest("/api/auth/profile/");
      setUser(profile.user);
    } catch (error) {
      clearTokens();
      setTokens(null);
      setUser(null);
      throw error;
    }
  }, []);

  const value = useMemo(() => ({
    tokens,
    user,
    loading,
    signIn,
    signOut,
    setUser,
  }), [tokens, user, loading, signIn, signOut]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
