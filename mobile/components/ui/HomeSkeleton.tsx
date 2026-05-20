import React from 'react';
import { StyleSheet, View } from 'react-native';

import { colors, radius, shadows, spacing } from '../../constants/theme';
import { Shimmer } from './Shimmer';

export function HomeSkeleton() {
  return (
    <View style={styles.wrap}>
      <View style={styles.header}>
        <Shimmer width={28} height={28} borderRadius={radius.sm} />
        <Shimmer width={100} height={18} style={{ marginLeft: spacing.sm }} />
        <View style={{ flex: 1 }} />
        <Shimmer width={36} height={36} borderRadius={radius.full} />
      </View>
      <Shimmer width="70%" height={28} style={{ marginTop: spacing.xl }} />
      <Shimmer width="50%" height={14} style={{ marginTop: spacing.xs }} />
      {[0, 1, 2, 3].map((i) => (
        <View key={i} style={styles.card}>
          <View style={styles.cardLeft}>
            <Shimmer width={56} height={20} />
            <Shimmer width={120} height={13} style={{ marginTop: spacing.xs }} />
          </View>
          <View style={styles.cardCenter}>
            <Shimmer width={64} height={20} />
            <Shimmer width={48} height={13} style={{ marginTop: spacing.xs }} />
          </View>
          <Shimmer width={24} height={36} borderRadius={radius.sm} />
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flex: 1,
    backgroundColor: colors.backgroundSubtle,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.base,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.background,
    paddingBottom: spacing.base,
  },
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
    padding: spacing.base,
    marginTop: spacing.md,
    ...shadows.card,
  },
  cardLeft: { flex: 1 },
  cardCenter: { alignItems: 'flex-end', marginRight: spacing.sm },
});
