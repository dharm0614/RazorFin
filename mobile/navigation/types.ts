import type { NavigatorScreenParams } from '@react-navigation/native';

import type { ChatScreenParams } from './chatParams';

/** Where the user opened company profile from (for header back label). */
export type CompanyProfileFromScreen = 'home' | 'watchlist' | 'search' | 'chat';

export type CompanyProfileParams = {
  ticker: string;
  fromScreen?: CompanyProfileFromScreen;
};

/** Document offsets of the sentence a chat receipt cited. */
export type CitedSentenceParams = {
  sentenceCharStart?: number;
  sentenceCharEnd?: number;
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
  FilingDetail: { ticker?: string; filingId: string; highlight?: string } & CitedSentenceParams;
  Chat: ChatScreenParams;
  EarningsBrief: { ticker: string };
  TranscriptDetail: {
    ticker: string;
    transcriptId: string;
    highlightSection?: string;
  } & CitedSentenceParams;
};

export type WatchlistStackParamList = {
  WatchlistMain: undefined;
  CompanyProfile: CompanyProfileParams;
  FilingDetail: { ticker?: string; filingId: string; highlight?: string } & CitedSentenceParams;
  Chat: ChatScreenParams;
  TranscriptDetail: {
    ticker: string;
    transcriptId: string;
    highlightSection?: string;
  } & CitedSentenceParams;
};

export type SearchStackParamList = {
  SearchMain: undefined;
  CompanyProfile: CompanyProfileParams;
  AlertDetail: { alertId: string; ticker?: string };
  FilingDetail: { ticker?: string; filingId: string; highlight?: string } & CitedSentenceParams;
  Chat: ChatScreenParams;
  TranscriptDetail: {
    ticker: string;
    transcriptId: string;
    highlightSection?: string;
  } & CitedSentenceParams;
};

export type ChatStackParamList = {
  ChatHub: undefined;
  Chat: ChatScreenParams;
  FilingDetail: { ticker?: string; filingId: string; highlight?: string } & CitedSentenceParams;
};

export type MainTabParamList = {
  Home: NavigatorScreenParams<HomeStackParamList> | undefined;
  Search: undefined;
  Watchlist: undefined;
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
