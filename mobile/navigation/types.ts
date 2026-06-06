import type { NavigatorScreenParams } from '@react-navigation/native';

import type { ChatScreenParams } from './chatParams';

/** Where the user opened company profile from (for header back label). */
export type CompanyProfileFromScreen = 'home' | 'alerts' | 'search' | 'chat';

export type CompanyProfileParams = {
  ticker: string;
  fromScreen?: CompanyProfileFromScreen;
};

export type AuthStackParamList = {
  Landing: undefined;
  Register: undefined;
  Login: undefined;
  ForgotPassword: undefined;
  ResetPassword: { token: string };
};

export type HomeStackParamList = {
  Home: undefined;
  CompanyProfile: CompanyProfileParams;
  AlertDetail: { alertId: string; ticker?: string };
  FilingDetail: { ticker?: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
  EarningsBrief: { ticker: string };
  TranscriptDetail: { ticker: string; transcriptId: string; highlightSection?: string };
};

export type AlertsStackParamList = {
  AlertsMain: { materialOnly?: boolean } | undefined;
  AlertDetail: { alertId: string; ticker?: string };
  CompanyProfile: CompanyProfileParams;
  FilingDetail: { ticker?: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
  TranscriptDetail: { ticker: string; transcriptId: string; highlightSection?: string };
};

export type SearchStackParamList = {
  SearchMain: undefined;
  CompanyProfile: CompanyProfileParams;
  AlertDetail: { alertId: string; ticker?: string };
  FilingDetail: { ticker?: string; filingId: string; highlight?: string };
  Chat: ChatScreenParams;
  TranscriptDetail: { ticker: string; transcriptId: string; highlightSection?: string };
};

export type ChatStackParamList = {
  ChatHub: undefined;
  Chat: ChatScreenParams;
  FilingDetail: { ticker?: string; filingId: string; highlight?: string };
};

export type MainTabParamList = {
  Home: NavigatorScreenParams<HomeStackParamList> | undefined;
  Search: undefined;
  Alerts: undefined;
  Chat: NavigatorScreenParams<ChatStackParamList> | undefined;
};

export type OnboardingStackParamList = {
  OnboardingIntro: undefined;
};

export type RootStackParamList = {
  Auth: NavigatorScreenParams<AuthStackParamList> | undefined;
  EmailVerification: undefined;
  Onboarding: undefined;
  Main: NavigatorScreenParams<MainTabParamList> | undefined;
  PlanSelection: { fromOnboarding?: boolean } | undefined;
  Settings: undefined;
  Referral: undefined;
  Archive: undefined;
  EarningsCalendar: undefined;
  EarningsBrief: { ticker: string };
  ContextChat: ChatScreenParams;
  Compare: { initialTickers?: string[] } | undefined;
  Thesis: { ticker: string; companyName?: string | null };
};
