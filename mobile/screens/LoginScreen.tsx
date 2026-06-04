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

import { BrandLogo } from '../components/BrandLogo';
import { COLORS } from '../config';
import { LIGHT_PLACEHOLDER, LIGHT_TEXT_INPUT } from '../constants/textInput';
import { useAuth } from '../context/AuthContext';
import type { AuthStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<AuthStackParamList, 'Login'>;

const AUTH_TEXT = LIGHT_TEXT_INPUT.color;
const AUTH_SURFACE = '#FFFFFF';

const INLINE_ERROR = {
  color: '#ef4444',
  fontSize: 13,
  marginTop: 6,
} as const;

export function LoginScreen({ navigation }: Props) {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const onLogin = async () => {
    setPasswordError(null);
    setFormError(null);

    if (!email.trim() || !password) {
      setFormError('Enter email and password');
      return;
    }

    setLoading(true);
    try {
      await login(email.trim().toLowerCase(), password);
    } catch {
      setPassword('');
      setPasswordError('Incorrect email or password. Please try again.');
    } finally {
      setLoading(false);
    }
  };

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

        <BrandLogo size={72} showTile={false} style={styles.logo} />
        <Text style={styles.title}>Welcome back</Text>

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
            setPasswordError(null);
            setFormError(null);
          }}
        />

        <Text style={styles.label}>Password</Text>
        <View style={styles.passwordRow}>
          <TextInput
            style={[styles.input, styles.passwordInput]}
            placeholder="Your password"
            placeholderTextColor={LIGHT_PLACEHOLDER}
            secureTextEntry={!showPassword}
            autoComplete="password"
            value={password}
            onChangeText={(text) => {
              setPassword(text);
              setPasswordError(null);
              setFormError(null);
            }}
          />
          <TouchableOpacity
            onPress={() => setShowPassword(!showPassword)}
            activeOpacity={0.8}
          >
            <Text style={styles.toggle}>{showPassword ? 'Hide' : 'Show'}</Text>
          </TouchableOpacity>
        </View>
        {passwordError ? <Text style={styles.inlineError}>{passwordError}</Text> : null}

        <TouchableOpacity
          onPress={() => navigation.navigate('ForgotPassword')}
          activeOpacity={0.8}
          style={styles.forgotWrap}
        >
          <Text style={styles.forgot}>Forgot password?</Text>
        </TouchableOpacity>

        {formError ? <Text style={styles.inlineError}>{formError}</Text> : null}

        <TouchableOpacity
          style={styles.btn}
          onPress={onLogin}
          disabled={loading}
          activeOpacity={0.8}
        >
          {loading ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.btnText}>Sign In</Text>
          )}
        </TouchableOpacity>

        <View style={styles.footer}>
          <Text style={styles.footerText}>Do not have an account? </Text>
          <TouchableOpacity
            onPress={() => navigation.navigate('Register')}
            activeOpacity={0.8}
          >
            <Text style={styles.footerLink}>Start free trial</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: AUTH_SURFACE },
  container: { padding: 24, paddingTop: 56, paddingBottom: 40 },
  back: { marginBottom: 16 },
  backText: { color: COLORS.primary, fontSize: 16, fontWeight: '600' },
  logo: { width: 56, height: 56, alignSelf: 'center', marginBottom: 20 },
  title: {
    fontSize: 28,
    fontWeight: '700',
    color: AUTH_TEXT,
    textAlign: 'center',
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
  inlineError: INLINE_ERROR,
  forgotWrap: { alignSelf: 'flex-end', marginBottom: 24 },
  forgot: {
    color: COLORS.primary,
    fontSize: 14,
    fontWeight: '600',
  },
  btn: {
    backgroundColor: COLORS.primary,
    height: 52,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  btnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  footer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: 28,
    flexWrap: 'wrap',
  },
  footerText: { color: COLORS.gray600, fontSize: 15 },
  footerLink: { color: COLORS.primary, fontSize: 15, fontWeight: '700' },
});
