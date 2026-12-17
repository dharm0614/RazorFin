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

export interface ReferralStats {
  code: string;
  referral_link: string;
  total_referrals: number;
  completed_referrals: number;
  pending_referrals: number;
  months_credited: number;
  months_available: number;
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

export interface NotificationPreferencesResponse {
  preferences: Record<string, boolean>;
}

export interface RegisterPayload {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  agreed_to_terms: boolean;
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
  change_summary?: string | null;
  conviction_level?: number | null;
}

export interface CompanyComparisonEntry {
  name: string;
  sector: string | null;
  market_cap: number | null;
  current_price: number | null;
  price_change: number | null;
  financials: {
    revenue?: number | null;
    net_income?: number | null;
    gross_margin?: number | null;
    operating_margin?: number | null;
    revenue_growth_yoy?: number | null;
  };
  valuation: {
    pe_ratio?: number | null;
    roe?: number | null;
    roic?: number | null;
    debt_to_equity?: number | null;
  };
  insider_activity: {
    buys_90d: number;
    sells_90d: number;
    buy_value: number;
    sell_value: number;
    sentiment: 'bullish' | 'bearish' | 'neutral';
  };
  filing: {
    last_filing_type: string | null;
    last_filing_date: string | null;
    has_material_changes: boolean;
  };
  earnings: {
    avg_surprise_percent: number | null;
    quarters_tracked: number;
  };
}

export interface CompanyComparisonResponse {
  tickers: string[];
  comparison: Record<string, CompanyComparisonEntry>;
  generated_at: string;
}

export interface CompareAIResponse {
  answer: string;
  comparison_data: CompanyComparisonResponse;
}

export interface InvestmentThesis {
  exists: boolean;
  ticker: string;
  why_own?: string | null;
  price_target?: number | null;
  key_assumptions?: string[];
  exit_conditions?: string | null;
  conviction_level?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ThesisAnalyzeResponse {
  analysis: string;
  alignment: 'supports' | 'challenges' | 'neutral';
  ticker: string;
  changes_analyzed: number;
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
  filing_id?: string;
  transcript_id?: string;
  ticker?: string;
  source_type?: string;
  section_name: string;
  page_number: number;
  chunk_raw_text: string;
  sentence_text: string;
  sentence_char_start: number;
  sentence_char_end: number;
  char_start?: number | null;
  char_end?: number | null;
}

export interface TranscriptContentChunk {
  text: string;
  section: string;
  index: number;
  speaker_name?: string | null;
  char_start?: number | null;
  char_end?: number | null;
}

export interface TranscriptContent {
  transcript_id: string;
  ticker: string;
  company_name: string | null;
  earnings_date: string | null;
  fiscal_quarter?: string | null;
  fiscal_year?: number | null;
  call_type?: string | null;
  body_text: string;
  prepared_remarks: string;
  qa_section: string;
  chunks: TranscriptContentChunk[];
  highlight_section?: string | null;
}

export interface FilingContentChunk {
  text: string;
  section: string;
  index: number;
  char_start?: number | null;
  char_end?: number | null;
}

export interface FilingContent {
  filing_id: string;
  ticker: string;
  company_name: string | null;
  filing_type: string | null;
  filed_at: string | null;
  period_of_report?: string | null;
  filing_text: string;
  chunks: FilingContentChunk[];
  highlight_section?: string | null;
}

export interface AlertDetail {
  id: string;
  ticker: string | null;
  company_name?: string | null;
  filing_type: string | null;
  section_name?: string | null;
  alert_type: string | null;
  summary: string | null;
  change_summary?: string | null;
  old_text: string | null;
  new_text: string | null;
  filed_at?: string | null;
  delivered_at: string | null;
  opened_at: string | null;
  receipts: Receipt[];
  filing_id?: string | null;
  diff_ops?: { type: string; text: string }[];
}

export interface PortfolioPulse {
  total_companies: number;
  filed_recently: number;
  material_changes: number;
  upcoming_earnings: number;
}

export interface EarningsCalendarItem {
  ticker: string;
  company_name: string | null;
  earnings_date: string;
  days_until: number;
  brief_available: boolean;
}

export interface SinceAddedItem {
  alert_id: string;
  filing_id: string | null;
  filing_type: string | null;
  filed_at: string | null;
  summary: string | null;
  has_note?: boolean;
  note_text?: string | null;
}

export interface SinceAddedSection {
  date_added: string;
  items: SinceAddedItem[];
}

export interface InsiderSummary90d {
  bought_shares: number;
  bought_value: number;
  sold_shares: number;
  sold_value: number;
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
  session_id?: string | null;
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
  insider_timeline?: InsiderActivityItem[];
  insider_summary_90d?: InsiderSummary90d;
  since_you_added?: SinceAddedSection | null;
  is_foreign_filer?: boolean;
  earnings_days_until?: number | null;
  is_on_watchlist?: boolean;
  earnings_aftermath?: EarningsAftermathSection | null;
  decision_support_cached_at?: string | null;
  decision_support?: DecisionSupportAnalysis | null;
}

export interface DecisionSupportSignal {
  signal: string;
  source_filing_id: string;
  filing_type: string;
  date: string;
}

export interface DecisionSupportAnalysis {
  going_well: DecisionSupportSignal[];
  watch_for: DecisionSupportSignal[];
  insider_activity: {
    summary: string;
    net_sentiment: string;
    transactions: {
      name: string;
      role: string;
      type: string;
      shares: number;
      value: number;
      date: string;
    }[];
  };
}

export interface DecisionSupportResponse {
  ticker: string;
  analysis: DecisionSupportAnalysis;
  generated_at: string;
  cached: boolean;
}

export interface EarningsAftermathItem {
  what_was_guided?: string;
  what_happened?: string;
  change?: string;
  significance?: string;
  section?: string;
  source_filing_id: string;
  verdict?: string;
}

export interface EarningsAftermathSection {
  promises_vs_reality: EarningsAftermathItem[];
  tone_changes: EarningsAftermathItem[];
  filing_changes_after_call: EarningsAftermathItem[];
  generated_at: string;
  transcript_id: string;
}

export interface WatchlistItem {
  ticker: string;
  company_name: string | null;
  added_at: string;
  last_filing_date: string | null;
  last_filing_type: string | null;
  material_changes_detected: boolean;
  unread_changes: boolean;
  latest_filing_alert_id: string | null;
  latest_filing_id: string | null;
  change_summary?: string | null;
  build_status: string | null;
  data_status?: string | null;
}

export interface NoteRecord {
  id: string;
  alert_id: string | null;
  filing_id: string | null;
  ticker: string;
  note_text: string;
  created_at: string;
  updated_at: string;
}

export interface ArchiveEvent {
  alert_id: string | null;
  filing_id: string | null;
  filing_type: string | null;
  filed_at: string | null;
  summary: string | null;
  note: NoteRecord | null;
}

export interface ArchiveCompany {
  ticker: string;
  company_name: string | null;
  date_added: string;
  events: ArchiveEvent[];
}

export interface ArchiveSummary {
  companies_monitored: number;
  monitoring_since: string;
  notes_count: number;
  archive_months: number;
  companies: ArchiveCompany[];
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
  shares_amount?: number | null;
  price_per_share?: number | null;
  transaction_date: string | null;
  significance: string | null;
  summary: string | null;
  is_plan?: boolean;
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

export interface EarningsBriefSection {
  title: string;
  content: string;
  receipts?: Receipt[];
}

export interface EarningsBrief {
  ticker: string;
  generated_at: string;
  earnings_date?: string | null;
  cached: boolean;
  sections: EarningsBriefSection[];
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
