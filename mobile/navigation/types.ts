import type { NavigatorScreenParams } from '@react-navigation/native';

import type { ChatScreenParams } from './chatParams';

export type AuthStackParamList = {
  Landing: undefined;
  Register: undefined;
  Login: undefined;
};

export type HomeStackParamList = {
  Home: undefined;
  CompanyProfile: { ticker: string };
  AlertDetail: { alertId: string; ticker?: string };
  FilingDetail: { ticker: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
  EarningsBrief: { ticker: string };
  TranscriptDetail: { ticker: string; transcriptId: string };
};

export type AlertsStackParamList = {
  AlertsMain: { materialOnly?: boolean } | undefined;
  AlertDetail: { alertId: string; ticker?: string };
  CompanyProfile: { ticker: string };
  FilingDetail: { ticker: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
};

export type SearchStackParamList = {
  SearchMain: undefined;
  CompanyProfile: { ticker: string };
  AlertDetail: { alertId: string; ticker?: string };
  FilingDetail: { ticker: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
};

export type ChatStackParamList = {
  ChatHub: undefined;
  Chat: ChatScreenParams;
};

export type MainTabParamList = {
  Home: NavigatorScreenParams<HomeStackParamList> | undefined;
  Search: undefined;
  Alerts: undefined;
  Chat: NavigatorScreenParams<ChatStackParamList> | undefined;
};

export type OnboardingStackParamList = {
  OnboardingWelcome: undefined;
  OnboardingSyncLoading: { mode: 'plaid' | 'demo' };
  OnboardingPortfolioReveal: undefined;
  OnboardingReceiptsPreview: undefined;
};

export type RootStackParamList = {
  Auth: undefined;
  EmailVerification: undefined;
  Onboarding: undefined;
  Main: NavigatorScreenParams<MainTabParamList> | undefined;
  PlanSelection: { fromOnboarding?: boolean } | undefined;
  Settings: undefined;
  Archive: undefined;
  EarningsCalendar: undefined;
  EarningsBrief: { ticker: string };
  ContextChat: ChatScreenParams;
};
