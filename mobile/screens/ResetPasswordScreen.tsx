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

import { auth, clearStoredToken } from '../api/client';
import { COLORS } from '../config';
import { LIGHT_PLACEHOLDER, LIGHT_TEXT_INPUT } from '../constants/textInput';
import type { AuthStackParamList } from '../navigation/types';
import { formatApiError } from '../utils/apiErrors';

type Props = NativeStackScreenProps<AuthStackParamList, 'ResetPassword'>;

const AUTH_TEXT = LIGHT_TEXT_INPUT.color;
const AUTH_SURFACE = '#FFFFFF';

export function ResetPasswordScreen({ navigation, route }: Props) {
  const { token } = route.params;
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const passwordsMatch =
    password.length >= 8 && confirmPassword.length > 0 && password === confirmPassword;

  const onSubmit = async () => {
    if (password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      await auth.resetPassword(token, password);
      await clearStoredToken();
      setDone(true);
    } catch (err) {
      setError(
        formatApiError(
          err,
          'This reset link is invalid or expired. Request a new link from the login screen.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  if (done) {
    return (
      <View style={styles.flex}>
        <ScrollView contentContainerStyle={styles.container}>
          <Text style={styles.title}>Password updated</Text>
          <Text style={styles.subtitle}>
            Your password has been changed. Sign in with your new password.
          </Text>
          <TouchableOpacity
            style={styles.btn}
            onPress={() => navigation.navigate('Login')}
            activeOpacity={0.8}
          >
            <Text style={styles.btnText}>Go to Sign In</Text>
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
        <Text style={styles.title}>Choose a new password</Text>
        <Text style={styles.subtitle}>Enter a new password for your RazorFin account.</Text>

        <Text style={styles.label}>New password</Text>
        <View style={styles.passwordRow}>
          <TextInput
            style={[styles.input, styles.passwordInput]}
            placeholder="At least 8 characters"
            placeholderTextColor={LIGHT_PLACEHOLDER}
            secureTextEntry={!showPassword}
            autoComplete="new-password"
            value={password}
            onChangeText={(text) => {
              setPassword(text);
              setError(null);
            }}
          />
          <TouchableOpacity
            onPress={() => setShowPassword(!showPassword)}
            activeOpacity={0.8}
          >
            <Text style={styles.toggle}>{showPassword ? 'Hide' : 'Show'}</Text>
          </TouchableOpacity>
        </View>

        <Text style={styles.label}>Confirm password</Text>
        <TextInput
          style={styles.input}
          placeholder="Re-enter password"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          secureTextEntry={!showPassword}
          autoComplete="new-password"
          value={confirmPassword}
          onChangeText={(text) => {
            setConfirmPassword(text);
            setError(null);
          }}
        />

        {error ? <Text style={styles.inlineError}>{error}</Text> : null}

        <TouchableOpacity
          style={[styles.btn, !passwordsMatch && styles.btnDisabled]}
          onPress={() => void onSubmit()}
          disabled={loading || !passwordsMatch}
          activeOpacity={0.8}
        >
          {loading ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.btnText}>Update Password</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.secondaryLink}
          onPress={() => navigation.navigate('ForgotPassword')}
          activeOpacity={0.8}
        >
          <Text style={styles.secondaryLinkText}>Request a new reset link</Text>
        </TouchableOpacity>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: AUTH_SURFACE },
  container: { padding: 24, paddingTop: 56, paddingBottom: 40 },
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
  passwordRow: { marginBottom: 4 },
  passwordInput: { marginBottom: 6 },
  toggle: { color: COLORS.primary, textAlign: 'right', fontWeight: '600', marginBottom: 8 },
  inlineError: { color: '#ef4444', fontSize: 13, marginBottom: 12 },
  btn: {
    backgroundColor: COLORS.primary,
    height: 52,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  btnDisabled: { opacity: 0.5 },
  btnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  secondaryLink: { marginTop: 20, alignItems: 'center' },
  secondaryLinkText: { color: COLORS.primary, fontSize: 15, fontWeight: '600' },
});
