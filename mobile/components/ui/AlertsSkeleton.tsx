import React from 'react';
import { StyleSheet, View } from 'react-native';

import { colors, radius, shadows, spacing } from '../../constants/theme';
import { Shimmer } from './Shimmer';

export function AlertsSkeleton() {
  return (
    <View style={styles.wrap}>
      <Shimmer width={48} height={11} style={{ marginTop: spacing.lg }} />
      {[0, 1, 2, 4, 5].map((i) => (
        <View key={i} style={styles.card}>
          <View style={styles.accent} />
          <View style={styles.body}>
            <View style={styles.row1}>
              <Shimmer width={48} height={13} />
              <Shimmer width={56} height={20} borderRadius={radius.full} />
            </View>
            <Shimmer width="100%" height={15} style={{ marginTop: spacing.md }} />
            <Shimmer width="80%" height={15} style={{ marginTop: spacing.xs }} />
            <Shimmer width={64} height={12} style={{ marginTop: spacing.md }} />
          </View>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flex: 1,
    backgroundColor: colors.backgroundSubtle,
    paddingHorizontal: spacing.base,
  },
  card: {
    flexDirection: 'row',
    backgroundColor: colors.cardBackground,
    borderRadius: 14,
    marginTop: spacing.sm,
    overflow: 'hidden',
    ...shadows.subtle,
  },
  accent: {
    width: 3,
    backgroundColor: colors.border,
  },
  body: {
    flex: 1,
    padding: 14,
  },
  row1: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
});
