import React, { useCallback, useMemo, useState } from 'react';
import {
  RefreshControl,
  SectionList,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { alerts } from '../api/client';
import type { AlertListItem } from '../api/types';
import { ShieldCheckIllustration } from '../components/icons/ShieldCheckIllustration';
import { AlertsSkeleton } from '../components/ui/AlertsSkeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type { AlertsStackParamList } from '../navigation/types';
import { timeAgo } from '../utils/format';

type Props = NativeStackScreenProps<AlertsStackParamList, 'AlertsMain'>;

function accentColor(item: AlertListItem): string {
  const s = (item.summary ?? '').toLowerCase();
  if (s.match(/going concern|investigation|weakness|litigation/)) {
    return colors.danger;
  }
  return colors.success;
}

function isToday(iso: string | null | undefined): boolean {
  if (!iso) return false;
  const d = new Date(iso);
  const now = new Date();
  return (
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  );
}

export function AlertsScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const [items, setItems] = useState<AlertListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await alerts.list(1, 50);
      setItems(res.items);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      load();
    }, [load])
  );

  const sections = useMemo(() => {
    const today: AlertListItem[] = [];
    const earlier: AlertListItem[] = [];
    for (const item of items) {
      if (isToday(item.delivered_at)) {
        today.push(item);
      } else {
        earlier.push(item);
      }
    }
    const out: { title: string; data: AlertListItem[] }[] = [];
    if (today.length) out.push({ title: 'Today', data: today });
    if (earlier.length) out.push({ title: 'Earlier', data: earlier });
    return out;
  }, [items]);

  const renderItem = ({ item }: { item: AlertListItem }) => (
    <PressableScale
      style={[styles.card, !item.is_read && styles.unreadCard]}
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
          {!item.is_read ? <View style={styles.unreadDot} /> : null}
        </View>
        <Text style={styles.summary} numberOfLines={2}>
          {item.summary}
        </Text>
        <Text style={styles.time}>{timeAgo(item.delivered_at)}</Text>
      </View>
    </PressableScale>
  );

  if (loading) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <AlertsSkeleton />
      </View>
    );
  }

  if (items.length === 0) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <EmptyState
          illustration={<ShieldCheckIllustration />}
          title="No alerts yet"
          subtitle="We are watching your portfolio and will alert you the moment something material changes."
          primaryLabel="Add Companies to Monitor"
          onPrimaryPress={() => navigation.getParent()?.navigate('Search')}
        />
      </View>
    );
  }

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <SectionList
        sections={sections}
        keyExtractor={(item) => item.id}
        renderItem={renderItem}
        renderSectionHeader={({ section: { title } }) => (
          <Text style={styles.sectionHeader}>{title}</Text>
        )}
        stickySectionHeadersEnabled={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              load();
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
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.accentGreen,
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
});
