import React, { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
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
import DateTimePicker from '@react-native-community/datetimepicker';

import { subscriptions } from '../api/client';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';
import type { AuthStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<AuthStackParamList, 'Register'>;
type Plan = 'gold' | 'platinum';
type Step = 1 | 2;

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

function ProgressBar({ step }: { step: Step }) {
  const pct = step === 1 ? 0.5 : 1;
  return (
    <View style={styles.progressTrack}>
      <View style={[styles.progressFill, { width: `${pct * 100}%` }]} />
    </View>
  );
}

export function RegisterScreen({ navigation }: Props) {
  const { register, refreshUser } = useAuth();
  const [step, setStep] = useState<Step>(1);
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
  const [plan, setPlan] = useState<Plan>('gold');
  const [cardNumber, setCardNumber] = useState('');
  const [expiry, setExpiry] = useState('');
  const [cvc, setCvc] = useState('');
  const [loading, setLoading] = useState(false);

  const passwordsMatch =
    password.length > 0 && confirmPassword.length > 0 && password === confirmPassword;

  const canContinueStep1 =
    firstName.trim().length > 0 &&
    lastName.trim().length > 0 &&
    email.trim().length > 0 &&
    password.length >= 8 &&
    passwordsMatch;

  const onContinue = () => {
    if (!canContinueStep1) {
      if (password !== confirmPassword) {
        Alert.alert('Error', 'Passwords do not match');
      } else {
        Alert.alert('Error', 'Please complete all fields. Password must be at least 8 characters.');
      }
      return;
    }
    setStep(2);
  };

  const onSubscribe = async () => {
    if (!cardNumber.trim()) {
      Alert.alert('Payment', 'Enter card details to start your free trial');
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
      await subscriptions.create(plan);
      await refreshUser();
    } catch {
      Alert.alert(
        'Registration failed',
        'Could not complete signup. Check your details and try again.'
      );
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
        <TouchableOpacity onPress={() => (step === 1 ? navigation.goBack() : setStep(1))}>
          <Text style={styles.back}>← {step === 1 ? 'Back' : 'Step 1'}</Text>
        </TouchableOpacity>

        <Text style={styles.stepLabel}>Step {step} of 2</Text>
        <ProgressBar step={step} />

        {step === 1 ? (
          <>
            <Text style={styles.heading}>Create your account</Text>

            <Text style={styles.fieldLabel}>First name</Text>
            <TextInput
              style={styles.input}
              placeholder="First name"
              autoCapitalize="words"
              value={firstName}
              onChangeText={setFirstName}
            />

            <Text style={styles.fieldLabel}>Last name</Text>
            <TextInput
              style={styles.input}
              placeholder="Last name"
              autoCapitalize="words"
              value={lastName}
              onChangeText={setLastName}
            />

            <Text style={styles.fieldLabel}>Email</Text>
            <TextInput
              style={styles.input}
              placeholder="Email"
              autoCapitalize="none"
              keyboardType="email-address"
              value={email}
              onChangeText={setEmail}
            />

            <Text style={styles.fieldLabel}>Password</Text>
            <TextInput
              style={styles.input}
              placeholder="Password (8+ characters)"
              secureTextEntry={!showPassword}
              value={password}
              onChangeText={setPassword}
            />

            <Text style={styles.fieldLabel}>Confirm password</Text>
            <TextInput
              style={[
                styles.input,
                confirmPassword.length > 0 && !passwordsMatch && styles.inputError,
              ]}
              placeholder="Confirm password"
              secureTextEntry={!showPassword}
              value={confirmPassword}
              onChangeText={setConfirmPassword}
            />
            {confirmPassword.length > 0 && !passwordsMatch && (
              <Text style={styles.errorText}>Passwords do not match</Text>
            )}
            <TouchableOpacity onPress={() => setShowPassword(!showPassword)}>
              <Text style={styles.toggle}>{showPassword ? 'Hide' : 'Show'} passwords</Text>
            </TouchableOpacity>

            <Text style={styles.fieldLabel}>Date of birth</Text>
            <TouchableOpacity style={styles.input} onPress={() => setShowDatePicker(true)}>
              <Text style={styles.dateText}>{formatDateDisplay(dateOfBirth)}</Text>
            </TouchableOpacity>
            {showDatePicker && (
              <DateTimePicker
                value={dateOfBirth}
                mode="date"
                display={Platform.OS === 'ios' ? 'spinner' : 'default'}
                maximumDate={new Date()}
                onChange={(event, selected) => {
                  if (Platform.OS === 'android') {
                    setShowDatePicker(false);
                  }
                  if (event.type !== 'dismissed' && selected) {
                    setDateOfBirth(selected);
                  }
                }}
              />
            )}
            {Platform.OS === 'ios' && showDatePicker && (
              <TouchableOpacity onPress={() => setShowDatePicker(false)}>
                <Text style={styles.doneDate}>Done</Text>
              </TouchableOpacity>
            )}

            <TouchableOpacity
              style={[styles.btn, !canContinueStep1 && styles.btnDisabled]}
              onPress={onContinue}
              disabled={!canContinueStep1}
            >
              <Text style={styles.btnText}>Continue</Text>
            </TouchableOpacity>
          </>
        ) : (
          <>
            <Text style={styles.heading}>Choose your plan</Text>

            <TouchableOpacity
              style={[styles.planCard, plan === 'gold' && styles.planSelected]}
              onPress={() => setPlan('gold')}
            >
              <Text style={styles.planName}>RazorFin Gold</Text>
              <Text style={styles.planPrice}>$50 / month</Text>
              <Text style={styles.planDetail}>15 companies · 100 AI credits/mo</Text>
              <Text style={styles.planDetail}>14-day free trial</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.planCard, plan === 'platinum' && styles.planSelected]}
              onPress={() => setPlan('platinum')}
            >
              <Text style={styles.planName}>RazorFin Platinum</Text>
              <Text style={styles.planPrice}>$120 / month</Text>
              <Text style={styles.planDetail}>Unlimited companies & AI credits</Text>
              <Text style={styles.planDetail}>14-day free trial</Text>
            </TouchableOpacity>

            <Text style={styles.fieldLabel}>Card number</Text>
            <TextInput
              style={styles.input}
              placeholder="4242 4242 4242 4242"
              keyboardType="number-pad"
              value={cardNumber}
              onChangeText={setCardNumber}
            />
            <View style={styles.row}>
              <View style={styles.half}>
                <Text style={styles.fieldLabel}>Expiry</Text>
                <TextInput
                  style={styles.input}
                  placeholder="MM/YY"
                  value={expiry}
                  onChangeText={setExpiry}
                />
              </View>
              <View style={styles.half}>
                <Text style={styles.fieldLabel}>CVC</Text>
                <TextInput
                  style={styles.input}
                  placeholder="CVC"
                  keyboardType="number-pad"
                  secureTextEntry
                  value={cvc}
                  onChangeText={setCvc}
                />
              </View>
            </View>

            <TouchableOpacity style={styles.btn} onPress={onSubscribe} disabled={loading}>
              {loading ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.btnText}>Subscribe & Start Trial</Text>
              )}
            </TouchableOpacity>
            <Text style={styles.trialNote}>
              Your trial starts today. You will not be charged for 14 days.
            </Text>
          </>
        )}

        <TouchableOpacity onPress={() => navigation.navigate('Login')}>
          <Text style={styles.link}>Already have an account? Sign in</Text>
        </TouchableOpacity>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: COLORS.white },
  container: { padding: 24, paddingTop: 56, paddingBottom: 40 },
  back: { color: COLORS.primary, fontSize: 16, fontWeight: '600', marginBottom: 16 },
  stepLabel: { fontSize: 13, color: COLORS.gray600, fontWeight: '600', marginBottom: 8 },
  progressTrack: {
    height: 4,
    backgroundColor: COLORS.gray200,
    borderRadius: 2,
    marginBottom: 24,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: COLORS.primary,
    borderRadius: 2,
  },
  heading: { fontSize: 26, fontWeight: '700', color: COLORS.text, marginBottom: 20 },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: COLORS.gray600, marginBottom: 6 },
  input: {
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 14,
    fontSize: 16,
    color: COLORS.text,
    marginBottom: 14,
    justifyContent: 'center',
  },
  inputError: { borderColor: COLORS.red },
  errorText: { color: COLORS.red, marginTop: -10, marginBottom: 10, fontSize: 13 },
  toggle: { color: COLORS.primary, textAlign: 'right', marginBottom: 14, fontWeight: '600' },
  dateText: { fontSize: 16, color: COLORS.text },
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
  planCard: {
    borderWidth: 2,
    borderColor: COLORS.gray200,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
  },
  planSelected: { borderColor: COLORS.primary, backgroundColor: '#f0fdf4' },
  planName: { fontSize: 18, fontWeight: '700', color: COLORS.primary },
  planPrice: { fontSize: 16, marginTop: 4, color: COLORS.text },
  planDetail: { fontSize: 14, color: COLORS.gray600, marginTop: 2 },
  row: { flexDirection: 'row', gap: 12 },
  half: { flex: 1 },
  trialNote: {
    textAlign: 'center',
    color: COLORS.gray600,
    fontSize: 13,
    marginTop: 12,
    lineHeight: 18,
  },
  link: { color: COLORS.primary, textAlign: 'center', marginTop: 24, fontWeight: '600' },
});
