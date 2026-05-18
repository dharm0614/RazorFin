import React from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { COLORS } from '../config';

type Props = {
  onPress: () => void;
  loading?: boolean;
};

export function PlaidConnectBanner({ onPress, loading }: Props) {
  return (
    <TouchableOpacity
      style={styles.banner}
      onPress={onPress}
      disabled={loading}
      activeOpacity={0.88}
    >
      <View style={styles.iconCircle}>
        {loading ? (
          <ActivityIndicator color={COLORS.white} size="small" />
        ) : (
          <Ionicons name="link" size={18} color={COLORS.white} />
        )}
      </View>
      <View style={styles.textCol}>
        <Text style={styles.title}>Connect your brokerage to unlock personalized alerts</Text>
        <Text style={styles.cta}>Tap to connect</Text>
      </View>
      <Ionicons name="chevron-forward" size={20} color={COLORS.white} />
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.splash,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
  },
  iconCircle: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  textCol: { flex: 1, marginRight: 8 },
  title: { color: COLORS.white, fontSize: 14, fontWeight: '600', lineHeight: 19 },
  cta: { color: 'rgba(255,255,255,0.85)', fontSize: 12, marginTop: 4, fontWeight: '500' },
});
