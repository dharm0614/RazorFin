import React, { createContext, useContext, useMemo, useState } from 'react';

import type { Holding } from '../api/types';
import type { OnboardingMode, OnboardingTeaser } from '../utils/onboardingData';

interface OnboardingFlowContextValue {
  mode: OnboardingMode | null;
  holdings: Holding[];
  teaser: OnboardingTeaser | null;
  setSession: (data: {
    mode: OnboardingMode;
    holdings: Holding[];
    teaser: OnboardingTeaser;
  }) => void;
  clearSession: () => void;
}

const OnboardingFlowContext = createContext<OnboardingFlowContextValue | undefined>(
  undefined
);

export function OnboardingFlowProvider({ children }: { children: React.ReactNode }) {
  const [mode, setMode] = useState<OnboardingMode | null>(null);
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [teaser, setTeaser] = useState<OnboardingTeaser | null>(null);

  const value = useMemo(
    () => ({
      mode,
      holdings,
      teaser,
      setSession: (data: {
        mode: OnboardingMode;
        holdings: Holding[];
        teaser: OnboardingTeaser;
      }) => {
        setMode(data.mode);
        setHoldings(data.holdings);
        setTeaser(data.teaser);
      },
      clearSession: () => {
        setMode(null);
        setHoldings([]);
        setTeaser(null);
      },
    }),
    [mode, holdings, teaser]
  );

  return (
    <OnboardingFlowContext.Provider value={value}>
      {children}
    </OnboardingFlowContext.Provider>
  );
}

export function useOnboardingFlow(): OnboardingFlowContextValue {
  const ctx = useContext(OnboardingFlowContext);
  if (!ctx) {
    throw new Error('useOnboardingFlow must be used within OnboardingFlowProvider');
  }
  return ctx;
}
