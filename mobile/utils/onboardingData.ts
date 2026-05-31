import { alerts, companies, portfolio } from '../api/client';
import type { Holding } from '../api/types';
import {
  ONBOARDING_DEMO_HOLDINGS_FALLBACK,
  ONBOARDING_DEMO_NAMES,
  ONBOARDING_DEMO_TICKERS,
} from '../constants/onboardingDemo';

export type OnboardingMode = 'plaid' | 'demo';

export interface OnboardingTeaser {
  ticker: string;
  company_name: string;
  filing_type: string | null;
  filed_at: string | null;
  material_changes: boolean;
  filing_excerpt: string;
  highlight_start: number;
  highlight_end: number;
  latest_filing_id: string | null;
  latest_filing_alert_id: string | null;
}

export interface OnboardingPortfolioData {
  mode: OnboardingMode;
  holdings: Holding[];
  teaser: OnboardingTeaser;
}

const FALLBACK_EXCERPT =
  'Management noted a revision to revenue recognition policies in Note 2 of the consolidated financial statements, ' +
  'reflecting updated guidance on contract modifications with customers during the reporting period.';

function fallbackTeaser(holding: Holding): OnboardingTeaser {
  const idx = FALLBACK_EXCERPT.indexOf('revision to revenue recognition');
  const start = idx >= 0 ? idx : 0;
  const end = idx >= 0 ? idx + 'revision to revenue recognition'.length : 40;
  return {
    ticker: holding.ticker,
    company_name: holding.company_name ?? holding.ticker,
    filing_type: holding.last_filing_type,
    filed_at: holding.last_filing_date,
    material_changes: holding.material_changes_detected,
    filing_excerpt: FALLBACK_EXCERPT,
    highlight_start: start,
    highlight_end: end,
    latest_filing_id: holding.latest_filing_id,
    latest_filing_alert_id: holding.latest_filing_alert_id,
  };
}

async function loadDemoHoldings(): Promise<Holding[]> {
  const results = await Promise.allSettled(
    ONBOARDING_DEMO_TICKERS.map(async (ticker) => {
      const profile = await companies.profile(ticker);
      return {
        ticker: profile.ticker,
        company_name: profile.company_name ?? ONBOARDING_DEMO_NAMES[ticker],
        quantity: null,
        market_value: null,
        last_updated: null,
        last_filing_date: profile.last_filing_date,
        last_filing_type: profile.last_filing_type,
        material_changes_detected: profile.material_changes_detected,
        unread_changes: profile.unread_changes,
        latest_filing_alert_id: profile.latest_filing_alert_id,
        latest_filing_id: profile.latest_filing_id,
        unread_alert_count: 0,
        build_status: profile.build_status,
      } satisfies Holding;
    })
  );

  const loaded = results
    .filter((r) => r.status === 'fulfilled')
    .map((r) => (r as PromiseFulfilledResult<Holding>).value);

  return loaded.length > 0 ? loaded : ONBOARDING_DEMO_HOLDINGS_FALLBACK;
}

async function buildTeaser(holdings: Holding[]): Promise<OnboardingTeaser> {
  const yellow = holdings.find((h) => h.material_changes_detected);
  const target = yellow ?? holdings[0];
  if (!target) {
    return fallbackTeaser(ONBOARDING_DEMO_HOLDINGS_FALLBACK[0]);
  }

  try {
    if (target.material_changes_detected && target.latest_filing_alert_id) {
      const alert = await alerts.detail(target.latest_filing_alert_id);
      const text = alert.new_text ?? alert.summary ?? '';
      const sentence = alert.receipts[0]?.sentence_text?.trim();
      if (text && sentence) {
        const idx = text.indexOf(sentence);
        if (idx >= 0) {
          return {
            ticker: target.ticker,
            company_name: target.company_name ?? target.ticker,
            filing_type: alert.filing_type ?? target.last_filing_type,
            filed_at: target.last_filing_date,
            material_changes: true,
            filing_excerpt: text.slice(0, 800),
            highlight_start: idx,
            highlight_end: idx + sentence.length,
            latest_filing_id: target.latest_filing_id,
            latest_filing_alert_id: target.latest_filing_alert_id,
          };
        }
      }
    }

    if (target.latest_filing_id) {
      const filing = await companies.filingDetail(target.ticker, target.latest_filing_id);
      const text = filing.filing_text.slice(0, 800);
      const receipt = filing.receipts[0];
      if (receipt) {
        const sentence = receipt.sentence_text?.trim();
        const idx = sentence ? text.indexOf(sentence) : -1;
        if (idx >= 0 && sentence) {
          return {
            ticker: target.ticker,
            company_name: target.company_name ?? target.ticker,
            filing_type: filing.filing_type ?? target.last_filing_type,
            filed_at: filing.filed_at ?? target.last_filing_date,
            material_changes: target.material_changes_detected,
            filing_excerpt: text,
            highlight_start: idx,
            highlight_end: idx + sentence.length,
            latest_filing_id: target.latest_filing_id,
            latest_filing_alert_id: target.latest_filing_alert_id,
          };
        }
      }
    }
  } catch {
    /* use fallback below */
  }

  return fallbackTeaser(target);
}

export async function loadOnboardingPortfolio(
  mode: OnboardingMode
): Promise<OnboardingPortfolioData> {
  const holdings =
    mode === 'plaid'
      ? await portfolio.holdings()
      : await loadDemoHoldings();

  const sorted = [...holdings].sort((a, b) => {
    if (a.material_changes_detected !== b.material_changes_detected) {
      return a.material_changes_detected ? -1 : 1;
    }
    return a.ticker.localeCompare(b.ticker);
  });

  const teaser = await buildTeaser(sorted.length > 0 ? sorted : ONBOARDING_DEMO_HOLDINGS_FALLBACK);

  return {
    mode,
    holdings: sorted.length > 0 ? sorted : ONBOARDING_DEMO_HOLDINGS_FALLBACK,
    teaser,
  };
}
