export type NotificationPreferenceKey =
  | 'filing_alert'
  | 'pre_earnings_brief'
  | 'earnings_aftermath'
  | 'insider_activity'
  | 'earnings_date_reminder'
  | 'weekly_portfolio_digest'
  | 'price_target_change'
  | 'analyst_rating_change'
  | 'institutional_ownership_change';

export type NotificationPreferences = Record<NotificationPreferenceKey, boolean>;

export const DEFAULT_NOTIFICATION_PREFERENCES: NotificationPreferences = {
  filing_alert: true,
  pre_earnings_brief: true,
  earnings_aftermath: true,
  insider_activity: true,
  earnings_date_reminder: true,
  weekly_portfolio_digest: true,
  price_target_change: true,
  analyst_rating_change: true,
  institutional_ownership_change: true,
};

export const NOTIFICATION_SECTIONS: {
  title: string;
  items: { key: NotificationPreferenceKey; label: string }[];
}[] = [
  {
    title: 'Critical',
    items: [
      { key: 'filing_alert', label: 'Filing alerts' },
      { key: 'pre_earnings_brief', label: 'Pre-earnings brief ready' },
      { key: 'earnings_aftermath', label: 'Earnings aftermath ready' },
    ],
  },
  {
    title: 'Important',
    items: [
      { key: 'insider_activity', label: 'Insider activity' },
      { key: 'earnings_date_reminder', label: 'Earnings date reminder' },
    ],
  },
  {
    title: 'Digest',
    items: [
      { key: 'weekly_portfolio_digest', label: 'Weekly portfolio digest' },
    ],
  },
  {
    title: 'Market signals',
    items: [
      { key: 'price_target_change', label: 'Price target changes' },
      { key: 'analyst_rating_change', label: 'Analyst rating changes' },
      { key: 'institutional_ownership_change', label: 'Institutional ownership changes' },
    ],
  },
];

export function mergeNotificationPreferences(
  raw?: Partial<NotificationPreferences> | null
): NotificationPreferences {
  return { ...DEFAULT_NOTIFICATION_PREFERENCES, ...raw };
}
