import React, { useCallback, useEffect, useLayoutEffect, useState } from 'react';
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
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
import { Bookmark, StickyNote, TrendingDown, TrendingUp } from 'lucide-react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { companies, portfolio, thesis, watchlist as watchlistApi } from '../api/client';
import { navigationRef } from '../navigation/navigationRef';
import type { CompanyProfile, EarningsAftermathSection } from '../api/types';
import { DecisionSupportPanel } from '../components/DecisionSupportPanel';
import { FeatureTooltip } from '../components/FeatureTooltip';
import { useToast } from '../components/ui/Toast';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from '../components/ui/PressableScale';
import { Timeline } from '../components/ui/Timeline';
import { AnimatedNumber } from '../components/ui/AnimatedNumber';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import { useTrial } from '../context/TrialContext';
import type {
  AlertsStackParamList,
  CompanyProfileFromScreen,
  HomeStackParamList,
  SearchStackParamList,
} from '../navigation/types';
import { formatFilingSubtext } from '../utils/filingActivity';

const BACK_LABELS: Record<CompanyProfileFromScreen, string> = {
  home: 'Home',
  alerts: 'Alerts',
  search: 'Search',
  chat: 'Chat',
};

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'CompanyProfile'>
  | NativeStackScreenProps<AlertsStackParamList, 'CompanyProfile'>
  | NativeStackScreenProps<SearchStackParamList, 'CompanyProfile'>;

