import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  RefreshControl,
  SectionList,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { alerts, portfolio } from '../api/client';
import type { AlertListItem, Holding } from '../api/types';
import { FilingActivityIndicator } from '../components/FilingActivityIndicator';
import { ShieldCheckIllustration } from '../components/icons/ShieldCheckIllustration';
import { AlertsSkeleton } from '../components/ui/AlertsSkeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type { AlertsStackParamList } from '../navigation/types';
import { formatFilingSubtext } from '../utils/filingActivity';
import { timeAgo } from '../utils/format';
import { portfolioEvents } from '../utils/portfolioEvents';

type Props = NativeStackScreenProps<AlertsStackParamList, 'AlertsMain'>;

type SectionItem =
  | { kind: 'alert'; data: AlertListItem }
  | { kind: 'holding'; data: Holding };

type AlertSection = {
  title: string;
  data: SectionItem[];
  emptyMessage?: string;
};

function accentColor(item: AlertListItem): string {
  const s = (item.summary ?? '').toLowerCase();
  if (s.match(/going concern|investigation|weakness|litigation/)) {
    return colors.danger;
  }
  return colors.warning;
}

export function AlertsScreen({ navigation, route }: Props) {
  const insets = useSafeAreaInsets();
  const materialOnly = route.params?.materialOnly ?? false;
  const { requireTrial } = useTrial();
  const [alertItems, setAlertItems] = useState<AlertListItem[]>([]);
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [alertRes, holdingsRes] = await Promise.all([
        alerts.list(1, 100, materialOnly),
        portfolio.holdings(),
      ]);
      setAlertItems(alertRes.items);
      setHoldings(holdingsRes);
    } catch {
      setAlertItems([]);
      setHoldings([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [materialOnly]);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      void load();
    }, [load])
  );

  useEffect(() => {
    const unsub = portfolioEvents.onRemoved((ticker) => {
      setHoldings((prev) =>
        prev.filter((h) => h.ticker.toUpperCase() !== ticker.toUpperCase())
      );
    });
    const unsubAdd = portfolioEvents.onAdded((holding) => {
      setHoldings((prev) => {
        if (prev.some((h) => h.ticker.toUpperCase() === holding.ticker.toUpperCase())) {
          return prev;
        }
        return [...prev, holding];
      });
    });
    return () => {
      unsub();
      unsubAdd();
    };
  }, [load]);

  const activeAlerts = useMemo(
    () => alertItems.filter((a) => !a.is_read),
    [alertItems]
  );

  const sections = useMemo((): AlertSection[] => {
    const active: SectionItem[] = activeAlerts.map((a) => ({ kind: 'alert', data: a }));
    const portfolioRows: SectionItem[] = holdings.map((h) => ({ kind: 'holding', data: h }));

    return [
      {
        title: 'Active Alerts',
        data: active,
        emptyMessage: 'No unread filing changes right now.',
      },
      {
        title: 'All Portfolio Companies',
        data: portfolioRows,
        emptyMessage: 'Add companies to your portfolio to monitor filing activity.',
      },
    ];
  }, [activeAlerts, holdings]);

  const renderAlert = (item: AlertListItem) => (
    <PressableScale
      style={[styles.card, styles.unreadCard]}
      onPress={() => {
        if (
          !requireTrial(() =>
            navigation.navigate('AlertDetail', {
              alertId: item.id,
              ticker: item.ticker ?? undefined,
            })
          )
        ) {
          return;
        }
      }}
    >
      <View style={[styles.accent, { backgroundColor: accentColor(item) }]} />
      <View style={styles.cardBody}>
        <View style={styles.row1}>
          <Text style={styles.ticker}>{item.ticker}</Text>
          <View style={styles.typePill}>
            <Text style={styles.typePillText}>{item.filing_type ?? 'Filing'}</Text>
          </View>
          <View style={styles.unreadDot} />
        </View>
        <Text style={styles.summary} numberOfLines={2}>
          {item.summary}
        </Text>
        <Text style={styles.time}>{timeAgo(item.delivered_at)}</Text>
      </View>
    </PressableScale>
  );

  const renderHolding = (item: Holding) => (
    <PressableScale
      style={styles.portfolioRow}
      onPress={() => {
        if (
          !requireTrial(() =>
            navigation.navigate('CompanyProfile', { ticker: item.ticker })
          )
        ) {
          return;
        }
      }}
    >
      <View style={styles.portfolioText}>
        <Text style={styles.portfolioTicker}>{item.ticker}</Text>
        <Text style={styles.portfolioName} numberOfLines={1}>
          {item.company_name ?? '—'}
        </Text>
        {item.last_filing_date ? (
          <Text style={styles.portfolioMeta}>
            {formatFilingSubtext(item.last_filing_type, item.last_filing_date)}
          </Text>
        ) : null}
      </View>
      <FilingActivityIndicator
        lastFilingDate={item.last_filing_date}
        lastFilingType={item.last_filing_type}
        materialChangesDetected={item.material_changes_detected}
        unreadChanges={item.unread_changes}
        buildStatus={item.build_status}
        dataStatus={item.data_status}
        onPressChanges={
          item.material_changes_detected && item.latest_filing_alert_id
            ? () =>
                navigation.navigate('AlertDetail', {
                  alertId: item.latest_filing_alert_id!,
                  ticker: item.ticker,
                })
            : undefined
        }
        onPressFiling={
          item.latest_filing_id && item.last_filing_date
            ? () =>
                navigation.navigate('FilingDetail', {
                  ticker: item.ticker,
                  filingId: item.latest_filing_id!,
                })
            : undefined
        }
      />
      <Ionicons name="chevron-forward" size={16} color={colors.textTertiary} style={styles.chevron} />
    </PressableScale>
  );

  const renderItem = ({ item }: { item: SectionItem }) =>
    item.kind === 'alert' ? renderAlert(item.data) : renderHolding(item.data);

  if (loading) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <AlertsSkeleton />
      </View>
    );
  }

  if (holdings.length === 0 && activeAlerts.length === 0) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <EmptyState
          illustration={<ShieldCheckIllustration />}
          title="No portfolio companies yet"
          subtitle="Companies you add to your portfolio will appear here with live filing activity."
          primaryLabel="Search Companies"
          onPrimaryPress={() => navigation.getParent()?.navigate('Search')}
        />
      </View>
    );
  }

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <SectionList
        sections={sections}
        keyExtractor={(item, index) =>
          item.kind === 'alert' ? item.data.id : `${item.data.ticker}-${index}`
        }
        renderItem={renderItem}
        renderSectionHeader={({ section: { title } }) => (
          <Text style={styles.sectionHeader}>{title}</Text>
        )}
        renderSectionFooter={({ section }) =>
          section.data.length === 0 && section.emptyMessage ? (
            <Text style={styles.sectionEmpty}>{section.emptyMessage}</Text>
          ) : null
        }
        stickySectionHeadersEnabled={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              void load();
            }}
            tintColor={colors.primaryDark}
            colors={[colors.primaryDark]}
          />
        }
        contentContainerStyle={{ paddingBottom: spacing['3xl'] }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.backgroundSubtle },
  sectionHeader: {
    ...typography.micro,
    fontSize: 11,
    fontWeight: '600',
    color: colors.textTertiary,
    textTransform: 'uppercase',
    letterSpacing: 1.2,
    paddingHorizontal: spacing.base,
    paddingTop: spacing.lg,
    paddingBottom: spacing.sm,
  },
  sectionEmpty: {
    ...typography.caption,
    color: colors.textTertiary,
    paddingHorizontal: spacing.base,
    paddingBottom: spacing.md,
  },
  card: {
    flexDirection: 'row',
    backgroundColor: colors.cardBackground,
    marginHorizontal: spacing.base,
    marginVertical: spacing.sm,
    borderRadius: 14,
    overflow: 'hidden',
    ...shadows.subtle,
  },
  unreadCard: {
    backgroundColor: colors.unreadTint,
  },
  accent: { width: 3 },
  cardBody: { flex: 1, padding: 14 },
  row1: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  ticker: {
    ...typography.caption,
    fontSize: 13,
    fontWeight: '600',
    color: colors.primaryDark,
  },
  typePill: {
    backgroundColor: colors.receiptCurrentBg,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
    borderRadius: radius.full,
  },
  typePillText: {
    ...typography.micro,
    color: colors.textTertiary,
  },
  unreadDot: {
    marginLeft: 'auto',
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.warning,
  },
  summary: {
    ...typography.body,
    marginTop: spacing.md,
    lineHeight: 20,
  },
  time: {
    fontSize: 12,
    color: colors.textTertiary,
    marginTop: spacing.md,
  },
  portfolioRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    marginHorizontal: spacing.base,
    marginVertical: spacing.xs,
    borderRadius: radius.lg,
    padding: spacing.base,
    borderWidth: 1,
    borderColor: colors.borderLight,
    ...shadows.subtle,
  },
  portfolioText: { flex: 1, minWidth: 0, marginRight: spacing.sm },
  portfolioTicker: {
    ...typography.title,
    fontSize: 17,
    fontWeight: '700',
  },
  portfolioName: {
    ...typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  portfolioMeta: {
    ...typography.micro,
    color: colors.textTertiary,
    marginTop: 4,
  },
  chevron: { marginLeft: spacing.xs },
});
