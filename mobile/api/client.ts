import axios, { AxiosInstance } from 'axios';
import * as SecureStore from 'expo-secure-store';

import { API_BASE_URL } from '../config';
import { navigateToLogin } from '../navigation/navigationRef';
import type {
  ApplyReferralResponse,
  ReferralStats,
  AddCompanyResponse,
  AlertDetail,
  AlertListResponse,
  AuthTokenResponse,
  ChatQueryResponse,
  CompanyComparisonResponse,
  CompanyProfile,
  CompanySearchResult,
  CompareAIResponse,
  InvestmentThesis,
  ThesisAnalyzeResponse,
  EarningsBrief,
  EarningsCalendarItem,
  FilingDetail,
  PortfolioPulse,
  InsiderActivityItem,
  TranscriptDetail,
  Holding,
  MeResponse,
  MonitoredCompany,
  RegisterPayload,
  VerificationStatusResponse,
  UserProfile,
  DecisionSupportResponse,
  FilingContent,
  TranscriptContent,
  ArchiveSummary,
  NoteRecord,
  WatchlistItem,
  EarningsAftermathSection,
  NotificationPreferencesResponse,
} from './types';

const TOKEN_KEY = 'razorfin_jwt';

export const api: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use(async (config) => {
  const token = await SecureStore.getItemAsync(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      const url = String(error.config?.url ?? '');
      const isAuthAttempt =
        url.includes('/auth/login') || url.includes('/auth/register');
      if (!isAuthAttempt) {
        await SecureStore.deleteItemAsync(TOKEN_KEY);
        navigateToLogin();
      }
    }
    return Promise.reject(error);
  }
);

export async function setStoredToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function clearStoredToken(): Promise<void> {
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}

export async function getStoredToken(): Promise<string | null> {
  return SecureStore.getItemAsync(TOKEN_KEY);
}

export const auth = {
  async register(payload: RegisterPayload): Promise<AuthTokenResponse> {
    const { data } = await api.post<AuthTokenResponse>('/auth/register', payload);
    return data;
  },

  async login(email: string, password: string): Promise<AuthTokenResponse> {
    const { data } = await api.post<AuthTokenResponse>('/auth/login', {
      email,
      password,
    });
    return data;
  },

  async me(): Promise<MeResponse> {
    const { data } = await api.get<MeResponse>('/auth/me');
    return data;
  },

  async verificationStatus(): Promise<VerificationStatusResponse> {
    const { data } = await api.get<VerificationStatusResponse>(
      '/auth/verification-status'
    );
    return data;
  },

  async resendVerification(): Promise<{ message: string }> {
    const { data } = await api.post<{ message: string }>('/auth/resend-verification');
    return data;
  },

  async forgotPassword(email: string): Promise<{ message: string }> {
    const { data } = await api.post<{ message: string }>('/auth/forgot-password', {
      email: email.trim().toLowerCase(),
    });
    return data;
  },

  async resetPassword(token: string, password: string): Promise<{ message: string }> {
    const { data } = await api.post<{ message: string }>('/auth/reset-password', {
      token,
      password,
    });
    return data;
  },

  async registerDevice(payload: {
    expo_token: string;
    device_token: string;
    platform: string;
    app_version?: string;
  }): Promise<{ success: boolean; message: string }> {
    const { data } = await api.post<{ success: boolean; message: string }>(
      '/auth/register-device',
      payload
    );
    return data;
  },

  async deleteAccount(): Promise<{ success: boolean; message: string }> {
    const { data } = await api.delete<{ success: boolean; message: string }>(
      '/auth/account'
    );
    return data;
  },
};

export const portfolio = {
  async holdings(): Promise<Holding[]> {
    const { data } = await api.get<Holding[]>('/portfolio/holdings');
    return data;
  },

  async addCompany(ticker: string): Promise<AddCompanyResponse> {
    const { data } = await api.post<AddCompanyResponse>('/portfolio/companies/add', {
      ticker,
    });
    return data;
  },

  async addHolding(ticker: string): Promise<AddCompanyResponse> {
    const { data } = await api.post<AddCompanyResponse>('/portfolio/holdings', {
      ticker,
    });
    return data;
  },

  async companies(): Promise<MonitoredCompany[]> {
    const { data } = await api.get<MonitoredCompany[]>('/portfolio/companies');
    return data;
  },

  async removeCompany(ticker: string): Promise<void> {
    await api.delete(`/portfolio/holdings/${encodeURIComponent(ticker.trim().toUpperCase())}`);
  },

  async pulse(): Promise<PortfolioPulse> {
    const { data } = await api.get<PortfolioPulse>('/portfolio/pulse');
    return data;
  },

  async earningsCalendar(): Promise<EarningsCalendarItem[]> {
    const { data } = await api.get<EarningsCalendarItem[]>('/portfolio/earnings-calendar');
    return data;
  },
};

