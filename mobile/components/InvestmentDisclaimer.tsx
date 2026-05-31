import React from 'react';
import { StyleSheet, Text, View, ViewStyle } from 'react-native';

import { colors, spacing, typography } from '../constants/theme';

const DISCLAIMER =
  'RazorFin provides information from public SEC filings. This is not investment advice.';

interface Props {
  style?: ViewStyle;
}

export function InvestmentDisclaimer({ style }: Props) {
  return (
    <View style={[styles.wrap, style]}>
      <Text style={styles.text}>{DISCLAIMER}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginTop: spacing.xs,
  },
  text: {
    ...typography.micro,
    fontSize: 11,
    lineHeight: 15,
    color: colors.textTertiary,
  },
});
