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
import { syncPushTokensWithBackend } from '../services/notifications';
import { clearNotificationsPromptForUser } from '../utils/notificationPromptStorage';
import { emitOnboardingCompleted } from '../utils/onboardingGate';
import {
  clearOnboardingCompleted,
  setOnboardingCompleted,
} from '../utils/onboardingStorage';
import { isAppleReviewerEmail } from '../utils/reviewer';

interface AuthContextValue {
  token: string | null;
  user: MeResponse | null;
  userProfile: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isEmailVerified: boolean;
  isPlaidConnected: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<MeResponse | null>(null);
  const [userProfile, setUserProfile] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const me = await auth.me();
    setUser(me);
    if (isAppleReviewerEmail(me.email)) {
      await setOnboardingCompleted(me.email);
      emitOnboardingCompleted();
    }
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
      try {
        await syncPushTokensWithBackend();
      } catch {
        // Push registration is best-effort after login.
      }
    },
    [refreshUser]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const result = await auth.register(payload);
      await clearOnboardingCompleted(payload.email);
      await clearNotificationsPromptForUser(payload.email);
      await setStoredToken(result.access_token);
      setToken(result.access_token);
      try {
        await refreshUser();
        try {
          await syncPushTokensWithBackend();
        } catch {
          // Push registration is best-effort after registration.
        }
      } catch {
        // Account was created; allow navigation to email verification even if /me fails briefly.
        setUser({
          email: payload.email,
          first_name: payload.first_name,
          last_name: payload.last_name,
          email_verified: result.email_verified ?? false,
          subscription_status: 'free',
          plan_type: null,
          has_active_subscription: false,
          credits_remaining: 0,
          referral_code: null,
          plaid_connected: false,
          created_at: new Date().toISOString(),
        });
      }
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
