import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { isSupabaseConfigured, supabase } from "../lib/supabase";

const AuthContext = createContext(null);

function extractAppRole(session, claims) {
  const appMeta = claims?.app_metadata || session?.user?.app_metadata || {};
  if (typeof appMeta.role === "string" && appMeta.role.trim()) {
    return appMeta.role.trim().toLowerCase();
  }
  if (Array.isArray(appMeta.roles)) {
    const lowered = appMeta.roles.map((r) => String(r).trim().toLowerCase());
    if (lowered.includes("admin")) return "admin";
    if (lowered.includes("student")) return "student";
  }
  return session ? "student" : null;
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null);
  const [claims, setClaims] = useState(null);
  const [loading, setLoading] = useState(true);

  const syncClaims = useCallback(async (nextSession) => {
    if (!supabase || !nextSession) {
      setClaims(null);
      return null;
    }
    try {
      if (typeof supabase.auth.getClaims === "function") {
        const { data } = await supabase.auth.getClaims();
        if (data?.claims) {
          setClaims(data.claims);
          return data.claims;
        }
      }
    } catch (_err) {
      // Fall back to session user metadata if local JWKS lookup fails (e.g. offline/legacy HS256).
    }
    setClaims(null);
    return null;
  }, []);

  useEffect(() => {
    let active = true;
    if (!supabase) {
      setLoading(false);
      return () => {
        active = false;
      };
    }

    supabase.auth
      .getSession()
      .then(async ({ data }) => {
        if (!active) return;
        const currentSession = data?.session || null;
        setSession(currentSession);
        await syncClaims(currentSession);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!active) return;
      setSession(nextSession || null);
      syncClaims(nextSession || null);
      setLoading(false);
    });

    return () => {
      active = false;
      listener?.subscription?.unsubscribe();
    };
  }, [syncClaims]);

  const signInWithPassword = useCallback(async (email, password) => {
    if (!supabase || !isSupabaseConfigured) {
      throw new Error(
        "Supabase Auth is not configured. Copy frontend/.env.example to frontend/.env.local and set VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY."
      );
    }
    const { data, error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    if (error) {
      throw error;
    }
    setSession(data.session || null);
    await syncClaims(data.session || null);
    return data;
  }, [syncClaims]);

  const signOut = useCallback(async () => {
    if (supabase) {
      await supabase.auth.signOut();
    }
    setSession(null);
    setClaims(null);
  }, []);

  const role = useMemo(() => extractAppRole(session, claims), [session, claims]);

  const value = useMemo(
    () => ({
      session,
      user: session?.user || null,
      claims,
      role,
      loading,
      isConfigured: isSupabaseConfigured,
      signInWithPassword,
      signOut,
    }),
    [session, claims, role, loading, signInWithPassword, signOut]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return ctx;
}