export function CompanyProfileScreen({ route, navigation }: Props) {
  const { ticker, fromScreen } = route.params;
  const symbol = ticker.toUpperCase();
  const { requireTrial } = useTrial();
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string | null>('filings');
  const [isBookmarked, setIsBookmarked] = useState(false);
  const [inPortfolio, setInPortfolio] = useState(false);
  const [inWatchlist, setInWatchlist] = useState(false);
  const [expandedNotes, setExpandedNotes] = useState<Record<string, boolean>>({});
  const [hasThesis, setHasThesis] = useState(false);
  const [profileVisitCount, setProfileVisitCount] = useState(0);
  const [showThesisTooltip, setShowThesisTooltip] = useState(false);
  const { show, Toast } = useToast();
  const { prices } = useLiveStockPrices([ticker]);
  const stock = prices[ticker.toUpperCase()];

  const refreshBookmarkStatus = useCallback(async () => {
    try {
      const [holdings, watchlistItems] = await Promise.all([
        portfolio.holdings(),
        watchlistApi.list(),
      ]);
      const portfolioMatch = holdings.some(
        (h) => h.ticker.toUpperCase() === symbol
      );
      const watchlistMatch = watchlistItems.some(
        (w) => w.ticker.toUpperCase() === symbol
      );
      setInPortfolio(portfolioMatch);
      setInWatchlist(watchlistMatch);
      setIsBookmarked(portfolioMatch || watchlistMatch);
    } catch {
      // Keep last known state on transient errors
    }
  }, [symbol]);

  const [loadError, setLoadError] = useState<string | null>(null);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const p = await companies.profile(ticker);
      setProfile(p);
    } catch {
      setProfile(null);
      setLoadError('Could not load this company. Pull to refresh or try again.');
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  useEffect(() => {
    void refreshBookmarkStatus();
  }, [refreshBookmarkStatus]);

  useEffect(() => {
    void thesis.get(symbol).then((data) => setHasThesis(data.exists)).catch(() => setHasThesis(false));
  }, [symbol]);

  useEffect(() => {
    void (async () => {
      try {
        const visits = await AsyncStorage.getItem('company_profile_visits');
        const count = visits ? parseInt(visits, 10) + 1 : 1;
        await AsyncStorage.setItem('company_profile_visits', String(count));
        setProfileVisitCount(count);

        const thesisSeen = await AsyncStorage.getItem('tooltip_thesis_seen');
        if (count >= 2 && !thesisSeen) {
          setShowThesisTooltip(true);
        }
      } catch {
        // Ignore storage errors
      }
    })();
  }, []);

  const handleBookmarkToggle = useCallback(() => {
    if (isBookmarked) {
      const buttons: {
        text: string;
        style?: 'cancel' | 'destructive' | 'default';
        onPress?: () => void;
      }[] = [{ text: 'Cancel', style: 'cancel' }];
      if (inWatchlist) {
        buttons.push({
          text: 'Remove from Watchlist',
          style: 'destructive',
          onPress: () => {
            void (async () => {
              try {
                await watchlistApi.remove(symbol);
                await refreshBookmarkStatus();
                show(`${symbol} removed from watchlist`);
              } catch {
                Alert.alert('Error', 'Could not remove from watchlist.');
              }
            })();
          },
        });
      }
      Alert.alert(
        symbol,
        inPortfolio
          ? 'This company is in your portfolio. You can remove it from your watchlist below or keep tracking it in your portfolio.'
          : 'This company is on your watchlist.',
        buttons
      );
      return;
    }

    void (async () => {
      try {
        await watchlistApi.add(symbol);
        await refreshBookmarkStatus();
        show(`${symbol} added to watchlist`);
      } catch {
        Alert.alert('Error', 'Could not add to watchlist.');
      }
    })();
  }, [
    isBookmarked,
    inPortfolio,
    inWatchlist,
    symbol,
    refreshBookmarkStatus,
    show,
  ]);

  useLayoutEffect(() => {
    const backLabel = fromScreen ? BACK_LABELS[fromScreen] : 'Back';
    navigation.setOptions({
      headerBackTitleVisible: false,
      headerBackTitle: backLabel,
      headerBackButtonDisplayMode: 'minimal',
      headerRightContainerStyle: {
        paddingRight: 8,
        paddingTop: 0,
        paddingBottom: 0,
        marginRight: 0,
        alignItems: 'center',
        justifyContent: 'center',
      },
      headerRight: () => (
        <PressableScale
          onPress={handleBookmarkToggle}
          style={styles.bookmarkBtn}
          hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
          enableHaptic
        >
          <View style={styles.bookmarkIconWrap}>
            <Bookmark
              size={20}
              color={isBookmarked ? colors.gold : colors.textSecondary}
              fill={isBookmarked ? colors.gold : 'transparent'}
              strokeWidth={2}
            />
          </View>
        </PressableScale>
      ),
    });
  }, [navigation, isBookmarked, handleBookmarkToggle, fromScreen]);

  const openAlert = (alertId: string) => {
    navigation.navigate('AlertDetail', { alertId, ticker });
  };

  const openFiling = (filingId: string, highlight?: string) => {
    navigation.navigate('FilingDetail', { ticker, filingId, highlight });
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
        <Text style={styles.errorTitle}>
          {loadError ?? 'Company not found'}
        </Text>
        <PressableScale style={styles.retryBtn} onPress={() => void loadProfile()}>
          <Text style={styles.retryText}>Try Again</Text>
        </PressableScale>
      </View>
    );
  }

  const earningsSoon =
    profile.upcoming_earnings &&
    profile.earnings_days_until != null &&
    profile.earnings_days_until <= 30;

  const filingRows = (profile.recent_filing_activity ?? []).slice(0, 3);
  const hasInsiderActivity = (profile.insider_timeline ?? []).length > 0;
  const hasTranscripts = (profile.recent_transcripts ?? []).length > 0;
  const hasRecentAlerts = (profile.recent_alerts ?? []).length > 0;
  const hasUpcomingEarnings = Boolean(profile.upcoming_earnings);

  const filingDateLabel = profile.last_filing_date
    ? new Date(profile.last_filing_date).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : '—';

  return (
    <ScrollView style={styles.container}>
      <Toast />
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

      <DecisionSupportPanel
        ticker={ticker}
        cachedAt={profile.decision_support_cached_at}
        initialAnalysis={profile.decision_support}
        onOpenFiling={openFiling}
      />

      <View style={styles.actionRow}>
        <View style={styles.actionCol}>
          <PressableScale
            style={styles.actionBtn}
            onPress={() => navigationRef.navigate('Compare', { initialTickers: [symbol] })}
          >
            <Ionicons name="git-compare-outline" size={18} color={colors.accentGreen} />
            <Text style={styles.actionBtnText}>Compare</Text>
          </PressableScale>
          {profileVisitCount === 1 ? (
            <FeatureTooltip
              storageKey="tooltip_compare_seen"
              align="left"
              title="New — Compare Companies"
              description="Compare this company side by side with any other. See revenue growth, margins, valuation, and insider activity at a glance."
            />
          ) : null}
        </View>
        <View style={styles.actionCol}>
          <PressableScale
            style={styles.actionBtn}
            onPress={() =>
              navigationRef.navigate('Thesis', {
                ticker: symbol,
                companyName: profile.company_name,
              })
            }
          >
            <Ionicons
              name={hasThesis ? 'bookmark' : 'bookmark-outline'}
              size={18}
              color={hasThesis ? colors.accentAmber : colors.accentGreen}
            />
            <Text style={styles.actionBtnText}>My Thesis</Text>
          </PressableScale>
          {showThesisTooltip ? (
            <FeatureTooltip
              storageKey="tooltip_thesis_seen"
              align="right"
              title="New — My Investment Thesis"
              description="Record why you own this stock, your price target, and key assumptions. RazorFin will alert you when filing changes challenge your thesis."
              onDismiss={() => setShowThesisTooltip(false)}
            />
          ) : null}
        </View>
      </View>

      {profile.is_foreign_filer ? (
        <View style={styles.foreignBanner}>
          <Text style={styles.foreignBannerText}>
            Foreign private issuer — files Form 20-F and 6-K with the SEC.
          </Text>
        </View>
      ) : null}

      {profile.since_you_added && profile.since_you_added.items.length > 0 ? (
        <View style={styles.activityCard}>
          <Text style={styles.activityTitle}>Since You Added This</Text>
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
              }${item.has_note ? ' · Note' : ''}`,
              dotColor: 'amber' as const,
              onPress: () => openAlert(item.alert_id),
            }))}
          />
          {profile.since_you_added.items.map((item) =>
            item.has_note ? (
              <Pressable
                key={`note-btn-${item.alert_id}`}
                style={styles.noteToggle}
                onPress={() =>
                  setExpandedNotes((prev) => ({
                    ...prev,
                    [item.alert_id]: !prev[item.alert_id],
                  }))
                }
              >
                <StickyNote size={14} color={colors.accentAmber} />
                <Text style={styles.noteToggleText}>
                  {expandedNotes[item.alert_id] ? 'Hide note' : 'View note'}
                </Text>
              </Pressable>
            ) : null
          )}
          {profile.since_you_added.items.map(
            (item) =>
              item.has_note && expandedNotes[item.alert_id] ? (
                <View key={`note-${item.alert_id}`} style={styles.inlineNote}>
                  <Text style={styles.inlineNoteText}>{item.note_text}</Text>
                </View>
              ) : null
          )}
        </View>
      ) : null}

      {filingRows.length > 0 ? (
        <View style={styles.activityCard}>
          <Text style={styles.activityTitle}>Recent filing activity</Text>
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
        </View>
      ) : null}

      {profile.earnings_aftermath ? (
        <EarningsAftermathCard
          data={profile.earnings_aftermath}
          onOpenFiling={(id, signal) => openFiling(id, signal)}
        />
      ) : null}

      {hasRecentAlerts ? (
        <Card
          title="Recent Alerts"
          open={expanded === 'alerts'}
          onPress={() => setExpanded(expanded === 'alerts' ? null : 'alerts')}
        >
          {(profile.recent_alerts ?? []).map((a) => (
            <TouchableOpacity
              key={a.id}
              onPress={() => openAlert(a.id)}
              style={styles.alertTouchable}
            >
              <Text style={styles.listItem} numberOfLines={2}>
                {a.summary}
              </Text>
            </TouchableOpacity>
          ))}
        </Card>
      ) : null}

      {hasUpcomingEarnings ? (
        <Card
          title="Upcoming Events"
          open={expanded === 'events'}
          onPress={() => setExpanded(expanded === 'events' ? null : 'events')}
        >
          <Text style={styles.listItem}>
            Earnings: {new Date(profile.upcoming_earnings!).toLocaleDateString()}
          </Text>
        </Card>
      ) : null}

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

      {hasTranscripts ? (
        <Card
          title="Earnings Call Transcripts"
          open={expanded === 'transcripts'}
          onPress={() => setExpanded(expanded === 'transcripts' ? null : 'transcripts')}
        >
          {profile.recent_transcripts.map((t) => (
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
          ))}
        </Card>
      ) : null}

      {hasInsiderActivity ? (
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

          {(profile.insider_activity ?? []).length > 0
            ? profile.insider_activity.map((item) => {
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
            : null}
        </Card>
      ) : null}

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
                contextType: 'company_profile',
                contextData: profile
                  ? (JSON.parse(JSON.stringify(profile)) as Record<string, unknown>)
                  : null,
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

function EarningsAftermathCard({
  data,
  onOpenFiling,
}: {
  data: EarningsAftermathSection;
  onOpenFiling: (filingId: string, signal?: string) => void;
}) {
  const [open, setOpen] = useState(true);
  return (
    <View style={styles.activityCard}>
      <TouchableOpacity onPress={() => setOpen(!open)}>
        <Text style={styles.activityTitle}>Earnings Aftermath {open ? '▼' : '▶'}</Text>
      </TouchableOpacity>
      {open ? (
        <View style={{ marginTop: 8 }}>
          <Text style={styles.aftermathHeading}>Promises vs reality</Text>
          {data.promises_vs_reality.map((item, idx) => (
            <PressableScale
              key={`pvr-${idx}`}
              style={styles.aftermathRow}
              onPress={() =>
                onOpenFiling(item.source_filing_id, item.what_was_guided ?? item.what_happened)
              }
            >
              <Text style={styles.aftermathText}>{item.what_was_guided}</Text>
              <Text style={styles.aftermathSub}>{item.what_happened}</Text>
              {item.verdict ? (
                <Text style={styles.verdictPill}>{item.verdict}</Text>
              ) : null}
            </PressableScale>
          ))}
          <Text style={styles.aftermathHeading}>Tone changes</Text>
          {data.tone_changes.map((item, idx) => (
            <PressableScale
              key={`tone-${idx}`}
              style={styles.aftermathRow}
              onPress={() => onOpenFiling(item.source_filing_id, item.change)}
            >
              <Text style={styles.aftermathText}>{item.change}</Text>
              <Text style={styles.aftermathSub}>{item.significance}</Text>
            </PressableScale>
          ))}
          <Text style={styles.aftermathHeading}>Filing changes after call</Text>
          {data.filing_changes_after_call.map((item, idx) => (
            <PressableScale
              key={`fc-${idx}`}
              style={styles.aftermathRow}
              onPress={() => onOpenFiling(item.source_filing_id, item.change)}
            >
              <Text style={styles.aftermathText}>{item.section}</Text>
              <Text style={styles.aftermathSub}>{item.change}</Text>
            </PressableScale>
          ))}
        </View>
      ) : null}
    </View>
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
  bookmarkBtn: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'transparent',
  },
  bookmarkIconWrap: {
    width: 24,
    height: 24,
    alignItems: 'center',
    justifyContent: 'center',
  },
  container: { flex: 1, backgroundColor: colors.background, padding: spacing.base },
  centered: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: colors.background,
    paddingHorizontal: spacing.xl,
  },
  errorTitle: {
    ...typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    marginBottom: spacing.base,
  },
  retryBtn: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  retryText: {
    color: colors.accentGreen,
    fontWeight: '600',
    fontSize: 16,
  },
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
    backgroundColor: 'rgba(0, 184, 92, 0.08)',
    borderColor: 'rgba(0, 184, 92, 0.25)',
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
  actionRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.sm,
    marginBottom: spacing.sm,
    alignItems: 'flex-start',
  },
  actionCol: {
    flex: 1,
  },
  actionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingVertical: 14,
  },
  actionBtnText: { color: colors.textPrimary, fontWeight: '700', fontSize: 15 },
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
  inlineNote: {
    backgroundColor: colors.background,
    borderRadius: radius.md,
    padding: spacing.sm,
    marginTop: spacing.xs,
    marginBottom: spacing.sm,
  },
  inlineNoteText: { fontSize: 13, color: colors.textSecondary, lineHeight: 18 },
  noteToggle: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4 },
  noteToggleText: { fontSize: 12, color: colors.accentAmber },
  aftermathHeading: {
    fontWeight: '700',
    fontSize: 14,
    color: colors.textPrimary,
    marginTop: spacing.sm,
    marginBottom: 4,
  },
  aftermathRow: {
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  aftermathText: { fontSize: 14, color: colors.textPrimary, lineHeight: 20 },
  aftermathSub: { fontSize: 13, color: colors.textSecondary, marginTop: 4, lineHeight: 18 },
  verdictPill: {
    alignSelf: 'flex-start',
    marginTop: 4,
    fontSize: 12,
    fontWeight: '700',
    color: colors.accentGreen,
    textTransform: 'uppercase',
  },
});
