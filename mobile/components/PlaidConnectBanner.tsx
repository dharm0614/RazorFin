import React from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { colors, radius, spacing } from '../constants/theme';

type Props = {
  onPress: () => void;
  onDismiss?: () => void;
  loading?: boolean;
};

export function PlaidConnectBanner({ onPress, onDismiss, loading }: Props) {
  return (
    <View style={styles.wrap}>
      <TouchableOpacity
        style={styles.banner}
        onPress={onPress}
        disabled={loading}
        activeOpacity={0.8}
      >
        <View style={styles.iconCircle}>
          {loading ? (
            <ActivityIndicator color={colors.textPrimary} size="small" />
          ) : (
            <Ionicons name="link" size={18} color={colors.accentGreen} />
          )}
        </View>
        <View style={styles.textCol}>
          <Text style={styles.title}>Connect your brokerage for personalized alerts</Text>
          <Text style={styles.cta}>Tap to connect with Plaid</Text>
        </View>
        <Ionicons name="chevron-forward" size={20} color={colors.textSecondary} />
      </TouchableOpacity>
      {onDismiss ? (
        <TouchableOpacity
          onPress={onDismiss}
          style={styles.dismissBtn}
          hitSlop={8}
          activeOpacity={0.75}
        >
          <Ionicons name="close" size={18} color={colors.textSecondary} />
        </TouchableOpacity>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: spacing.md,
    gap: spacing.sm,
  },
  banner: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  iconCircle: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: '#0D2B1A',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.md,
  },
  textCol: { flex: 1, marginRight: spacing.sm },
  title: {
    color: colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
    lineHeight: 19,
  },
  cta: {
    color: colors.accentGreen,
    fontSize: 12,
    marginTop: 4,
    fontWeight: '500',
  },
  dismissBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: spacing.sm,
  },
});
