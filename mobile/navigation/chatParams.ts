/** Shared params for every Chat / ContextChat screen instance. */
export type ChatContextType =
  | 'pre_earnings_brief'
  | 'company_profile'
  | 'alert_detail'
  | 'general'
  | 'portfolio'
  | 'watchlist'
  | 'compare'
  | 'comparison';

export type ChatScreenParams = {
  ticker: string;
  initialQuestion?: string;
  autoFocus?: boolean;
  filingId?: string;
  filingLabel?: string;
  contextType?: ChatContextType;
  contextData?: Record<string, unknown> | null;
  presentationModal?: boolean;
  sessionId?: string;
  /** When true, sends initialQuestion automatically on a new chat. */
  autoSend?: boolean;
  /** Override empty-state suggested questions (e.g. comparison with ticker names). */
  suggestedQuestions?: string[];
};
