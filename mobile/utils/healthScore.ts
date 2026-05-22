import { colors } from '../constants/theme';

/** Matches backend HEALTH_SCORE_DISCLAIMER — show wherever a health score is displayed. */
export const HEALTH_SCORE_DISCLAIMER =
  'Health scores reflect signals from official SEC regulatory filings. This is not investment advice. Always consult a qualified financial adviser before making investment decisions.';

/** Plain-English portfolio health label (matches backend). */
export function healthLabel(score: number | null | undefined): string {
  if (score == null || Number.isNaN(score)) return '—';
  if (score >= 85) return 'Strong';
  if (score >= 70) return 'Stable';
  if (score >= 55) return 'Watch';
  if (score >= 40) return 'Caution';
  return 'Alert';
}

/** Resolve display color from API token or numeric score. */
export function healthColor(
  score: number | null | undefined,
  colorToken?: string | null
): string {
  if (colorToken?.startsWith('#')) {
    return colorToken;
  }
  if (colorToken) {
    switch (colorToken) {
      case 'green':
        return colors.success;
      case 'light_green':
        return '#4ade80';
      case 'yellow':
        return colors.warning;
      case 'orange':
        return '#f97316';
      case 'red':
        return colors.danger;
      default:
        break;
    }
  }
  if (score == null || Number.isNaN(score)) return colors.textTertiary;
  if (score >= 85) return colors.success;
  if (score >= 70) return '#4ade80';
  if (score >= 55) return colors.warning;
  if (score >= 40) return '#f97316';
  return colors.danger;
}

export type HealthSentiment = 'positive' | 'negative' | 'neutral';

export function sentimentColor(sentiment: string): string {
  switch (sentiment) {
    case 'positive':
      return colors.success;
    case 'negative':
      return colors.danger;
    default:
      return colors.textSecondary;
  }
}
