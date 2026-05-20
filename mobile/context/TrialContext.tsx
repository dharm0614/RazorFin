import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import { TrialBottomSheet, type TrialPlan } from '../components/TrialBottomSheet';
import { navigationRef } from '../navigation/navigationRef';
import { hasActiveSubscription } from '../utils/subscription';
import { useAuth } from './AuthContext';

type PendingAction = () => void;

interface TrialContextValue {
  /** Call only from onPress / explicit user handlers — never useEffect or mount. */
  requireTrial: (onGranted?: PendingAction) => boolean;
  completeTrialAndResume: () => void;
  selectedPlan: TrialPlan;
}

const TrialContext = createContext<TrialContextValue | undefined>(undefined);

const TRIAL_WARMUP_MS = 3000;

export function TrialProvider({
  children,
  onboardingActive = false,
}: {
  children: React.ReactNode;
  onboardingActive?: boolean;
}) {
  const { user, userProfile, isLoading, refreshUser, logout } = useAuth();
  const [sheetVisible, setSheetVisible] = useState(false);
  const [selectedPlan, setSelectedPlan] = useState<TrialPlan>('gold');
  const [isReady, setIsReady] = useState(false);
  const pendingActionRef = useRef<PendingAction | null>(null);
  const subscribed = hasActiveSubscription(user, userProfile);

  useEffect(() => {
    const timer = setTimeout(() => setIsReady(true), TRIAL_WARMUP_MS);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    setSheetVisible(false);
    pendingActionRef.current = null;
  }, [user?.email, isLoading]);

  useEffect(() => {
    if (onboardingActive) {
      setSheetVisible(false);
      pendingActionRef.current = null;
    }
  }, [onboardingActive]);

  const runPendingAction = useCallback(() => {
    const action = pendingActionRef.current;
    pendingActionRef.current = null;
    action?.();
  }, []);

  const requireTrial = useCallback(
    (onGranted?: PendingAction): boolean => {
      if (!isReady) {
        return true;
      }

      if (onboardingActive) {
        return true;
      }

      if (isLoading || !user) {
        return true;
      }

      if (subscribed) {
        onGranted?.();
        return true;
      }

      pendingActionRef.current = onGranted ?? null;
      setSheetVisible(true);
      return false;
    },
    [isReady, onboardingActive, isLoading, user, subscribed]
  );

  const completeTrialAndResume = useCallback(() => {
    runPendingAction();
  }, [runPendingAction]);

  const onStartTrial = useCallback(() => {
    setSheetVisible(false);
    if (navigationRef.isReady()) {
      navigationRef.navigate('CardEntry', { plan: selectedPlan });
    }
  }, [selectedPlan]);

  const onSignIn = useCallback(async () => {
    setSheetVisible(false);
    pendingActionRef.current = null;
    await logout();
    if (navigationRef.isReady()) {
      navigationRef.reset({
        index: 0,
        routes: [{ name: 'Auth' }],
      });
    }
  }, [logout]);

  const onDismiss = useCallback(() => {
    setSheetVisible(false);
    pendingActionRef.current = null;
  }, []);

  const value = useMemo(
    () => ({
      requireTrial,
      completeTrialAndResume,
      selectedPlan,
    }),
    [requireTrial, completeTrialAndResume, selectedPlan]
  );

  const showTrialSheet = isReady && !onboardingActive && sheetVisible;

  return (
    <TrialContext.Provider value={value}>
      {children}
      <TrialBottomSheet
        visible={showTrialSheet}
        selectedPlan={selectedPlan}
        onSelectPlan={setSelectedPlan}
        onStartTrial={onStartTrial}
        onSignIn={onSignIn}
        onDismiss={onDismiss}
      />
    </TrialContext.Provider>
  );
}

export function useTrial(): TrialContextValue {
  const ctx = useContext(TrialContext);
  if (!ctx) {
    throw new Error('useTrial must be used within TrialProvider');
  }
  return ctx;
}

/** Called after subscription is created to refresh auth and resume the gated action. */
export async function afterSubscriptionActivated(
  refreshUser: () => Promise<void>,
  completeTrialAndResume: () => void
): Promise<void> {
  await refreshUser();
  completeTrialAndResume();
}
