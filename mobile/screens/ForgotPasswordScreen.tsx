import React, { useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { auth } from '../api/client';
import { COLORS } from '../config';
import { LIGHT_PLACEHOLDER, LIGHT_TEXT_INPUT } from '../constants/textInput';
import type { AuthStackParamList } from '../navigation/types';
import { formatApiError } from '../utils/apiErrors';

type Props = NativeStackScreenProps<AuthStackParamList, 'ForgotPassword'>;

const AUTH_TEXT = LIGHT_TEXT_INPUT.color;
const AUTH_SURFACE = '#FFFFFF';

export function ForgotPasswordScreen({ navigation }: Props) {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const onSubmit = async () => {
    const trimmed = email.trim().toLowerCase();
    if (!trimmed) {
      setError('Enter your email address');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      await auth.forgotPassword(trimmed);
      setSent(true);
    } catch (err) {
      setError(formatApiError(err, 'Could not send reset link. Please try again.'));
    } finally {
      setLoading(false);
    }
  };

  if (sent) {
    return (
      <View style={styles.flex}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <TouchableOpacity
            onPress={() => navigation.navigate('Login')}
            style={styles.back}
            activeOpacity={0.8}
          >
            <Text style={styles.backText}>← Back to sign in</Text>
          </TouchableOpacity>
          <Text style={styles.title}>Check your email</Text>
          <Text style={styles.confirmBody}>
            We sent a password reset link to{' '}
            <Text style={styles.confirmEmail}>{email.trim().toLowerCase()}</Text>. Tap the link in
            that email to set a new password. The link expires in 1 hour.
          </Text>
          <Text style={styles.confirmHint}>
            If you do not see the email, check your spam folder or try again with the correct
            address.
          </Text>
          <TouchableOpacity
            style={styles.btn}
            onPress={() => navigation.navigate('Login')}
            activeOpacity={0.8}
          >
            <Text style={styles.btnText}>Back to Sign In</Text>
          </TouchableOpacity>
        </ScrollView>
      </View>
    );
  }

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView
        contentContainerStyle={styles.container}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={styles.back}
          activeOpacity={0.8}
        >
          <Text style={styles.backText}>← Back</Text>
        </TouchableOpacity>

        <Text style={styles.title}>Reset password</Text>
        <Text style={styles.subtitle}>
          Enter the email for your RazorFin account and we will send you a reset link.
        </Text>

        <Text style={styles.label}>Email</Text>
        <TextInput
          style={styles.input}
          placeholder="you@email.com"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          autoCapitalize="none"
          keyboardType="email-address"
          autoComplete="email"
          value={email}
          onChangeText={(text) => {
            setEmail(text);
            setError(null);
          }}
        />

        {error ? <Text style={styles.inlineError}>{error}</Text> : null}

        <TouchableOpacity
          style={styles.btn}
          onPress={() => void onSubmit()}
          disabled={loading}
          activeOpacity={0.8}
        >
          {loading ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.btnText}>Send Reset Link</Text>
          )}
        </TouchableOpacity>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: AUTH_SURFACE },
  container: { padding: 24, paddingTop: 56, paddingBottom: 40 },
  back: { marginBottom: 16 },
  backText: { color: COLORS.primary, fontSize: 16, fontWeight: '600' },
  title: {
    fontSize: 28,
    fontWeight: '700',
    color: AUTH_TEXT,
    marginBottom: 12,
  },
  subtitle: {
    fontSize: 15,
    color: COLORS.gray600,
    lineHeight: 22,
    marginBottom: 28,
  },
  label: { fontSize: 13, fontWeight: '600', color: COLORS.gray600, marginBottom: 6 },
  input: {
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 14,
    fontSize: 16,
    marginBottom: 16,
    ...LIGHT_TEXT_INPUT,
  },
  inlineError: { color: '#ef4444', fontSize: 13, marginBottom: 12 },
  btn: {
    backgroundColor: COLORS.primary,
    height: 52,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  btnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  confirmBody: {
    fontSize: 16,
    color: COLORS.gray600,
    lineHeight: 24,
    marginBottom: 16,
  },
  confirmEmail: { fontWeight: '700', color: AUTH_TEXT },
  confirmHint: {
    fontSize: 14,
    color: COLORS.gray600,
    lineHeight: 20,
    marginBottom: 32,
  },
});
