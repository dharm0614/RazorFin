import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  Alert,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { auth } from '../api/client';
import type { AuthStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<AuthStackParamList, 'ForgotPassword'>;

export function ForgotPasswordScreen({ navigation }: Props) {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);

  const handleSend = async () => {
    if (!email.trim()) {
      Alert.alert('Error', 'Please enter your email address.');
      return;
    }

    setLoading(true);
    try {
      await auth.forgotPassword(email.trim().toLowerCase());
      setSent(true);
    } catch {
      // Always show success to prevent email enumeration
      setSent(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={{ flex: 1, backgroundColor: '#0A0A0F' }}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <ScrollView contentContainerStyle={{ flexGrow: 1 }} keyboardShouldPersistTaps="handled">
        <View style={{ paddingTop: 60, paddingHorizontal: 24, paddingBottom: 32 }}>
          <TouchableOpacity
            onPress={() => (sent ? navigation.navigate('Login') : navigation.goBack())}
            style={{
              width: 40,
              height: 40,
              borderRadius: 20,
              backgroundColor: '#141420',
              alignItems: 'center',
              justifyContent: 'center',
              marginBottom: 32,
              borderWidth: 1,
              borderColor: '#1E1E2E',
            }}
            activeOpacity={0.75}
          >
            <Ionicons name="arrow-back" size={20} color="#FFFFFF" />
          </TouchableOpacity>

          {!sent ? (
            <>
              <Text
                style={{
                  color: '#FFFFFF',
                  fontSize: 28,
                  fontWeight: '700',
                  marginBottom: 8,
                }}
              >
                Forgot password?
              </Text>
              <Text style={{ color: '#8B8FA8', fontSize: 15, lineHeight: 22 }}>
                Enter your email and we will send you a link to reset your password.
              </Text>
            </>
          ) : (
            <>
              <View
                style={{
                  width: 64,
                  height: 64,
                  borderRadius: 32,
                  backgroundColor: '#0D2B1A',
                  alignItems: 'center',
                  justifyContent: 'center',
                  marginBottom: 24,
                  borderWidth: 1,
                  borderColor: '#00D26A',
                }}
              >
                <Ionicons name="mail-outline" size={30} color="#00D26A" />
              </View>
              <Text
                style={{
                  color: '#FFFFFF',
                  fontSize: 28,
                  fontWeight: '700',
                  marginBottom: 8,
                }}
              >
                Check your email
              </Text>
              <Text style={{ color: '#8B8FA8', fontSize: 15, lineHeight: 22 }}>
                If an account exists for {email.trim().toLowerCase()} you will receive a password
                reset link shortly. Check your spam folder if you do not see it.
              </Text>
            </>
          )}
        </View>

        {!sent && (
          <View style={{ paddingHorizontal: 24 }}>
            <Text
              style={{
                color: '#8B8FA8',
                fontSize: 13,
                fontWeight: '600',
                marginBottom: 8,
              }}
            >
              EMAIL ADDRESS
            </Text>
            <TextInput
              style={{
                backgroundColor: '#141420',
                borderRadius: 12,
                borderWidth: 1,
                borderColor: '#2A2A3A',
                paddingHorizontal: 16,
                paddingVertical: 14,
                color: '#FFFFFF',
                fontSize: 15,
                marginBottom: 24,
              }}
              placeholder="Enter your email"
              placeholderTextColor="#4B5563"
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
              autoCorrect={false}
              autoFocus
            />

            <TouchableOpacity
              onPress={() => void handleSend()}
              disabled={loading || !email.trim()}
              activeOpacity={0.8}
              style={{
                backgroundColor: email.trim() ? '#00D26A' : '#141420',
                borderRadius: 14,
                paddingVertical: 16,
                alignItems: 'center',
                borderWidth: 1,
                borderColor: email.trim() ? '#00D26A' : '#2A2A3A',
              }}
            >
              <Text
                style={{
                  color: email.trim() ? '#000000' : '#4B5563',
                  fontSize: 16,
                  fontWeight: '700',
                }}
              >
                {loading ? 'Sending...' : 'Send Reset Link'}
              </Text>
            </TouchableOpacity>
          </View>
        )}

        {sent && (
          <View style={{ paddingHorizontal: 24 }}>
            <TouchableOpacity
              onPress={() => navigation.navigate('Login')}
              activeOpacity={0.8}
              style={{
                backgroundColor: '#00D26A',
                borderRadius: 14,
                paddingVertical: 16,
                alignItems: 'center',
              }}
            >
              <Text style={{ color: '#000000', fontSize: 16, fontWeight: '700' }}>
                Back to Login
              </Text>
            </TouchableOpacity>
          </View>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
