import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, radius, spacing, typography } from '../../constants/theme';
import { PressableScale } from './PressableScale';
import { hapticMedium } from '../../utils/haptics';

interface Props {
  illustration: React.ReactNode;
  title: string;
  subtitle: string;
  primaryLabel?: string;
  onPrimaryPress?: () => void;
  secondaryLabel?: string;
  onSecondaryPress?: () => void;
}

export function EmptyState({
  illustration,
  title,
  subtitle,
  primaryLabel,
  onPrimaryPress,
  secondaryLabel,
  onSecondaryPress,
}: Props) {
  return (
    <View style={styles.wrap}>
      {illustration}
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.subtitle}>{subtitle}</Text>
      {primaryLabel && onPrimaryPress ? (
        <PressableScale
          style={styles.primaryBtn}
          onPress={() => {
            void hapticMedium();
            onPrimaryPress();
          }}
          enableHaptic={false}
        >
          <Text style={styles.primaryText}>{primaryLabel}</Text>
        </PressableScale>
      ) : null}
      {secondaryLabel && onSecondaryPress ? (
        <PressableScale
          style={styles.secondaryBtn}
          onPress={() => {
            void hapticMedium();
            onSecondaryPress();
          }}
          enableHaptic={false}
        >
          <Text style={styles.secondaryText}>{secondaryLabel}</Text>
        </PressableScale>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing['2xl'],
  },
  title: {
    ...typography.title,
    fontSize: 18,
    marginTop: spacing.xl,
    textAlign: 'center',
  },
  subtitle: {
    ...typography.caption,
    fontSize: 14,
    color: colors.textTertiary,
    marginTop: spacing.sm,
    textAlign: 'center',
    lineHeight: 20,
  },
  primaryBtn: {
    marginTop: spacing.xl,
    backgroundColor: colors.primaryDark,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.md,
    borderRadius: radius.lg,
    minWidth: '80%',
    alignItems: 'center',
  },
  primaryText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
  secondaryBtn: {
    marginTop: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.md,
    borderRadius: radius.lg,
    minWidth: '80%',
    alignItems: 'center',
  },
  secondaryText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.primaryDark,
  },
});
