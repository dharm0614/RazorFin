import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { TrendingDown, TrendingUp } from 'lucide-react-native';
import { companies } from '../api/client';
import type { CompanyProfile } from '../api/types';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from '../components/ui/PressableScale';
import { Timeline } from '../components/ui/Timeline';
import { AnimatedNumber } from '../components/ui/AnimatedNumber';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import { useTrial } from '../context/TrialContext';
import { formatFilingSubtext } from '../utils/filingActivity';

type ProfileParams = { ticker: string };

export function CompanyProfileScreen({
  route,
  navigation,
}: {
  route: { params: ProfileParams };
  navigation: {
    navigate: (screen: string, params?: object) => void;
    goBack: () => void;
  };
}) {
  const { ticker } = route.params;
  const { requireTrial } = useTrial();
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string | null>('alerts');
  const { prices } = useLiveStockPrices([ticker]);
  const stock = prices[ticker.toUpperCase()];

  useEffect(() => {
    (async () => {
      try {
        setProfile(await companies.profile(ticker));
      } catch {
        setProfile(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [ticker]);

  const openAlert = (alertId: string) => {
    navigation.navigate('AlertDetail', { alertId, ticker });
  };

  const openFiling = (filingId: string) => {
    navigation.navigate('FilingDetail', { ticker, filingId });
  };

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.accentGreen} />
      </View>
    );
  }

  if (!profile) {
    return (
      <View style={styles.centered}>
        <Text>Company not found</Text>
      </View>
    );
  }

  const earningsSoon =
    profile.upcoming_earnings &&
    profile.earnings_days_until != null &&
    profile.earnings_days_until <= 30;

  const filingRows = (profile.recent_filing_activity ?? []).slice(0, 3);

  const filingDateLabel = profile.last_filing_date
    ? new Date(profile.last_filing_date).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : '—';

  return (
    <ScrollView style={styles.container}>
      <View style={styles.hero}>
        <Text style={styles.name}>{profile.company_name}</Text>
        <Text style={styles.ticker}>{profile.ticker}</Text>
        {stock ? (
          <View style={styles.priceRow}>
            <AnimatedNumber
              value={stock.price}
              formatter={(n) => `$${n.toFixed(2)}`}
              style={styles.price}
            />
            <View style={styles.changeRow}>
              {stock.isUp ? (
                <TrendingUp size={16} color={colors.success} />
              ) : (
                <TrendingDown size={16} color={colors.danger} />
              )}
              <Text
                style={[
                  styles.change,
                  { color: stock.isUp ? colors.success : colors.danger },
                ]}
              >
                {stock.isUp ? '+' : '-'}
                {Math.abs(stock.changePercent).toFixed(1)}%
              </Text>
            </View>
          </View>
        ) : null}
      </View>

      <PressableScale
        style={[
          styles.statusBanner,
          profile.material_changes_detected ? styles.statusBannerWarn : styles.statusBannerOk,
        ]}
        onPress={
          profile.material_changes_detected && profile.latest_filing_alert_id
            ? () => openAlert(profile.latest_filing_alert_id!)
            : profile.latest_filing_id
              ? () => openFiling(profile.latest_filing_id!)
              : undefined
        }
      >
        <Text style={styles.statusBannerTitle}>
          {profile.material_changes_detected
            ? `Material changes detected in the ${profile.last_filing_type ?? 'filing'}`
            : 'Everything looks routine'}
        </Text>
        <Text style={styles.statusBannerSub}>
          {profile.material_changes_detected
            ? `Tap to see exactly what changed · ${filingDateLabel}`
            : `Last filing processed ${filingDateLabel}`}
        </Text>
      </PressableScale>

      {profile.is_foreign_filer ? (
        <View style={styles.foreignBanner}>
          <Text style={styles.foreignBannerText}>
            Foreign private issuer — files Form 20-F and 6-K with the SEC.
          </Text>
        </View>
      ) : null}

      {profile.since_you_added ? (
        <View style={styles.activityCard}>
          <Text style={styles.activityTitle}>Since You Added This</Text>
          {profile.since_you_added.empty_message ? (
            <Text style={styles.muted}>{profile.since_you_added.empty_message}</Text>
          ) : (
            <Timeline
              items={profile.since_you_added.items.map((item) => ({
                id: item.alert_id,
                title: item.summary ?? 'Material change detected',
                subtitle: `${item.filing_type ?? 'Filing'} · ${
                  item.filed_at
                    ? new Date(item.filed_at).toLocaleDateString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        year: 'numeric',
                      })
                    : '—'
                }`,
                dotColor: 'amber' as const,
                onPress: () => openAlert(item.alert_id),
              }))}
            />
          )}
        </View>
      ) : null}

      <View style={styles.activityCard}>
        <Text style={styles.activityTitle}>Recent filing activity</Text>
        {filingRows.length === 0 ? (
          <Text style={styles.muted}>No processed filings yet</Text>
        ) : (
          <Timeline
            items={filingRows.map((row) => ({
              id: row.filing_id,
              title: formatFilingSubtext(row.filing_type, row.filed_at) || 'Filing',
              subtitle: row.material_changes_detected ? 'Material changes detected' : 'No changes',
              dotColor: row.material_changes_detected ? 'amber' : 'green',
              onPress:
                row.material_changes_detected && row.alert_id
                  ? () => openAlert(row.alert_id!)
                  : () => openFiling(row.filing_id),
            }))}
          />
        )}
      </View>

      <Card
        title="Recent Alerts"
        open={expanded === 'alerts'}
        onPress={() => setExpanded(expanded === 'alerts' ? null : 'alerts')}
      >
        {profile.recent_alerts.length === 0 ? (
          <Text style={styles.muted}>No recent alerts</Text>
        ) : (
          profile.recent_alerts.map((a) => (
            <TouchableOpacity
              key={a.id}
              onPress={() => openAlert(a.id)}
              style={styles.alertTouchable}
            >
              <Text style={styles.listItem} numberOfLines={2}>
                {a.summary}
              </Text>
            </TouchableOpacity>
          ))
        )}
      </Card>

      <Card
        title="Upcoming Events"
        open={expanded === 'events'}
        onPress={() => setExpanded(expanded === 'events' ? null : 'events')}
      >
        <Text style={styles.listItem}>
          {profile.upcoming_earnings
            ? `Earnings: ${new Date(profile.upcoming_earnings).toLocaleDateString()}`
            : 'No earnings date on file'}
        </Text>
      </Card>

      <Card
        title="Filing History"
        open={expanded === 'filings'}
        onPress={() => setExpanded(expanded === 'filings' ? null : 'filings')}
      >
        {profile.filing_history.length === 0 ? (
          <Text style={styles.muted}>No filings on file</Text>
        ) : (
          <Timeline
            expandable
            items={profile.filing_history.map((f) => ({
              id: f.id,
              title: f.filing_type ?? 'Filing',
              subtitle: f.filed_at
                ? new Date(f.filed_at).toLocaleDateString(undefined, {
                    month: 'short',
                    day: 'numeric',
                    year: 'numeric',
                  })
                : '—',
              preview: undefined,
              dotColor: 'green' as const,
              onPress: () => {
                if (!requireTrial(() => openFiling(f.id))) return;
              },
            }))}
          />
        )}
      </Card>

      <Card
        title="Earnings Call Transcripts"
        open={expanded === 'transcripts'}
        onPress={() => setExpanded(expanded === 'transcripts' ? null : 'transcripts')}
      >
        {(profile.recent_transcripts ?? []).length === 0 ? (
          <Text style={styles.muted}>No transcripts indexed yet</Text>
        ) : (
          profile.recent_transcripts.map((t) => (
            <TouchableOpacity
              key={t.id}
              style={styles.linkRow}
              onPress={() =>
                navigation.navigate('TranscriptDetail', {
                  ticker,
                  transcriptId: t.id,
                })
              }
            >
              <Text style={styles.linkRowText}>
                {t.fiscal_quarter ?? 'Call'} {t.fiscal_year ?? ''} ·{' '}
                {t.earnings_date
                  ? new Date(t.earnings_date).toLocaleDateString()
                  : t.call_type}
              </Text>
            </TouchableOpacity>
          ))
        )}
      </Card>

      <Card
        title="Insider Activity"
        open={expanded === 'insider'}
        onPress={() => setExpanded(expanded === 'insider' ? null : 'insider')}
      >
        {profile.insider_summary_90d ? (
          <Text style={styles.insiderSummary}>
            In the last 90 days insiders bought{' '}
            {Math.round(profile.insider_summary_90d.bought_shares).toLocaleString()} shares worth $
            {Math.round(profile.insider_summary_90d.bought_value).toLocaleString()} and sold{' '}
            {Math.round(profile.insider_summary_90d.sold_shares).toLocaleString()} shares worth $
            {Math.round(profile.insider_summary_90d.sold_value).toLocaleString()}.
          </Text>
        ) : null}

        {(profile.insider_timeline ?? []).length > 0 ? (
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            style={styles.timelineScroll}
            contentContainerStyle={styles.timelineContent}
          >
            {(profile.insider_timeline ?? []).map((item) => {
              const val = item.total_value ?? 0;
              const size = Math.min(28, Math.max(10, 10 + Math.sqrt(val) / 800));
              const isBuy = item.transaction_type === 'Buy';
              const color = item.is_plan
                ? colors.textSecondary
                : isBuy
                  ? colors.success
                  : colors.danger;
              return (
                <View key={item.id} style={styles.timelineDotWrap}>
                  <View
                    style={[
                      styles.timelineDot,
                      {
                        width: size,
                        height: size,
                        borderRadius: size / 2,
                        backgroundColor: color,
                      },
                    ]}
                  />
                </View>
              );
            })}
          </ScrollView>
        ) : null}

        {(profile.insider_activity ?? []).length === 0 ? (
          <Text style={styles.muted}>No significant insider trades on file</Text>
        ) : (
          profile.insider_activity.map((item) => {
            const isBuy = item.transaction_type === 'Buy';
            return (
              <PressableScale
                key={item.id}
                style={styles.insiderRow}
                onPress={() =>
                  Alert.alert(
                    item.filer_name ?? 'Insider transaction',
                    [
                      item.filer_title,
                      item.summary,
                      item.transaction_date
                        ? new Date(item.transaction_date).toLocaleDateString()
                        : null,
                    ]
                      .filter(Boolean)
                      .join('\n\n')
                  )
                }
              >
                <View
                  style={[
                    styles.insiderDot,
                    {
                      backgroundColor: item.is_plan
                        ? colors.textSecondary
                        : isBuy
                          ? colors.success
                          : colors.danger,
                    },
                  ]}
                />
                <View style={styles.insiderBody}>
                  <Text style={styles.insiderName}>
                    {item.filer_name}
                    {item.filer_title ? ` · ${item.filer_title}` : ''}
                  </Text>
                  <Text style={styles.insiderAction}>
                    {item.is_plan
                      ? '10b5-1 plan'
                      : isBuy
                        ? 'Open market purchase'
                        : 'Open market sale'}{' '}
                    · {item.shares_amount?.toLocaleString() ?? '—'} shares @ $
                    {item.price_per_share?.toFixed(2) ?? '—'} · $
                    {item.total_value != null
                      ? item.total_value.toLocaleString(undefined, { maximumFractionDigits: 0 })
                      : '—'}
                  </Text>
                  <Text style={styles.insiderDate}>
                    {item.transaction_date
                      ? new Date(item.transaction_date).toLocaleDateString()
                      : '—'}
                  </Text>
                </View>
              </PressableScale>
            );
          })
        )}
      </Card>

      {earningsSoon && (
        <TouchableOpacity
          style={styles.briefBtn}
          onPress={() => navigation.navigate('EarningsBrief', { ticker })}
        >
          <Text style={styles.briefBtnText}>
            Pre-Earnings Brief
            {profile.earnings_days_until != null
              ? ` · Earnings in ${profile.earnings_days_until} day${profile.earnings_days_until === 1 ? '' : 's'}`
              : ''}
          </Text>
        </TouchableOpacity>
      )}

      <PressableScale
        style={styles.askAiBtn}
        onPress={() => {
          if (
            !requireTrial(() =>
              navigation.navigate('Chat', {
                ticker,
                autoFocus: true,
              })
            )
          ) {
            return;
          }
        }}
      >
        <Text style={styles.askAiBtnText}>Ask AI</Text>
      </PressableScale>
    </ScrollView>
  );
}

function Card({
  title,
  open,
  onPress,
  children,
}: {
  title: string;
  open: boolean;
  onPress: () => void;
  children: React.ReactNode;
}) {
  return (
    <View style={styles.card}>
      <TouchableOpacity onPress={onPress}>
        <Text style={styles.cardTitle}>
          {title} {open ? '▼' : '▶'}
        </Text>
      </TouchableOpacity>
      {open && <View style={{ marginTop: 8 }}>{children}</View>}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background, padding: spacing.base },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: colors.background },
  hero: { marginBottom: spacing.base },
  ticker: { fontSize: 16, fontWeight: '700', color: colors.accentGreen, marginTop: 4 },
  name: { fontSize: 24, fontWeight: '700', color: colors.textPrimary },
  priceRow: { flexDirection: 'row', alignItems: 'baseline', gap: spacing.md, marginTop: spacing.sm },
  price: { fontSize: 32, fontWeight: '700', color: colors.textPrimary },
  changeRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  change: { fontSize: 16, fontWeight: '600' },
  statusBanner: {
    borderRadius: radius.md,
    padding: spacing.base,
    marginBottom: spacing.base,
    borderWidth: 1,
  },
  statusBannerOk: {
    backgroundColor: 'rgba(0, 210, 106, 0.08)',
    borderColor: 'rgba(0, 210, 106, 0.25)',
  },
  statusBannerWarn: {
    backgroundColor: 'rgba(255, 184, 0, 0.1)',
    borderColor: 'rgba(255, 184, 0, 0.35)',
  },
  statusBannerTitle: { fontSize: 16, fontWeight: '700', color: colors.textPrimary },
  statusBannerSub: { ...typography.caption, marginTop: 4, lineHeight: 18 },
  foreignBanner: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.base,
    borderWidth: 1,
    borderColor: colors.border,
  },
  foreignBannerText: { fontSize: 13, lineHeight: 18, color: colors.textSecondary },
  activityCard: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  activityTitle: { fontWeight: '700', fontSize: 18, marginBottom: spacing.sm, color: colors.textPrimary },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  cardTitle: { fontWeight: '700', fontSize: 16, color: colors.textPrimary },
  listItem: { fontSize: 14, marginBottom: 8, color: colors.textSecondary, lineHeight: 20 },
  alertTouchable: { marginBottom: 4 },
  muted: { color: colors.textSecondary, fontSize: 14, lineHeight: 20 },
  briefBtn: {
    backgroundColor: colors.accentGreen,
    padding: spacing.base,
    borderRadius: radius.md,
    alignItems: 'center',
    marginTop: spacing.sm,
  },
  briefBtnText: { color: colors.background, fontWeight: '700', fontSize: 16 },
  askAiBtn: {
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.accentGreen,
    padding: spacing.base,
    borderRadius: radius.md,
    alignItems: 'center',
    marginTop: spacing.sm,
    marginBottom: spacing['2xl'],
  },
  askAiBtnText: { color: colors.accentGreen, fontWeight: '700', fontSize: 16 },
  linkRow: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: colors.border },
  linkRowText: { fontSize: 15, fontWeight: '600', color: colors.accentGreen },
  sentimentPill: {
    alignSelf: 'flex-start',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    marginBottom: 12,
  },
  sentimentText: { fontWeight: '700', fontSize: 13, textTransform: 'capitalize' },
  insiderRow: { flexDirection: 'row', marginBottom: 14, alignItems: 'flex-start' },
  insiderDot: { width: 12, height: 12, borderRadius: 6, marginTop: 5, marginRight: 10 },
  insiderBody: { flex: 1 },
  insiderName: { fontSize: 14, fontWeight: '600', color: colors.textPrimary },
  insiderAction: { fontSize: 14, fontWeight: '500', color: colors.textSecondary, marginTop: 4 },
  insiderDate: { fontSize: 12, color: colors.textSecondary, marginTop: 4 },
  insiderSummary: { fontSize: 14, lineHeight: 20, color: colors.textSecondary, marginBottom: 12 },
  timelineScroll: { marginBottom: 12 },
  timelineContent: { alignItems: 'center', paddingVertical: 8, gap: 6 },
  timelineDotWrap: { marginHorizontal: 3 },
  timelineDot: { opacity: 0.9 },
});
