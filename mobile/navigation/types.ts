export type AuthStackParamList = {
  Landing: undefined;
  Register: undefined;
  Login: undefined;
};

export type HomeStackParamList = {
  HomeMain: undefined;
  CompanyProfile: { ticker: string };
  AlertDetail: { alertId: string; ticker?: string };
  Chat: { ticker: string; initialQuestion?: string; autoFocus?: boolean };
  EarningsBrief: { ticker: string };
  TranscriptDetail: { ticker: string; transcriptId: string };
};

export type AlertsStackParamList = {
  AlertsMain: undefined;
  AlertDetail: { alertId: string; ticker?: string };
  Chat: { ticker: string; initialQuestion?: string; autoFocus?: boolean };
};

export type SearchStackParamList = {
  SearchMain: undefined;
  CompanyProfile: { ticker: string };
};

export type MainTabParamList = {
  Home: undefined;
  Alerts: undefined;
  Search: undefined;
  Settings: undefined;
};

export type RootStackParamList = {
  Auth: undefined;
  EmailVerification: undefined;
  Paywall: undefined;
  ConnectPortfolio: undefined;
  Main: undefined;
};
