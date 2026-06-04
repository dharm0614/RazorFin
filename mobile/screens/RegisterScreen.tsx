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
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import DateTimePicker from '@react-native-community/datetimepicker';

import { referral } from '../api/client';
import { COLORS } from '../config';
import { LIGHT_PLACEHOLDER, LIGHT_TEXT_INPUT } from '../constants/textInput';
import { useAuth } from '../context/AuthContext';
import type { AuthStackParamList } from '../navigation/types';
import { formatApiError, isEmailAlreadyRegisteredError } from '../utils/apiErrors';

type Props = NativeStackScreenProps<AuthStackParamList, 'Register'>;

/** Auth screens use a light surface — never use theme textPrimary (white) here. */
const AUTH_TEXT = LIGHT_TEXT_INPUT.color;
const AUTH_SURFACE = '#FFFFFF';

const INLINE_ERROR = {
  color: '#ef4444',
  fontSize: 13,
  marginTop: 6,
} as const;

function formatDateISO(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function formatDateDisplay(d: Date): string {
  return d.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

export function RegisterScreen({ navigation }: Props) {
  const { register } = useAuth();
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [dateOfBirth, setDateOfBirth] = useState(() => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - 25);
    return d;
  });
  const [showDatePicker, setShowDatePicker] = useState(false);
  const [loading, setLoading] = useState(false);
  const [emailError, setEmailError] = useState<'duplicate' | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [showReferralInput, setShowReferralInput] = useState(false);
  const [referralCode, setReferralCode] = useState('');

  const passwordsMatch =
    password.length > 0 && confirmPassword.length > 0 && password === confirmPassword;

  const canSubmit =
    firstName.trim().length > 0 &&
    lastName.trim().length > 0 &&
    email.trim().length > 0 &&
    password.length >= 8 &&
    passwordsMatch;

  const clearErrors = () => {
    setEmailError(null);
    setSubmitError(null);
    setValidationError(null);
  };

  const onCreateAccount = async () => {
    clearErrors();

    if (!canSubmit) {
      if (password !== confirmPassword) {
        setValidationError('Passwords do not match');
      } else {
        setValidationError(
          'Please complete all fields. Password must be at least 8 characters.'
        );
      }
      return;
    }

    setLoading(true);
    try {
      await register({
        email: email.trim().toLowerCase(),
        password,
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        date_of_birth: formatDateISO(dateOfBirth),
      });

      if (referralCode.trim()) {
        try {
          await referral.apply(referralCode.trim());
        } catch (error) {
          console.log('Referral apply failed:', error);
        }
      }
    } catch (error) {
      if (isEmailAlreadyRegisteredError(error)) {
        setEmailError('duplicate');
      } else {
        setSubmitError(
          formatApiError(error, 'Registration failed. Please try again.')
        );
      }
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
        <TouchableOpacity onPress={() => navigation.goBack()}>
          <Text style={styles.back}>← Back</Text>
        </TouchableOpacity>

        <Text style={styles.heading}>Create your account</Text>

        <Text style={styles.fieldLabel}>First name</Text>
        <TextInput
          style={styles.input}
          placeholder="First name"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          autoCapitalize="words"
          value={firstName}
          onChangeText={(text) => {
            setFirstName(text);
            clearErrors();
          }}
        />

        <Text style={styles.fieldLabel}>Last name</Text>
        <TextInput
          style={styles.input}
          placeholder="Last name"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          autoCapitalize="words"
          value={lastName}
          onChangeText={(text) => {
            setLastName(text);
            clearErrors();
          }}
        />

        <Text style={styles.fieldLabel}>Email</Text>
        <TextInput
          style={styles.input}
          placeholder="Email"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          autoCapitalize="none"
          keyboardType="email-address"
          autoComplete="email"
          value={email}
          onChangeText={(text) => {
            setEmail(text);
            clearErrors();
          }}
        />
        {emailError === 'duplicate' ? (
          <Text style={styles.inlineError}>
            An account with this email already exists.{' '}
            <Text
              style={styles.inlineLink}
              onPress={() => navigation.navigate('Login')}
            >
              Try signing in instead.
            </Text>
          </Text>
        ) : null}

        <Text style={styles.fieldLabel}>Password</Text>
        <TextInput
          style={styles.input}
          placeholder="Password (8+ characters)"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          secureTextEntry={!showPassword}
          autoComplete="password-new"
          value={password}
          onChangeText={(text) => {
            setPassword(text);
            clearErrors();
          }}
        />

        <Text style={styles.fieldLabel}>Confirm password</Text>
        <TextInput
          style={[
            styles.input,
            confirmPassword.length > 0 && !passwordsMatch && styles.inputError,
          ]}
          placeholder="Confirm password"
          placeholderTextColor={LIGHT_PLACEHOLDER}
          secureTextEntry={!showPassword}
          value={confirmPassword}
          onChangeText={(text) => {
            setConfirmPassword(text);
            clearErrors();
          }}
        />
        {confirmPassword.length > 0 && !passwordsMatch ? (
          <Text style={styles.inlineError}>Passwords do not match</Text>
        ) : null}
        <TouchableOpacity onPress={() => setShowPassword(!showPassword)}>
          <Text style={styles.toggle}>{showPassword ? 'Hide' : 'Show'} passwords</Text>
        </TouchableOpacity>

        <TouchableOpacity onPress={() => setShowReferralInput((v) => !v)}>
          <Text style={styles.referralToggle}>
            {showReferralInput ? 'Hide referral code' : 'Have a referral code?'}
          </Text>
        </TouchableOpacity>
        {showReferralInput ? (
          <TextInput
            style={styles.input}
            placeholder="RAZOR code (optional)"
            placeholderTextColor={LIGHT_PLACEHOLDER}
            autoCapitalize="characters"
            value={referralCode}
            onChangeText={setReferralCode}
          />
        ) : null}

        <Text style={styles.fieldLabel}>Date of birth</Text>
        <TouchableOpacity
          style={styles.dateField}
          onPress={() => setShowDatePicker(true)}
          accessibilityRole="button"
          accessibilityLabel="Select date of birth"
        >
          <Text style={styles.dateText}>{formatDateDisplay(dateOfBirth)}</Text>
        </TouchableOpacity>
        {showDatePicker ? (
          <DateTimePicker
            value={dateOfBirth}
            mode="date"
            display={Platform.OS === 'ios' ? 'spinner' : 'default'}
            maximumDate={new Date()}
            themeVariant="light"
            textColor={AUTH_TEXT}
            style={styles.datePicker}
            onChange={(event, selected) => {
              if (Platform.OS === 'android') {
                setShowDatePicker(false);
              }
              if (event.type !== 'dismissed' && selected) {
                setDateOfBirth(selected);
              }
            }}
          />
        ) : null}
        {Platform.OS === 'ios' && showDatePicker ? (
          <TouchableOpacity onPress={() => setShowDatePicker(false)}>
            <Text style={styles.doneDate}>Done</Text>
          </TouchableOpacity>
        ) : null}

        {validationError ? (
          <Text style={styles.inlineError}>{validationError}</Text>
        ) : null}

        <TouchableOpacity
          style={[styles.btn, (!canSubmit || loading) && styles.btnDisabled]}
          onPress={onCreateAccount}
          disabled={!canSubmit || loading}
        >
          {loading ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.btnText}>Create Account</Text>
          )}
        </TouchableOpacity>

        {submitError ? <Text style={styles.inlineError}>{submitError}</Text> : null}

        <TouchableOpacity onPress={() => navigation.navigate('Login')}>
          <Text style={styles.link}>Already have an account? Sign in</Text>
        </TouchableOpacity>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: AUTH_SURFACE },
  container: { padding: 24, paddingTop: 56, paddingBottom: 40 },
  back: { color: COLORS.primary, fontSize: 16, fontWeight: '600', marginBottom: 16 },
  heading: { fontSize: 26, fontWeight: '700', color: AUTH_TEXT, marginBottom: 20 },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: '#4B5563', marginBottom: 6 },
  input: {
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 14,
    fontSize: 16,
    marginBottom: 14,
    ...LIGHT_TEXT_INPUT,
  },
  dateField: {
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 14,
    marginBottom: 14,
    justifyContent: 'center',
    ...LIGHT_TEXT_INPUT,
  },
  inputError: { borderColor: COLORS.red },
  inlineError: INLINE_ERROR,
  inlineLink: {
    color: COLORS.primary,
    fontWeight: '600',
    textDecorationLine: 'underline',
  },
  toggle: { color: COLORS.primary, textAlign: 'right', marginBottom: 14, fontWeight: '600' },
  referralToggle: {
    color: COLORS.primary,
    fontWeight: '600',
    marginBottom: 10,
  },
  dateText: { fontSize: 16, color: AUTH_TEXT, fontWeight: '500' },
  datePicker: {
    backgroundColor: AUTH_SURFACE,
    marginBottom: 8,
  },
  doneDate: { color: COLORS.primary, textAlign: 'right', marginBottom: 12, fontWeight: '600' },
  btn: {
    backgroundColor: COLORS.primary,
    height: 52,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  btnDisabled: { opacity: 0.45 },
  btnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  link: { color: COLORS.primary, textAlign: 'center', marginTop: 24, fontWeight: '600' },
});
