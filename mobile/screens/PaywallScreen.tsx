import React, { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

import { subscriptions } from '../api/client';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';

type Plan = 'gold' | 'platinum';

export function PaywallScreen() {
  const { refreshUser } = useAuth();
  const [plan, setPlan] = useState<Plan>('gold');
  const [loading, setLoading] = useState(false);

  const onSubscribe = async () => {
    setLoading(true);
    try {
      await subscriptions.create(plan);
      await refreshUser();
    } catch {
      Alert.alert('Error', 'Could not activate subscription');
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Subscribe to RazorFin</Text>
      <Text style={styles.subtitle}>Start your 14-day free trial</Text>
      <TouchableOpacity
        style={[styles.card, plan === 'gold' && styles.selected]}
        onPress={() => setPlan('gold')}
      >
        <Text style={styles.planTitle}>Gold — $50/mo</Text>
        <Text style={styles.detail}>15 companies · 100 credits</Text>
      </TouchableOpacity>
      <TouchableOpacity
        style={[styles.card, plan === 'platinum' && styles.selected]}
        onPress={() => setPlan('platinum')}
      >
        <Text style={styles.planTitle}>Platinum — $120/mo</Text>
        <Text style={styles.detail}>Unlimited companies & AI</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.btn} onPress={onSubscribe} disabled={loading}>
        {loading ? (
          <ActivityIndicator color={COLORS.white} />
        ) : (
          <Text style={styles.btnText}>Start Free Trial</Text>
        )}
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 24, paddingTop: 80 },
  title: { fontSize: 26, fontWeight: '700', color: COLORS.primary },
  subtitle: { color: COLORS.gray600, marginBottom: 24, marginTop: 8 },
  card: { borderWidth: 2, borderColor: COLORS.gray200, borderRadius: 12, padding: 16, marginBottom: 12 },
  selected: { borderColor: COLORS.primary },
  planTitle: { fontSize: 18, fontWeight: '700' },
  detail: { color: COLORS.gray600, marginTop: 4 },
  btn: { backgroundColor: COLORS.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 16 },
  btnText: { color: COLORS.white, fontWeight: '700', fontSize: 17 },
});