export const alerts = {
  async list(page = 1, pageSize = 20, materialOnly = false): Promise<AlertListResponse> {
    const { data } = await api.get<AlertListResponse>('/alerts', {
      params: { page, page_size: pageSize, material_only: materialOnly || undefined },
    });
    return data;
  },

  async detail(alertId: string): Promise<AlertDetail> {
    const { data } = await api.get<AlertDetail>(`/alerts/${alertId}`);
    return data;
  },

  async markOpen(alertId: string): Promise<{ status: string }> {
    const { data } = await api.post<{ status: string }>(`/alerts/${alertId}/open`);
    return data;
  },
};

export const filings = {
  async getContent(filingId: string, highlight?: string): Promise<FilingContent> {
    const { data } = await api.get<FilingContent>(`/filings/${filingId}/content`, {
      params: highlight ? { highlight } : undefined,
      timeout: 30000,
    });
    return data;
  },
};

export const transcripts = {
  async getContent(transcriptId: string, highlight?: string): Promise<TranscriptContent> {
    const { data } = await api.get<TranscriptContent>(
      `/filings/transcripts/${transcriptId}/content`,
      {
        params: highlight ? { highlight } : undefined,
        timeout: 30000,
      }
    );
    return data;
  },
};

export type CitationContent =
  | (FilingContent & { source_type: 'filing' })
  | (TranscriptContent & { source_type: 'transcript' });

export const citations = {
  /** Resolve chunk/filing/transcript UUID from [[CITE:...]] and load document text. */
  async getContent(citeId: string, section?: string): Promise<CitationContent> {
    const highlight = section?.replace(/_/g, ' ');
    const { data } = await api.get<FilingContent | TranscriptContent>(
      `/filings/citations/${citeId}/content`,
      {
        params: {
          ...(section ? { section } : {}),
          ...(highlight ? { highlight } : {}),
        },
        timeout: 30000,
      }
    );
    if ('transcript_id' in data && data.transcript_id) {
      return { ...data, source_type: 'transcript' };
    }
    return { ...(data as FilingContent), source_type: 'filing' };
  },
};

export type ChatQueryPayload = {
  question: string;
  ticker?: string;
  contextType?: string | null;
  contextData?: Record<string, unknown> | null;
  conversationHistory?: { role: string; content: string }[];
  filingType?: string | null;
  filingId?: string | null;
  sessionId?: string | null;
};

export type ChatStreamDone = {
  type: 'done';
  receipts: ChatQueryResponse['receipts'];
  chunks_retrieved: number;
  chunks_cited: number;
  credits_remaining: number | null;
  unlimited: boolean;
  session_id?: string | null;
};

export type ChatSessionSummary = {
  id: string;
  title: string;
  ticker: string;
  context_type: string | null;
  updated_at: string;
  preview: string | null;
};

export type ChatSessionDetail = {
  id: string;
  title: string;
  ticker: string;
  context_type: string | null;
  messages: Array<{
    id: string;
    role: string;
    content: string;
    receipts?: ChatQueryResponse['receipts'];
    created_at: string;
  }>;
};

