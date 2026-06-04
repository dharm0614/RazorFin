import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, spacing } from '../../constants/theme';

type Props = {
  step: number;
  total?: number;
  title?: string;
};

export function OnboardingStepHeader({ step, total = 5, title }: Props) {
  return (
    <View style={styles.wrap}>
      <Text style={styles.step}>
        Step {step} of {total}
      </Text>
      {title ? <Text style={styles.title}>{title}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginBottom: spacing.lg,
    paddingHorizontal: spacing.xs,
  },
  step: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.accentGreen,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: spacing.xs,
  },
  title: {
    fontSize: 15,
    color: colors.textSecondary,
  },
});
