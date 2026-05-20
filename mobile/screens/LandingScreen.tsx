import React from 'react';
import {
  Image,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { TAGLINE } from '../config';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import type { AuthStackParamList } from '../navigation/types';
import { PressableScale } from '../components/ui/PressableScale';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<AuthStackParamList, 'Landing'>;

export function LandingScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();

  return (
    <LinearGradient
      colors={[colors.primaryDark, colors.primaryLight]}
      style={styles.gradient}
    >
      <StatusBar
        barStyle="light-content"
        backgroundColor={colors.primaryDark}
        translucent={Platform.OS === 'android'}
      />
      <View
        style={[
          styles.container,
          { paddingTop: insets.top, paddingBottom: insets.bottom },
        ]}
      >
        <View style={styles.topSection}>
          <View style={styles.logoGlow}>
            <Image
              source={require('../assets/logo.png')}
              style={styles.logo}
              resizeMode="contain"
            />
          </View>
          <Text style={styles.title}>RazorFin</Text>
          <Text style={styles.tagline}>{TAGLINE}</Text>
          <Text style={styles.coverageLine}>Monitors over 10,000 public companies.</Text>
        </View>

        <View style={styles.bottomSection}>
          <PressableScale
            style={styles.primaryBtn}
            onPress={() => {
              void hapticMedium();
              navigation.navigate('Register');
            }}
            enableHaptic={false}
          >
            <Text style={styles.primaryBtnText}>Start Free Trial</Text>
          </PressableScale>

          <PressableScale
            style={styles.secondaryBtn}
            onPress={() => {
              void hapticMedium();
              navigation.navigate('Login');
            }}
            enableHaptic={false}
          >
            <Text style={styles.secondaryBtnText}>Sign In</Text>
          </PressableScale>

          <Text style={styles.footer}>14-day free trial · Cancel anytime</Text>
        </View>
      </View>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  gradient: { flex: 1 },
  container: { flex: 1 },
  topSection: {
    flex: 2,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.xl,
  },
  logoGlow: {
    shadowColor: '#ffffff',
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.15,
    shadowRadius: 40,
    marginBottom: spacing.xl,
  },
  logo: {
    width: 100,
    height: 100,
  },
  title: {
    fontSize: 36,
    fontWeight: '700',
    color: colors.white,
    letterSpacing: -0.5,
  },
  tagline: {
    ...typography.body,
    color: 'rgba(255,255,255,0.7)',
    marginTop: spacing.md,
    textAlign: 'center',
  },
  coverageLine: {
    fontSize: 12,
    color: 'rgba(255,255,255,0.55)',
    letterSpacing: 0.3,
    textAlign: 'center',
    marginTop: 8,
  },
  bottomSection: {
    flex: 1,
    justifyContent: 'flex-end',
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.base,
  },
  primaryBtn: {
    height: 56,
    borderRadius: radius.lg,
    backgroundColor: colors.white,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.base,
    ...shadows.card,
  },
  primaryBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.primaryDark,
  },
  secondaryBtn: {
    height: 56,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: 'rgba(255,255,255,0.5)',
    backgroundColor: 'transparent',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.base,
  },
  secondaryBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
  footer: {
    fontSize: 12,
    color: 'rgba(255,255,255,0.45)',
    textAlign: 'center',
    lineHeight: 16,
  },
});
