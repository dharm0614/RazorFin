import axios, { AxiosInstance } from 'axios';
import * as SecureStore from 'expo-secure-store';

import { API_BASE_URL } from '../config';
import { navigateToLogin } from '../navigation/navigationRef';
import type {
  ApplyReferralResponse,
  AddCompanyResponse,
  AlertDetail,
  AlertListResponse,
  AuthTokenResponse,
  ChatQueryResponse,
  CompanyProfile,
  CompanySearchResult,
  CreateSubscriptionResponse,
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

export const chat = {
  async query(
    question: string,
    ticker: string,
    filingType?: string | null,
    filingId?: string | null
  ): Promise<ChatQueryResponse> {
    const { data } = await api.post<ChatQueryResponse>('/chat/query', {
      question,
      ticker,
      filing_type: filingType ?? null,
      filing_id: filingId ?? null,
    });
    return data;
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
      `/companies/${ticker}/earnings-brief`
    );
    return data;
  },

  async transcriptDetail(ticker: string, transcriptId: string): Promise<TranscriptDetail> {
    const { data } = await api.get<TranscriptDetail>(
      `/companies/${ticker}/transcripts/${transcriptId}`
    );
    return data;
  },

  async filingDetail(ticker: string, filingId: string): Promise<FilingDetail> {
    const { data } = await api.get<FilingDetail>(
      `/companies/${ticker}/filings/${filingId}`
    );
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

export const subscriptions = {
  async applyReferral(referralCode: string): Promise<ApplyReferralResponse> {
    const { data } = await api.post<ApplyReferralResponse>('/subscriptions/apply-referral', {
      referral_code: referralCode,
    });
    return data;
  },

  async create(
    planType: 'gold' | 'platinum',
    stripePaymentMethodId?: string,
    referralCode?: string
  ): Promise<CreateSubscriptionResponse> {
    const { data } = await api.post<CreateSubscriptionResponse>('/subscriptions/create', {
      plan_type: planType,
      stripe_payment_method_id: stripePaymentMethodId,
      referral_code: referralCode,
    });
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
