import { useCallback, useEffect, useState } from "react";
import { api } from "../services/api";
import { HealthInfo, UserProfile } from "../types/api";

const TOKEN_STORAGE_KEY = "rag_doc_assistant_token";

const GUEST_PROFILE: UserProfile = {
  user_id: "workspace_user",
  username: "Workspace",
  tenant_id: "default",
};

export function useAuth() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authRequired, setAuthRequired] = useState<boolean>(false);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    api
      .health()
      .then(async (healthInfo) => {
        if (cancelled) return;
        setHealth(healthInfo);
        setAuthRequired(healthInfo.auth_required);

        if (!healthInfo.auth_required) {
          setUser(GUEST_PROFILE);
          return;
        }

        if (token) {
          try {
            const profile = await api.me(token);
            if (!cancelled) setUser(profile);
          } catch {
            if (!cancelled) {
              localStorage.removeItem(TOKEN_STORAGE_KEY);
              setToken(null);
              setUser(null);
            }
          }
        } else {
          setUser(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAuthRequired(false);
          setUser(GUEST_PROFILE);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  const setSession = useCallback((newToken: string, profile: UserProfile) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
    setUser(profile);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(authRequired ? null : GUEST_PROFILE);
  }, [authRequired]);

  return { token, user, authRequired, health, loading, setSession, logout };
}