export const chat = {
  async listSessions(): Promise<ChatSessionSummary[]> {
    const { data } = await api.get<ChatSessionSummary[]>('/chat/sessions');
    return data;
  },

  async getSession(sessionId: string): Promise<ChatSessionDetail> {
    const { data } = await api.get<ChatSessionDetail>(`/chat/sessions/${sessionId}`);
    return data;
  },

  async query(payload: ChatQueryPayload): Promise<ChatQueryResponse> {
    const { data } = await api.post<ChatQueryResponse>(
      '/chat/query',
      {
        question: payload.question,
        ticker: payload.ticker,
        context_type: payload.contextType ?? null,
        context_data: payload.contextData ?? null,
        conversation_history: payload.conversationHistory ?? null,
        filing_type: payload.filingType ?? null,
        filing_id: payload.filingId ?? null,
        session_id: payload.sessionId ?? null,
      },
      { timeout: 90000 }
    );
    return data;
  },

  /** Try SSE streaming (XHR); fall back to /chat/query if transport fails before any tokens. */
  async send(
    payload: ChatQueryPayload,
    handlers: {
      onText: (text: string) => void;
      onDone: (meta: ChatStreamDone) => void;
      onError: (detail: string) => void;
    }
  ): Promise<void> {
    let receivedText = false;
    let streamFailed = false;

    const wrapped = {
      onText: (text: string) => {
        receivedText = true;
        handlers.onText(text);
      },
      onDone: handlers.onDone,
      onError: (detail: string) => {
        if (detail.includes('429') || detail.toLowerCase().includes('credit')) {
          handlers.onError(detail);
          streamFailed = true;
          return;
        }
        streamFailed = true;
      },
    };

    try {
      await this.stream(payload, wrapped);
      if (streamFailed && !receivedText) {
        throw new Error('Stream failed');
      }
      if (streamFailed && receivedText) {
        return;
      }
    } catch (streamingError) {
      if (receivedText) {
        handlers.onDone({
          type: 'done',
          receipts: [],
          chunks_retrieved: 0,
          chunks_cited: 0,
          credits_remaining: null,
          unlimited: false,
        });
        return;
      }
      if (__DEV__) {
        console.log('Streaming failed, falling back to regular chat:', streamingError);
      }
      try {
        const res = await this.query(payload);
        const answer =
          res.answer?.trim() ||
          'Something went wrong. Please try again.';
        handlers.onText(answer);
        handlers.onDone({
          type: 'done',
          receipts: res.receipts ?? [],
          chunks_retrieved: res.chunks_retrieved ?? 0,
          chunks_cited: res.chunks_cited ?? 0,
          credits_remaining: res.credits_remaining ?? null,
          unlimited: res.unlimited ?? false,
        });
      } catch {
        handlers.onError('Something went wrong. Please try again.');
      }
    }
  },

  stream(
    payload: ChatQueryPayload,
    handlers: {
      onText: (text: string) => void;
      onDone: (meta: ChatStreamDone) => void;
      onError: (detail: string) => void;
    }
  ): Promise<void> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE_URL}/chat/stream`);
      xhr.setRequestHeader('Content-Type', 'application/json');

      void getStoredToken().then((token) => {
        if (token) {
          xhr.setRequestHeader('Authorization', `Bearer ${token}`);
        }

        let buffer = '';
        let lastProcessedIndex = 0;
        let doneReceived = false;
        let streamErrored = false;
        let receivedText = false;

        const processSseChunk = (chunk: string) => {
          buffer += chunk;
          const lines = buffer.split('\n');
          buffer = lines.pop() ?? '';

          for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            const payloadLine = line.slice(6).trim();
            if (!payloadLine || payloadLine === '[DONE]') continue;

            try {
              const data = JSON.parse(payloadLine) as {
                text?: string;
                type?: string;
                detail?: string;
                receipts?: ChatQueryResponse['receipts'];
                chunks_retrieved?: number;
                chunks_cited?: number;
                credits_remaining?: number | null;
                unlimited?: boolean;
                session_id?: string | null;
              };

              if (data.type === 'error') {
                if (!receivedText) {
                  streamErrored = true;
                  handlers.onError(data.detail ?? 'Stream error');
                }
                continue;
              }

              if (data.type === 'done') {
                doneReceived = true;
                handlers.onDone({
                  type: 'done',
                  receipts: data.receipts ?? [],
                  chunks_retrieved: data.chunks_retrieved ?? 0,
                  chunks_cited: data.chunks_cited ?? 0,
                  credits_remaining: data.credits_remaining ?? null,
                  unlimited: data.unlimited ?? false,
                  session_id: data.session_id ?? null,
                });
                continue;
              }

              if (data.text) {
                receivedText = true;
                handlers.onText(data.text);
              }
            } catch {
              /* partial JSON — wait for next chunk */
            }
          }
        };

        xhr.onprogress = () => {
          const newData = xhr.responseText.slice(lastProcessedIndex);
          lastProcessedIndex = xhr.responseText.length;
          if (newData) processSseChunk(newData);
        };

        xhr.onload = () => {
          const trailing = xhr.responseText.slice(lastProcessedIndex);
          if (trailing) processSseChunk(trailing);

          if (xhr.status >= 200 && xhr.status < 300) {
            if (streamErrored && !receivedText) {
              reject(new Error('Stream returned error event'));
              return;
            }
            if (!doneReceived) {
              if (receivedText) {
                handlers.onDone({
                  type: 'done',
                  receipts: [],
                  chunks_retrieved: 0,
                  chunks_cited: 0,
                  credits_remaining: null,
                  unlimited: false,
                });
                resolve();
                return;
              }
              reject(new Error('Stream ended without done event'));
              return;
            }
            resolve();
            return;
          }

          let detail = `Request failed (${xhr.status})`;
          try {
            const errBody = JSON.parse(xhr.responseText) as { detail?: string };
            if (errBody.detail) detail = errBody.detail;
          } catch {
            /* ignore */
          }
          if (xhr.status === 429 || detail.toLowerCase().includes('credit')) {
            handlers.onError(detail);
            resolve();
            return;
          }
          reject(new Error(detail));
        };

        xhr.onerror = () => reject(new Error('XHR streaming failed'));
        xhr.ontimeout = () => reject(new Error('XHR streaming timed out'));
        xhr.timeout = 90000;

        xhr.send(
          JSON.stringify({
            question: payload.question,
            ticker: payload.ticker,
            context_type: payload.contextType ?? null,
            context_data: payload.contextData ?? null,
            conversation_history: payload.conversationHistory ?? null,
            filing_type: payload.filingType ?? null,
            filing_id: payload.filingId ?? null,
            session_id: payload.sessionId ?? null,
          })
        );
      }).catch(reject);
    });
  },
};

export const companies = {
  async search(q: string): Promise<CompanySearchResult[]> {
    const { data } = await api.get<CompanySearchResult[]>('/companies/search', {
      params: { q },
    });
    return data;
  },

  async profile(ticker: string): Promise<CompanyProfile> {
    const { data } = await api.get<CompanyProfile>(`/companies/${ticker}/profile`);
    return data;
  },

  async earningsBrief(ticker: string): Promise<EarningsBrief> {
    const { data } = await api.get<EarningsBrief>(
      `/companies/${ticker}/earnings-brief`,
      { timeout: 120000 }
    );
    return data;
  },

  async transcriptDetail(ticker: string, transcriptId: string): Promise<TranscriptDetail> {
    const { data } = await api.get<TranscriptDetail>(
      `/companies/${ticker}/transcripts/${transcriptId}`
    );
    return data;
  },

  async filingDetail(
    ticker: string,
    filingId: string,
    highlight?: string
  ): Promise<FilingDetail> {
    const { data } = await api.get<FilingDetail>(
      `/companies/${ticker}/filings/${filingId}`,
      { params: highlight ? { highlight } : undefined }
    );
    return data;
  },

  async getDecisionSupport(ticker: string): Promise<DecisionSupportResponse> {
    const { data } = await api.get<DecisionSupportResponse>(
      `/companies/${ticker}/decision-support`,
      { timeout: 15000 }
    );
    return data;
  },

  async decisionSupport(ticker: string): Promise<DecisionSupportResponse> {
    const { data } = await api.post<DecisionSupportResponse>(
      `/companies/${ticker}/decision-support`,
      {},
      { timeout: 120000 }
    );
    return data;
  },

  async compare(tickers: string[]): Promise<CompanyComparisonResponse> {
    const { data } = await api.get<CompanyComparisonResponse>('/companies/compare', {
      params: { tickers: tickers.join(',') },
      timeout: 30000,
    });
    return data;
  },

  async compareAI(tickers: string[], question: string): Promise<CompareAIResponse> {
    const { data } = await api.post<CompareAIResponse>(
      '/companies/compare/ai',
      { tickers, question },
      { timeout: 90000 }
    );
    return data;
  },
};

export const thesis = {
  async get(ticker: string): Promise<InvestmentThesis> {
    const { data } = await api.get<InvestmentThesis>(`/thesis/${ticker}`);
    return data;
  },

  async save(
    ticker: string,
    payload: {
      why_own?: string | null;
      price_target?: number | null;
      key_assumptions?: string[];
      exit_conditions?: string | null;
      conviction_level?: number;
    }
  ): Promise<{ success: boolean; ticker: string }> {
    const { data } = await api.post<{ success: boolean; ticker: string }>(
      `/thesis/${ticker}`,
      payload
    );
    return data;
  },

  async remove(ticker: string): Promise<{ success: boolean }> {
    const { data } = await api.delete<{ success: boolean }>(`/thesis/${ticker}`);
    return data;
  },

  async analyze(ticker: string): Promise<ThesisAnalyzeResponse> {
    const { data } = await api.post<ThesisAnalyzeResponse>(
      `/thesis/${ticker}/analyze`,
      {},
      { timeout: 90000 }
    );
    return data;
  },
};

export const watchlist = {
  async list(): Promise<WatchlistItem[]> {
    const { data } = await api.get<WatchlistItem[]>('/watchlist');
    return data;
  },

  async status(ticker: string): Promise<{ ticker: string; on_watchlist: boolean }> {
    const { data } = await api.get(`/watchlist/${ticker}/status`);
    return data;
  },

  async add(ticker: string): Promise<{ ticker: string; on_watchlist: boolean }> {
    const { data } = await api.post('/watchlist', { ticker }, { timeout: 30000 });
    return data;
  },

  async remove(ticker: string): Promise<{ ticker: string; on_watchlist: boolean }> {
    const { data } = await api.delete(`/watchlist/${encodeURIComponent(ticker)}`);
    return data;
  },
};

export const notes = {
  async getForTarget(params: {
    alertId?: string;
    filingId?: string;
  }): Promise<NoteRecord | null> {
    const { data } = await api.get<NoteRecord | null>('/notes/by-target', {
      params: {
        alert_id: params.alertId,
        filing_id: params.filingId,
      },
    });
    return data;
  },

  async save(payload: {
    ticker: string;
    note_text: string;
    alert_id?: string;
    filing_id?: string;
  }): Promise<NoteRecord> {
    const { data } = await api.post<NoteRecord>('/notes', payload);
    return data;
  },

  async archive(): Promise<ArchiveSummary> {
    const { data } = await api.get<ArchiveSummary>('/notes/archive');
    return data;
  },
};

export const insider = {
  async transactions(ticker: string): Promise<InsiderActivityItem[]> {
    const { data } = await api.get<InsiderActivityItem[]>(`/insider/${ticker}/transactions`);
    return data;
  },

  async portfolioActivity(): Promise<InsiderActivityItem[]> {
    const { data } = await api.get<InsiderActivityItem[]>('/portfolio/insider-activity');
    return data;
  },
};

export const user = {
  async profile(): Promise<UserProfile> {
    const { data } = await api.get<UserProfile>('/user/profile');
    return data;
  },

  async applyReferral(referralCode: string): Promise<ApplyReferralResponse> {
    const { data } = await api.post<ApplyReferralResponse>('/user/referral', {
      referral_code: referralCode,
    });
    return data;
  },

  async getNotificationPreferences(): Promise<NotificationPreferencesResponse> {
    const { data } = await api.get<NotificationPreferencesResponse>(
      '/user/notification-preferences'
    );
    return data;
  },

  async updateNotificationPreferences(
    preferences: Record<string, boolean>
  ): Promise<NotificationPreferencesResponse> {
    const { data } = await api.patch<NotificationPreferencesResponse>(
      '/user/notification-preferences',
      { preferences }
    );
    return data;
  },
};

export const plaid = {
  async status(): Promise<{ connected: boolean }> {
    const { data } = await api.get<{ connected: boolean }>('/plaid/status');
    return data;
  },

  async createLinkToken(): Promise<{ link_token: string }> {
    const { data } = await api.post<{ link_token: string }>('/plaid/link-token');
    return data;
  },

  async exchangePublicToken(publicToken: string): Promise<{ success: boolean }> {
    const { data } = await api.post<{ success: boolean }>('/plaid/exchange', {
      public_token: publicToken,
    });
    return data;
  },
};

export const referral = {
  async getStats(): Promise<ReferralStats> {
    const { data } = await api.get<ReferralStats>('/referral/stats');
    return data;
  },

  async apply(code: string): Promise<{ success: boolean; referrer_id?: string }> {
    const { data } = await api.post<{ success: boolean; referrer_id?: string }>(
      '/referral/apply',
      { code: code.trim().toUpperCase() }
    );
    return data;
  },

  async getCode(): Promise<{ code: string; referral_link: string }> {
    const { data } = await api.get<{ code: string; referral_link: string }>('/referral/code');
    return data;
  },
};

export const subscriptions = {
  async applyReferral(referralCode: string): Promise<ApplyReferralResponse> {
    const { data } = await api.post<ApplyReferralResponse>('/subscriptions/apply-referral', {
      referral_code: referralCode,
    });
    return data;
  },

  async verifyAppleReceipt(
    receiptData: string,
    productId: string
  ): Promise<{ success: boolean; plan: string }> {
    const { data } = await api.post<{ success: boolean; plan: string }>(
      '/subscriptions/verify-apple-receipt',
      {
        receipt_data: receiptData,
        product_id: productId,
      }
    );
    return data;
  },

  async status(): Promise<{
    subscription_status: string;
    plan_type: string | null;
    trial_end: string | null;
    current_period_end: string | null;
    credits_remaining: number;
  }> {
    const { data } = await api.get('/subscriptions/status');
    return data;
  },

  async cancel(): Promise<{ status: string }> {
    const { data } = await api.post('/subscriptions/cancel');
    return data;
  },
};
