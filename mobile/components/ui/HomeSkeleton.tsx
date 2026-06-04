import React from 'react';
import { StyleSheet, View } from 'react-native';

import { colors, radius, shadows, spacing } from '../../constants/theme';
import { Shimmer } from './Shimmer';

/** Portfolio card placeholders only — header and greeting render separately on HomeScreen. */
export function HomeSkeleton() {
  return (
    <View style={styles.wrap}>
      {[0, 1, 2].map((i) => (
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
    paddingTop: spacing.md,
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
