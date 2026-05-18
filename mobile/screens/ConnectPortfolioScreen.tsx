import React, { useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { PlaidSecurityNote } from '../components/PlaidSecurityNote';
import { SetupProgressHeader } from '../components/SetupProgressHeader';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';
import { usePlaidLink } from '../hooks/usePlaidLink';
import { setManualPortfolioSetup } from '../utils/portfolioSetupStorage';
import { setOpenSearchOnMain } from '../utils/pendingNavigation';

const ACCENT = COLORS.splash;

const BENEFITS = [
  'Alerts fire automatically on stocks you own.',
  'Your portfolio stays in sync without any manual updates.',
  'Get personalized insights based on your real holdings.',
];

type Props = {
  onPortfolioConnected: () => void;
  onManualSetup: () => void;
};

export function ConnectPortfolioScreen({ onPortfolioConnected, onManualSetup }: Props) {
  const { refreshUser } = useAuth();
  const { openPlaidLink, linking } = usePlaidLink();
  const [busy, setBusy] = useState(false);

  const onConnect = async () => {
    setBusy(true);
    const ok = await openPlaidLink();
    if (ok) {
      await refreshUser();
      onPortfolioConnected();
    }
    setBusy(false);
  };

  const onManual = async () => {
    await setManualPortfolioSetup();
    setOpenSearchOnMain();
    onManualSetup();
  };

  const disabled = linking || busy;

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView
        contentContainerStyle={styles.scroll}
        showsVerticalScrollIndicator={false}
      >
        <SetupProgressHeader currentStep={3} />

        <View style={styles.iconWrap}>
          <Ionicons name="briefcase" size={72} color={ACCENT} />
        </View>

        <Text style={styles.headline}>See your real portfolio instantly.</Text>

        <View style={styles.benefits}>
          {BENEFITS.map((text) => (
            <View key={text} style={styles.benefitRow}>
              <Ionicons name="checkmark-circle" size={22} color={ACCENT} style={styles.check} />
              <Text style={styles.benefitText}>{text}</Text>
            </View>
          ))}
        </View>

        <TouchableOpacity
          style={[styles.primaryBtn, disabled && styles.primaryBtnDisabled]}
          onPress={onConnect}
          disabled={disabled}
          activeOpacity={0.85}
        >
          {disabled ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.primaryBtnText}>Connect Your Brokerage Account</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity onPress={onManual} disabled={disabled} style={styles.secondaryLink}>
          <Text style={styles.secondaryText}>I will add stocks manually for now</Text>
        </TouchableOpacity>

        <PlaidSecurityNote />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.white },
  scroll: {
    flexGrow: 1,
    paddingHorizontal: 24,
    paddingBottom: 32,
  },
  iconWrap: {
    alignSelf: 'center',
    marginTop: 8,
    marginBottom: 28,
    width: 120,
    height: 120,
    borderRadius: 60,
    backgroundColor: '#e8f3ed',
    alignItems: 'center',
    justifyContent: 'center',
  },
  headline: {
    fontSize: 28,
    fontWeight: '800',
    color: COLORS.text,
    textAlign: 'center',
    lineHeight: 34,
    marginBottom: 28,
    paddingHorizontal: 4,
  },
  benefits: { marginBottom: 32, gap: 16 },
  benefitRow: { flexDirection: 'row', alignItems: 'flex-start' },
  check: { marginRight: 12, marginTop: 1 },
  benefitText: {
    flex: 1,
    fontSize: 16,
    lineHeight: 22,
    color: COLORS.text,
    fontWeight: '500',
  },
  primaryBtn: {
    backgroundColor: ACCENT,
    height: 54,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    width: '100%',
  },
  primaryBtnDisabled: { opacity: 0.75 },
  primaryBtnText: {
    color: COLORS.white,
    fontSize: 17,
    fontWeight: '700',
  },
  secondaryLink: {
    alignItems: 'center',
    marginTop: 18,
    paddingVertical: 8,
  },
  secondaryText: {
    fontSize: 15,
    color: COLORS.gray600,
    fontWeight: '500',
  },
});
