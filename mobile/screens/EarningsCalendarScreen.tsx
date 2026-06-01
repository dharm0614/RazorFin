import React, { useCallback, useState } from 'react';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { portfolio } from '../api/client';
import type { EarningsCalendarItem } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<RootStackParamList, 'EarningsCalendar'>;

export function EarningsCalendarScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const [items, setItems] = useState<EarningsCalendarItem[]>([]);

  useFocusEffect(
    useCallback(() => {
      void portfolio.earningsCalendar().then(setItems).catch(() => setItems([]));
    }, [])
  );

  const grouped = items.reduce<Record<string, EarningsCalendarItem[]>>((acc, item) => {
    const day = new Date(item.earnings_date).toDateString();
    acc[day] = acc[day] ?? [];
    acc[day].push(item);
    return acc;
  }, {});

  const sections = Object.entries(grouped).map(([day, data]) => ({ day, data }));

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.base }]}>
      <View style={styles.header}>
        <PressableScale onPress={() => navigation.goBack()}>
          <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.title}>Earnings calendar</Text>
        <View style={{ width: 24 }} />
      </View>
      <Text style={styles.subtitle}>Next 90 days · portfolio companies only</Text>
      <FlatList
        data={sections}
        keyExtractor={(s) => s.day}
        contentContainerStyle={{ paddingBottom: spacing['3xl'] }}
        ListEmptyComponent={
          <Text style={styles.empty}>No upcoming earnings in your portfolio.</Text>
        }
        renderItem={({ item: section }) => (
          <View style={styles.dayBlock}>
            <View style={styles.dayHeader}>
              <View style={styles.dot} />
              <Text style={styles.dayLabel}>{section.day}</Text>
            </View>
            {section.data.map((row) => (
              <PressableScale
                key={row.ticker}
                style={styles.row}
                onPress={() =>
                  navigation.navigate('Main', {
                    screen: 'Home',
                    params: {
                      screen: 'EarningsBrief',
                      params: { ticker: row.ticker },
                    },
                  })
                }
              >
                <View>
                  <Text style={styles.ticker}>{row.ticker}</Text>
                  <Text style={styles.name}>{row.company_name ?? '—'}</Text>
                </View>
                {row.brief_available ? (
                  <Text style={styles.briefTag}>Pre-Earnings Brief</Text>
                ) : null}
              </PressableScale>
            ))}
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.backgroundSubtle, paddingHorizontal: spacing.base },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: spacing.sm },
  title: { ...typography.title, fontSize: 18 },
  subtitle: { ...typography.caption, color: colors.textTertiary, marginBottom: spacing.lg },
  empty: { textAlign: 'center', color: colors.textSecondary, marginTop: spacing['2xl'] },
  dayBlock: { marginBottom: spacing.lg },
  dayHeader: { flexDirection: 'row', alignItems: 'center', marginBottom: spacing.sm },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: colors.success, marginRight: spacing.sm },
  dayLabel: { ...typography.caption, fontWeight: '600', color: colors.textPrimary },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.cardBackground,
    padding: spacing.base,
    borderRadius: radius.lg,
    marginBottom: spacing.xs,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  ticker: { fontWeight: '700', fontSize: 16 },
  name: { ...typography.caption, color: colors.textSecondary, marginTop: 2 },
  briefTag: { ...typography.micro, color: colors.primaryDark, fontWeight: '600' },
});
