import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import {
  auth,
  clearStoredToken,
  getStoredToken,
  setStoredToken,
  user as userApi,
} from '../api/client';
import type { MeResponse, RegisterPayload, UserProfile } from '../api/types';

interface AuthContextValue {
  token: string | null;
  user: MeResponse | null;
  userProfile: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isEmailVerified: boolean;
  isSubscribed: boolean;
  isPlaidConnected: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const ACTIVE_STATUSES = new Set(['active', 'trialing']);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<MeResponse | null>(null);
  const [userProfile, setUserProfile] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const me = await auth.me();
    setUser(me);
    try {
      const profile = await userApi.profile();
      setUserProfile(profile);
    } catch {
      setUserProfile(null);
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const stored = await getStoredToken();
        if (!stored) {
          return;
        }
        setToken(stored);
        await refreshUser();
      } catch {
        await clearStoredToken();
        setToken(null);
        setUser(null);
        setUserProfile(null);
      } finally {
        setIsLoading(false);
      }
    })();
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await auth.login(email, password);
      await setStoredToken(result.access_token);
      setToken(result.access_token);
      await refreshUser();
    },
    [refreshUser]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const result = await auth.register(payload);
      await setStoredToken(result.access_token);
      setToken(result.access_token);
      await refreshUser();
    },
    [refreshUser]
  );

  const logout = useCallback(async () => {
    await clearStoredToken();
    setToken(null);
    setUser(null);
    setUserProfile(null);
  }, []);

  const value = useMemo(
    () => ({
      token,
      user,
      userProfile,
      isLoading,
      isAuthenticated: token !== null,
      isEmailVerified: user?.email_verified === true,
      isSubscribed: ACTIVE_STATUSES.has(user?.subscription_status ?? ''),
      isPlaidConnected: user?.plaid_connected === true,
      login,
      logout,
      register,
      refreshUser,
    }),
    [token, user, userProfile, isLoading, login, logout, register, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
