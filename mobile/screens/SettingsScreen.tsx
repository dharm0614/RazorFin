import React, { useState } from 'react';
import {
  Alert,
  Linking,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { subscriptions } from '../api/client';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';

export function SettingsScreen() {
  const { userProfile, logout, refreshUser } = useAuth();
  const [filingAlerts, setFilingAlerts] = useState(true);
  const [healthAlerts, setHealthAlerts] = useState(true);
  const [earningsAlerts, setEarningsAlerts] = useState(true);

  const copyReferral = () => {
    if (userProfile?.referral_code) {
      Alert.alert('Referral code', userProfile.referral_code);
    }
  };

  const onSignOut = () => {
    Alert.alert('Sign out', 'Are you sure?', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign Out', style: 'destructive', onPress: () => logout() },
    ]);
  };

  const onCancelSub = () => {
    Alert.alert('Cancel subscription', 'Cancel at end of billing period?', [
      { text: 'No', style: 'cancel' },
      {
        text: 'Yes, cancel',
        style: 'destructive',
        onPress: async () => {
          try {
            await subscriptions.cancel();
            await refreshUser();
            Alert.alert('Cancelled', 'Subscription will end at period close');
          } catch {
            Alert.alert('Error', 'Could not cancel subscription');
          }
        },
      },
    ]);
  };

  const creditsMax = 100;
  const credits = userProfile?.credits_remaining ?? 0;
  const progress = Math.min(1, credits / creditsMax);

  return (
    <ScrollView style={styles.container}>
      <Text style={styles.sectionHeader}>Account</Text>
      <View style={styles.card}>
        <Text style={styles.label}>Email</Text>
        <Text style={styles.value}>{userProfile?.email}</Text>
        <Text style={styles.label}>Plan</Text>
        <Text style={styles.value}>
          {userProfile?.plan_type ?? '—'} ({userProfile?.subscription_status})
        </Text>
        <TouchableOpacity style={styles.linkBtn}>
          <Text style={styles.linkText}>Manage Subscription</Text>
        </TouchableOpacity>
      </View>

      {userProfile?.plan_type === 'gold' && (
        <>
          <Text style={styles.sectionHeader}>Credits</Text>
          <View style={styles.card}>
            <Text style={styles.value}>
              {credits} / {creditsMax} remaining
            </Text>
            <View style={styles.progressBg}>
              <View style={[styles.progressFill, { width: `${progress * 100}%` }]} />
            </View>
            <Text style={styles.muted}>
              Rollover: {userProfile.rollover_credits ?? 0} · Resets each billing period
            </Text>
          </View>
        </>
      )}

      <Text style={styles.sectionHeader}>Referral</Text>
      <View style={styles.card}>
        <TextInput
          style={styles.codeInput}
          value={userProfile?.referral_code ?? ''}
          editable={false}
        />
        <TouchableOpacity style={styles.smallBtn} onPress={copyReferral}>
          <Text style={styles.smallBtnText}>Copy Code</Text>
        </TouchableOpacity>
        <Text style={styles.muted}>
          Active referrals: {userProfile?.active_referral_count ?? 0} · Discount:{' '}
          {userProfile?.discount_percentage ?? 0}%
        </Text>
      </View>

      <Text style={styles.sectionHeader}>Alerts</Text>
      <View style={styles.card}>
        <Row label="Filing alerts" value={filingAlerts} onChange={setFilingAlerts} />
        <Row label="Health score changes" value={healthAlerts} onChange={setHealthAlerts} />
        <Row label="Earnings brief notifications" value={earningsAlerts} onChange={setEarningsAlerts} />
      </View>

      <Text style={styles.sectionHeader}>Support</Text>
      <View style={styles.card}>
        <TouchableOpacity onPress={() => Linking.openURL('https://razorfin.com/privacy')}>
          <Text style={styles.linkText}>Privacy Policy</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => Linking.openURL('https://razorfin.com/terms')}>
          <Text style={styles.linkText}>Terms of Service</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => Linking.openURL('mailto:support@razorfin.com')}>
          <Text style={styles.linkText}>Contact Support</Text>
        </TouchableOpacity>
      </View>

      <Text style={styles.sectionHeader}>Danger Zone</Text>
      <TouchableOpacity style={styles.dangerBtn} onPress={onSignOut}>
        <Text style={styles.dangerText}>Sign Out</Text>
      </TouchableOpacity>
      <TouchableOpacity style={[styles.dangerBtn, styles.dangerOutline]} onPress={onCancelSub}>
        <Text style={styles.dangerText}>Cancel Subscription</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

function Row({
  label,
  value,
  onChange,
}: {
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Switch value={value} onValueChange={onChange} trackColor={{ true: COLORS.primary }} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  sectionHeader: { fontSize: 13, fontWeight: '700', color: COLORS.gray600, marginTop: 12, marginBottom: 6, textTransform: 'uppercase' },
  card: { backgroundColor: COLORS.white, borderRadius: 12, padding: 14, marginBottom: 8 },
  label: { fontSize: 12, color: COLORS.gray600, marginTop: 8 },
  value: { fontSize: 16, fontWeight: '600' },
  muted: { fontSize: 13, color: COLORS.gray600, marginTop: 8 },
  linkBtn: { marginTop: 12 },
  linkText: { color: COLORS.primary, fontWeight: '600', paddingVertical: 8 },
  codeInput: { borderWidth: 1, borderColor: COLORS.gray200, borderRadius: 8, padding: 10, marginBottom: 8 },
  smallBtn: { backgroundColor: COLORS.primary, padding: 10, borderRadius: 8, alignItems: 'center', marginBottom: 8 },
  smallBtnText: { color: COLORS.white, fontWeight: '600' },
  progressBg: { height: 8, backgroundColor: COLORS.gray200, borderRadius: 4, marginTop: 8, overflow: 'hidden' },
  progressFill: { height: '100%', backgroundColor: COLORS.primary },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 8 },
  rowLabel: { fontSize: 15 },
  dangerBtn: { backgroundColor: COLORS.red, padding: 14, borderRadius: 10, alignItems: 'center', marginBottom: 8 },
  dangerOutline: { backgroundColor: COLORS.white, borderWidth: 1, borderColor: COLORS.red },
  dangerText: { color: COLORS.white, fontWeight: '700' },
});
