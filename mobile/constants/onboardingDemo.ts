import type { Holding } from '../api/types';

/** Explore-without-connecting demo portfolio tickers. */
export const ONBOARDING_DEMO_TICKERS = ['AAPL', 'TSLA', 'MSFT', 'NVDA', 'GOOGL'] as const;

export const ONBOARDING_DEMO_NAMES: Record<string, string> = {
  AAPL: 'Apple Inc.',
  TSLA: 'Tesla, Inc.',
  MSFT: 'Microsoft Corporation',
  NVDA: 'NVIDIA Corporation',
  GOOGL: 'Alphabet Inc.',
};

/** Fallback holdings when API is unavailable during onboarding. */
export const ONBOARDING_DEMO_HOLDINGS_FALLBACK: Holding[] = [
  {
    ticker: 'AAPL',
    company_name: 'Apple Inc.',
    quantity: null,
    market_value: null,
    last_updated: null,
    last_filing_date: new Date(Date.now() - 14 * 86400000).toISOString(),
    last_filing_type: '10-Q',
    material_changes_detected: false,
    unread_changes: false,
    latest_filing_alert_id: null,
    latest_filing_id: null,
    unread_alert_count: 0,
    build_status: 'ready',
  },
  {
    ticker: 'TSLA',
    company_name: 'Tesla, Inc.',
    quantity: null,
    market_value: null,
    last_updated: null,
    last_filing_date: new Date(Date.now() - 10 * 86400000).toISOString(),
    last_filing_type: '8-K',
    material_changes_detected: true,
    unread_changes: true,
    latest_filing_alert_id: null,
    latest_filing_id: null,
    unread_alert_count: 0,
    build_status: 'ready',
  },
  {
    ticker: 'MSFT',
    company_name: 'Microsoft Corporation',
    quantity: null,
    market_value: null,
    last_updated: null,
    last_filing_date: new Date(Date.now() - 21 * 86400000).toISOString(),
    last_filing_type: '10-K',
    material_changes_detected: false,
    unread_changes: false,
    latest_filing_alert_id: null,
    latest_filing_id: null,
    unread_alert_count: 0,
    build_status: 'ready',
  },
  {
    ticker: 'NVDA',
    company_name: 'NVIDIA Corporation',
    quantity: null,
    market_value: null,
    last_updated: null,
    last_filing_date: new Date(Date.now() - 7 * 86400000).toISOString(),
    last_filing_type: '10-Q',
    material_changes_detected: false,
    unread_changes: false,
    latest_filing_alert_id: null,
    latest_filing_id: null,
    unread_alert_count: 0,
    build_status: 'ready',
  },
  {
    ticker: 'GOOGL',
    company_name: 'Alphabet Inc.',
    quantity: null,
    market_value: null,
    last_updated: null,
    last_filing_date: new Date(Date.now() - 18 * 86400000).toISOString(),
    last_filing_type: '10-Q',
    material_changes_detected: false,
    unread_changes: false,
    latest_filing_alert_id: null,
    latest_filing_id: null,
    unread_alert_count: 0,
    build_status: 'ready',
  },
];

export const ONBOARDING_SYNC_MESSAGES = [
  'Finding your holdings.',
  'Checking recent SEC filings for your companies.',
  'Loading filing history.',
  'Analyzing recent changes.',
] as const;

export const ONBOARDING_SUBSCRIBER_COUNT = '2,400+';
