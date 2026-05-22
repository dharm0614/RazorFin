import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { companies } from '../api/client';
import type { CompanyProfile } from '../api/types';
import { COLORS } from '../config';
import { PressableScale } from '../components/ui/PressableScale';
import { useTrial } from '../context/TrialContext';
import { healthColor, healthLabel, HEALTH_SCORE_DISCLAIMER } from '../utils/healthScore';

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

  const history = [...profile.health_score_history].reverse();
  const maxScore = Math.max(...history.map((h) => h.score ?? 0), 100);
  const current = profile.current_health_score;
  const insufficient = profile.health_score_insufficient_data;
  const scoreColor = healthColor(current, profile.health_score_color);
  const scoreLabel =
    profile.health_score_label ?? (current != null ? healthLabel(current) : '—');
  const disclaimer = profile.health_score_disclaimer || HEALTH_SCORE_DISCLAIMER;
  const positiveSignals = profile.health_score_positive_signals ?? [];
  const negativeSignals = profile.health_score_negative_signals ?? [];
  const showBreakdown =
    !insufficient && (positiveSignals.length > 0 || negativeSignals.length > 0);
  const trend =
    history.length >= 2 && (history[history.length - 1].score ?? 0) >= (history[0].score ?? 0)
      ? COLORS.green
      : COLORS.red;

  const earningsSoon =
    profile.upcoming_earnings &&
    new Date(profile.upcoming_earnings).getTime() - Date.now() < 30 * 86400000;

  return (
    <ScrollView style={styles.container}>
      <Text style={styles.ticker}>{profile.ticker}</Text>
      <Text style={styles.name}>{profile.company_name}</Text>
      <Text style={styles.exchange}>CIK {profile.cik_number ?? '—'}</Text>

      <View style={styles.scoreCard}>
        <Text style={[styles.bigScore, { color: scoreColor }]}>
          {current != null ? Math.round(current) : '—'}
        </Text>
        <Text style={[styles.scoreTierLabel, { color: scoreColor }]}>{scoreLabel}</Text>
        <Text style={styles.scoreLabel}>
          Structural health from official SEC disclosures
        </Text>
        <Text style={styles.scoreDisclaimer}>{disclaimer}</Text>
        {!insufficient && history.length > 0 ? (
          <View style={styles.chart}>
            {history.map((h, i) => (
              <View key={i} style={styles.barWrap}>
                <View
                  style={[
                    styles.bar,
                    {
                      height: Math.max(4, ((h.score ?? 0) / maxScore) * 72),
                      backgroundColor: trend,
                    },
                  ]}
                />
              </View>
            ))}
          </View>
        ) : null}
      </View>

      {insufficient ? (
        <View style={styles.breakdownCard}>
          <Text style={styles.breakdownTitle}>Health score</Text>
          <Text style={styles.muted}>
            Fewer than two filings are indexed for this company. The score will update as
            more SEC filings are processed.
          </Text>
        </View>
      ) : showBreakdown ? (
        <View style={styles.breakdownCard}>
          <Text style={styles.breakdownTitle}>What is driving this score</Text>
          {positiveSignals.length > 0 ? (
            <>
              <Text style={styles.signalSectionTitle}>Positive signals</Text>
              {positiveSignals.map((signal, index) => (
                <View key={`pos-${index}`} style={styles.signalRow}>
                  <View style={[styles.signalDot, { backgroundColor: COLORS.green }]} />
                  <Text style={styles.signalText}>{signal}</Text>
                </View>
              ))}
            </>
          ) : null}
          {negativeSignals.length > 0 ? (
            <>
              <Text style={[styles.signalSectionTitle, styles.signalSectionSpaced]}>
                Negative signals
              </Text>
              {negativeSignals.map((signal, index) => (
                <View key={`neg-${index}`} style={styles.signalRow}>
                  <View style={[styles.signalDot, { backgroundColor: COLORS.red }]} />
                  <Text style={styles.signalText}>{signal}</Text>
                </View>
              ))}
            </>
          ) : null}
        </View>
      ) : null}

      <Card
        title="Recent Alerts"
        open={expanded === 'alerts'}
        onPress={() => setExpanded(expanded === 'alerts' ? null : 'alerts')}
      >
        {profile.recent_alerts.length === 0 ? (
          <Text style={styles.muted}>No recent alerts</Text>
        ) : (
          profile.recent_alerts.map((a) => (
            <Text key={a.id} style={styles.listItem} numberOfLines={2}>
              {a.summary}
            </Text>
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
        {profile.filing_history.map((f) => (
          <Text key={f.id} style={styles.listItem}>
            {f.filing_type} · {f.filed_at ? new Date(f.filed_at).toLocaleDateString() : '—'} ·{' '}
            {f.processing_status}
          </Text>
        ))}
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
        {profile.insider_sentiment ? (
          <View
            style={[
              styles.sentimentPill,
              {
                backgroundColor:
                  profile.insider_sentiment === 'bullish' ? '#dcfce7' : '#fee2e2',
              },
            ]}
          >
            <Text
              style={[
                styles.sentimentText,
                {
                  color: profile.insider_sentiment === 'bullish' ? COLORS.green : COLORS.red,
                },
              ]}
            >
              90-day net sentiment: {profile.insider_sentiment}
            </Text>
          </View>
        ) : null}
        {(profile.insider_activity ?? []).length === 0 ? (
          <Text style={styles.muted}>No significant insider trades on file</Text>
        ) : (
          profile.insider_activity.map((item) => {
            const isBuy = item.transaction_type === 'Buy';
            return (
              <View key={item.id} style={styles.insiderRow}>
                <View
                  style={[
                    styles.insiderDot,
                    { backgroundColor: isBuy ? COLORS.green : COLORS.red },
                  ]}
                />
                <View style={styles.insiderBody}>
                  <Text style={styles.insiderName}>
                    {item.filer_name}
                    {item.filer_title ? ` · ${item.filer_title}` : ''}
                  </Text>
                  <Text style={styles.insiderAction}>
                    {isBuy ? 'Open market purchase' : 'Disposition reported'}{' '}
                    {item.total_value != null
                      ? `$${item.total_value.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
                      : '—'}
                  </Text>
                  <Text style={styles.insiderDate}>
                    {item.transaction_date
                      ? new Date(item.transaction_date).toLocaleDateString()
                      : '—'}
                  </Text>
                </View>
              </View>
            );
          })
        )}
      </Card>

      {earningsSoon && (
        <TouchableOpacity
          style={styles.briefBtn}
          onPress={() => navigation.navigate('EarningsBrief', { ticker })}
        >
          <Text style={styles.briefBtnText}>Pre-Earnings Brief</Text>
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
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  ticker: { fontSize: 28, fontWeight: '800' },
  name: { fontSize: 16, color: COLORS.gray600 },
  exchange: { fontSize: 13, color: COLORS.gray600, marginBottom: 16 },
  scoreCard: {
    backgroundColor: COLORS.white,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    marginBottom: 12,
  },
  bigScore: { fontSize: 48, fontWeight: '800' },
  scoreTierLabel: { fontSize: 22, fontWeight: '700', marginTop: 4 },
  scoreLabel: {
    color: COLORS.gray600,
    marginTop: 4,
    fontSize: 12,
    textAlign: 'center',
  },
  scoreDisclaimer: {
    color: COLORS.gray600,
    marginTop: 8,
    marginBottom: 12,
    fontSize: 11,
    lineHeight: 16,
    textAlign: 'center',
    paddingHorizontal: 4,
  },
  breakdownCard: {
    backgroundColor: COLORS.white,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
  },
  breakdownTitle: { fontWeight: '700', fontSize: 16, marginBottom: 8 },
  signalSectionTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.gray600,
    marginBottom: 8,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  signalSectionSpaced: { marginTop: 12 },
  signalRow: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: 10 },
  signalDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginTop: 6,
    marginRight: 10,
  },
  signalText: { flex: 1, fontSize: 14, color: COLORS.text, lineHeight: 20 },
  chart: { flexDirection: 'row', height: 80, width: '100%', alignItems: 'flex-end', gap: 4 },
  barWrap: { flex: 1, height: '100%', justifyContent: 'flex-end' },
  bar: { width: '100%', minHeight: 4, borderRadius: 2 },
  card: { backgroundColor: COLORS.white, borderRadius: 12, padding: 14, marginBottom: 10 },
  cardTitle: { fontWeight: '700', fontSize: 16 },
  listItem: { fontSize: 14, marginBottom: 8, color: COLORS.text },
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
});
