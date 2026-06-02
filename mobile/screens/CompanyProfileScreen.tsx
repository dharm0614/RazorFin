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
import { companies } from '../api/client';
import type { CompanyProfile, FilingActivityItem } from '../api/types';
import { COLORS } from '../config';
import { FilingActivityIndicator } from '../components/FilingActivityIndicator';
import { PressableScale } from '../components/ui/PressableScale';
import { Ionicons } from '@expo/vector-icons';
import { useTrial } from '../context/TrialContext';
import {
  UNREAD_BADGE_COLOR,
  filingActivityDotColor,
  filingActivityLabel,
  filingActivityStatus,
  formatFilingSubtext,
} from '../utils/filingActivity';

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
        <ActivityIndicator size="large" color={COLORS.primary} />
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

  return (
    <ScrollView style={styles.container}>
      <Text style={styles.ticker}>{profile.ticker}</Text>
      <Text style={styles.name}>{profile.company_name}</Text>

      {profile.is_foreign_filer ? (
        <View style={styles.foreignBanner}>
          <Ionicons name="information-circle-outline" size={18} color={COLORS.primary} />
          <Text style={styles.foreignBannerText}>
            This company files with the SEC as a foreign private issuer using Form 20-F and 6-K.
          </Text>
        </View>
      ) : null}

      {profile.since_you_added ? (
        <View style={styles.activityCard}>
          <Text style={styles.activityTitle}>Since You Added This</Text>
          {profile.since_you_added.empty_message ? (
            <Text style={styles.muted}>{profile.since_you_added.empty_message}</Text>
          ) : (
            profile.since_you_added.items.map((item) => (
              <PressableScale
                key={item.alert_id}
                style={styles.historyRow}
                onPress={() => openAlert(item.alert_id)}
              >
                <View style={{ flex: 1 }}>
                  <Text style={styles.historyType}>
                    {item.filing_type ?? 'Filing'} ·{' '}
                    {item.filed_at
                      ? new Date(item.filed_at).toLocaleDateString(undefined, {
                          month: 'short',
                          day: 'numeric',
                          year: 'numeric',
                        })
                      : '—'}
                  </Text>
                  <Text style={styles.historyDate} numberOfLines={2}>
                    {item.summary ?? 'Material change detected'}
                  </Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={COLORS.gray600} />
              </PressableScale>
            ))
          )}
        </View>
      ) : null}

      <View style={styles.activityCard}>
        <Text style={styles.activityTitle}>Filing activity</Text>
        <Text style={styles.activitySubtitle}>
          Based on processed SEC filings and detected changes
        </Text>
        <View style={styles.latestRow}>
          <FilingActivityIndicator
            align="left"
            lastFilingDate={profile.last_filing_date}
            lastFilingType={profile.last_filing_type}
            materialChangesDetected={profile.material_changes_detected}
            unreadChanges={profile.unread_changes}
            buildStatus={profile.build_status}
            dataStatus={profile.data_status}
            onPressChanges={
              profile.material_changes_detected && profile.latest_filing_alert_id
                ? () => openAlert(profile.latest_filing_alert_id!)
                : undefined
            }
            onPressFiling={
              profile.latest_filing_id &&
              !profile.material_changes_detected &&
              profile.last_filing_date
                ? () => openFiling(profile.latest_filing_id!)
                : undefined
            }
          />
        </View>

        {filingRows.length === 0 ? (
          <Text style={styles.muted}>No processed filings yet</Text>
        ) : (
          filingRows.map((row) => (
            <FilingActivityRow
              key={row.filing_id}
              row={row}
              buildStatus={profile.build_status}
              onPressAlert={row.alert_id ? () => openAlert(row.alert_id!) : undefined}
              onPressFiling={() => openFiling(row.filing_id)}
            />
          ))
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
          profile.filing_history.map((f) => (
            <FilingHistoryRow
              key={f.id}
              filingType={f.filing_type}
              filedAt={f.filed_at}
              onPress={() => {
                if (!requireTrial(() => openFiling(f.id))) return;
              }}
            />
          ))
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
                ? COLORS.gray600
                : isBuy
                  ? COLORS.green
                  : COLORS.red;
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
                        ? COLORS.gray600
                        : isBuy
                          ? COLORS.green
                          : COLORS.red,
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

function FilingHistoryRow({
  filingType,
  filedAt,
  onPress,
}: {
  filingType: string | null;
  filedAt: string | null;
  onPress: () => void;
}) {
  const dateLabel = filedAt
    ? new Date(filedAt).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : '—';

  return (
    <PressableScale style={styles.historyRow} onPress={onPress} scaleTo={0.99}>
      <View style={styles.historyRowBody}>
        <Text style={styles.historyType}>{filingType ?? 'Filing'}</Text>
        <Text style={styles.historyDate}>{dateLabel}</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={COLORS.gray600} />
    </PressableScale>
  );
}

function FilingActivityRow({
  row,
  buildStatus,
  onPressAlert,
  onPressFiling,
}: {
  row: FilingActivityItem;
  buildStatus: string;
  onPressAlert?: () => void;
  onPressFiling: () => void;
}) {
  const status = filingActivityStatus(
    row.filed_at,
    buildStatus,
    row.material_changes_detected
  );
  const dotColor = filingActivityDotColor(status);
  const label = filingActivityLabel(status);
  const subtext = formatFilingSubtext(row.filing_type, row.filed_at);
  const showUnread = status === 'changes' && row.unread_changes;
  const onPress =
    status === 'changes' && onPressAlert != null
      ? onPressAlert
      : onPressFiling;

  const inner = (
    <>
      <View style={styles.filingRow}>
        <View style={styles.filingDotWrap}>
          <View style={[styles.filingDot, { backgroundColor: dotColor }]} />
          {showUnread ? <View style={styles.filingUnreadBadge} /> : null}
        </View>
        <View style={styles.filingRowBody}>
          {subtext ? <Text style={styles.filingType}>{subtext}</Text> : null}
          <Text
            style={[
              styles.filingStatus,
              status === 'changes' && styles.filingStatusWarn,
            ]}
          >
            {label}
          </Text>
        </View>
      </View>
      <Ionicons name="chevron-forward" size={18} color={COLORS.gray600} />
    </>
  );

  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [
        styles.filingRowPressable,
        pressed && styles.filingRowPressed,
      ]}
    >
      <View style={styles.filingRowInner}>{inner}</View>
    </Pressable>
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
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  ticker: { fontSize: 28, fontWeight: '800' },
  name: { fontSize: 16, color: COLORS.gray600 },
  foreignBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: '#eff6ff',
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  foreignBannerText: { flex: 1, fontSize: 13, lineHeight: 18, color: COLORS.text },
  activityCard: {
    backgroundColor: COLORS.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
  },
  activityTitle: { fontWeight: '700', fontSize: 18, marginBottom: 4 },
  activitySubtitle: {
    fontSize: 13,
    color: COLORS.gray600,
    marginBottom: 16,
    lineHeight: 18,
  },
  latestRow: {
    alignItems: 'flex-start',
    marginBottom: 16,
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.gray200,
  },
  filingRowPressable: {
    marginBottom: 8,
    borderRadius: 10,
    overflow: 'hidden',
  },
  filingRowPressed: {
    backgroundColor: COLORS.gray200,
  },
  filingRowInner: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    paddingHorizontal: 4,
  },
  filingRow: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'flex-start',
  },
  historyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 4,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.gray200,
  },
  historyRowBody: { flex: 1, minWidth: 0 },
  historyType: {
    fontSize: 15,
    fontWeight: '600',
    color: COLORS.text,
  },
  historyDate: {
    fontSize: 13,
    color: COLORS.gray600,
    marginTop: 4,
  },
  filingDotWrap: {
    position: 'relative',
    marginRight: 12,
    marginTop: 4,
  },
  filingDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  filingUnreadBadge: {
    position: 'absolute',
    top: -3,
    right: -3,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: UNREAD_BADGE_COLOR,
    borderWidth: 1.5,
    borderColor: COLORS.white,
  },
  filingRowBody: { flex: 1 },
  filingType: { fontSize: 15, fontWeight: '600', color: COLORS.text },
  filingStatus: { fontSize: 13, color: COLORS.gray600, marginTop: 4 },
  filingStatusWarn: { color: '#b45309', fontWeight: '600' },
  card: { backgroundColor: COLORS.white, borderRadius: 12, padding: 14, marginBottom: 10 },
  cardTitle: { fontWeight: '700', fontSize: 16 },
  listItem: { fontSize: 14, marginBottom: 8, color: COLORS.text },
  alertTouchable: { marginBottom: 4 },
  muted: { color: COLORS.gray600, fontSize: 14, lineHeight: 20 },
  briefBtn: {
    backgroundColor: COLORS.primary,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 8,
  },
  briefBtnText: { color: COLORS.white, fontWeight: '700', fontSize: 16 },
  askAiBtn: {
    backgroundColor: COLORS.primary,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 12,
    marginBottom: 24,
  },
  askAiBtnText: { color: COLORS.white, fontWeight: '700', fontSize: 16 },
  linkRow: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: COLORS.gray200 },
  linkRowText: { fontSize: 15, fontWeight: '600', color: COLORS.primary },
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
  insiderName: { fontSize: 14, fontWeight: '600', color: COLORS.text },
  insiderAction: { fontSize: 16, fontWeight: '700', color: COLORS.text, marginTop: 4 },
  insiderDate: { fontSize: 12, color: COLORS.gray600, marginTop: 4 },
  insiderSummary: { fontSize: 14, lineHeight: 20, color: COLORS.text, marginBottom: 12 },
  timelineScroll: { marginBottom: 12 },
  timelineContent: { alignItems: 'center', paddingVertical: 8, gap: 6 },
  timelineDotWrap: { marginHorizontal: 3 },
  timelineDot: { opacity: 0.9 },
});
