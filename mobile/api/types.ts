export interface AuthTokenResponse {
  access_token: string;
  user_id: string;
  token_type?: string;
  email_verified?: boolean;
}

export interface MeResponse {
  email: string;
  first_name: string | null;
  last_name: string | null;
  email_verified: boolean;
  subscription_status: string;
  plan_type: string | null;
  has_active_subscription: boolean;
  credits_remaining: number;
  referral_code: string | null;
  plaid_connected: boolean;
  created_at: string;
}

export interface ApplyReferralResponse {
  applied_discount_percentage?: number;
  platinum_access_granted?: boolean;
  skip_card_entry?: boolean;
  plan_type?: string;
  subscription_status?: string;
  message?: string;
  referral_created?: boolean;
  discount_applied?: boolean;
  discount_percentage?: number;
}

export interface RegisterPayload {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
}

export interface VerificationStatusResponse {
  email_verified: boolean;
}

export interface Holding {
  ticker: string;
  company_name: string | null;
  quantity: number | null;
  market_value: number | null;
  last_updated: string | null;
  last_filing_date: string | null;
  last_filing_type: string | null;
  material_changes_detected: boolean;
  unread_changes: boolean;
  latest_filing_alert_id: string | null;
  latest_filing_id: string | null;
  unread_alert_count: number;
  build_status: string | null;
  data_status?: string | null;
}

export interface FilingActivityItem {
  filing_id: string;
  filing_type: string | null;
  filed_at: string | null;
  material_changes_detected: boolean;
  unread_changes: boolean;
  alert_id: string | null;
}

export interface FilingDetail {
  filing_id: string;
  ticker: string;
  filing_type: string | null;
  filed_at: string | null;
  filing_text: string;
  receipts: Receipt[];
}

export interface AddCompanyResponse {
  status: string;
  ticker: string;
  estimated_minutes?: number;
}

export interface AlertListItem {
  id: string;
  ticker: string | null;
  filing_type: string | null;
  alert_type: string | null;
  summary: string | null;
  delivered_at: string | null;
  opened_at: string | null;
  is_read: boolean;
}

export interface AlertListResponse {
  items: AlertListItem[];
  page: number;
  page_size: number;
  total: number;
}

export interface Receipt {
  chunk_id: string;
  section_name: string;
  page_number: number;
  chunk_raw_text: string;
  sentence_text: string;
  sentence_char_start: number;
  sentence_char_end: number;
}

export interface AlertDetail {
  id: string;
  ticker: string | null;
  filing_type: string | null;
  alert_type: string | null;
  summary: string | null;
  old_text: string | null;
  new_text: string | null;
  delivered_at: string | null;
  opened_at: string | null;
  receipts: Receipt[];
}

export interface ChatQueryResponse {
  answer: string;
  receipts: Receipt[];
  chunks_retrieved: number;
  chunks_cited: number;
  ticker: string;
  question: string;
  credits_remaining: number | null;
  unlimited: boolean;
  days_before_earnings: number | null;
}

export interface CompanyProfile {
  ticker: string;
  company_name: string | null;
  cik_number: string | null;
  build_status: string;
  data_status?: string;
  last_filing_date: string | null;
  last_filing_type: string | null;
  material_changes_detected: boolean;
  unread_changes: boolean;
  latest_filing_alert_id: string | null;
  latest_filing_id: string | null;
  recent_filing_activity: FilingActivityItem[];
  recent_alerts: {
    id: string;
    alert_type: string | null;
    summary: string | null;
    delivered_at: string | null;
  }[];
  upcoming_earnings: string | null;
  filing_history: {
    id: string;
    filing_type: string | null;
    filed_at: string | null;
    processing_status: string;
    fiscal_period: string | null;
  }[];
  recent_transcripts: RecentTranscript[];
  insider_activity: InsiderActivityItem[];
  insider_sentiment: string | null;
}

export interface RecentTranscript {
  id: string;
  fiscal_quarter: string | null;
  fiscal_year: number | null;
  earnings_date: string | null;
  call_type: string;
}

export interface InsiderActivityItem {
  id: string;
  filer_name: string | null;
  filer_title: string | null;
  transaction_type: string;
  total_value: number | null;
  transaction_date: string | null;
  significance: string | null;
  summary: string | null;
}

export interface TranscriptTurn {
  speaker_name: string | null;
  speaker_title: string | null;
  section_name: string;
  text: string;
}

export interface TranscriptDetail {
  id: string;
  ticker: string;
  company_name: string | null;
  earnings_date: string | null;
  fiscal_quarter: string | null;
  fiscal_year: number | null;
  call_type: string;
  prepared_remarks: string;
  qa_section: string;
  turns: TranscriptTurn[];
}

export interface EarningsBrief {
  ticker: string;
  generated_at: string;
  cached: boolean;
  what_changed: { title: string; content: string };
  questions_to_answer: { title: string; content: string };
  key_metrics: { title: string; content: string };
}

export interface UserProfile {
  email: string;
  subscription_status: string;
  plan_type: string | null;
  credits_remaining: number;
  rollover_credits: number;
  referral_code: string | null;
  active_referral_count: number;
  discount_percentage: number;
  created_at: string;
}

export interface CompanySearchResult {
  ticker: string;
  company_name: string | null;
}

export interface MonitoredCompany {
  ticker: string;
  company_name: string | null;
  build_status: string;
  last_filing_date: string | null;
  last_filing_type: string | null;
  material_changes_detected: boolean;
}

export interface CreateSubscriptionResponse {
  subscription_id: string;
  trial_end: string | null;
  status: string;
  client_secret: string | null;
}
