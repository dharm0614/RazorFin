import React, { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

import { auth } from '../api/client';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';

export function EmailVerificationScreen() {
  const { user, refreshUser, logout } = useAuth();
  const [resending, setResending] = useState(false);
  const [checking, setChecking] = useState(false);

  const onResend = async () => {
    setResending(true);
    try {
      await auth.resendVerification();
      Alert.alert('Email sent', 'Check your inbox for a new verification link.');
    } catch {
      Alert.alert('Error', 'Could not resend verification email. Try again.');
    } finally {
      setResending(false);
    }
  };

  const onVerified = async () => {
    setChecking(true);
    try {
      const status = await auth.verificationStatus();
      if (status.email_verified) {
        await refreshUser();
        Alert.alert('Verified', 'Your email is verified. Welcome to RazorFin!');
      } else {
        Alert.alert(
          'Not verified yet',
          'Please click the link in your email, then tap I have verified again.'
        );
      }
    } catch {
      Alert.alert('Error', 'Could not check verification status.');
    } finally {
      setChecking(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Verify your email</Text>
      <Text style={styles.body}>We sent a verification email to:</Text>
      <Text style={styles.email}>{user?.email ?? 'your address'}</Text>
      <Text style={styles.body}>
        Check your inbox and click the link to continue.
      </Text>

      <TouchableOpacity style={styles.btn} onPress={onResend} disabled={resending}>
        {resending ? (
          <ActivityIndicator color={COLORS.white} />
        ) : (
          <Text style={styles.btnText}>Resend Email</Text>
        )}
      </TouchableOpacity>

      <TouchableOpacity
        style={[styles.btn, styles.btnSecondary]}
        onPress={onVerified}
        disabled={checking}
      >
        {checking ? (
          <ActivityIndicator color={COLORS.primary} />
        ) : (
          <Text style={[styles.btnText, styles.btnTextSecondary]}>I have verified</Text>
        )}
      </TouchableOpacity>

      <TouchableOpacity onPress={logout}>
        <Text style={styles.logout}>Sign out</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.white,
    padding: 24,
    paddingTop: 80,
    justifyContent: 'center',
  },
  title: { fontSize: 26, fontWeight: '700', color: COLORS.primary, marginBottom: 16 },
  body: {
    fontSize: 16,
    color: COLORS.gray600,
    lineHeight: 24,
    marginBottom: 8,
    textAlign: 'left',
  },
  email: {
    fontSize: 16,
    fontWeight: '700',
    color: COLORS.text,
    marginBottom: 16,
    textAlign: 'left',
  },
  btn: {
    backgroundColor: COLORS.primary,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginBottom: 12,
  },
  btnSecondary: {
    backgroundColor: COLORS.white,
    borderWidth: 2,
    borderColor: COLORS.primary,
  },
  btnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  btnTextSecondary: { color: COLORS.primary },
  logout: { textAlign: 'center', color: COLORS.gray600, marginTop: 24, fontSize: 15 },
});
