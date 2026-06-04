import React from 'react';
import {
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { BrandLogo } from '../components/BrandLogo';
import { TAGLINE } from '../config';
import { brand, brandGradient } from '../constants/brand';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import type { AuthStackParamList } from '../navigation/types';
import { PressableScale } from '../components/ui/PressableScale';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<AuthStackParamList, 'Landing'>;

export function LandingScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();

  return (
    <View style={styles.root}>
      <LinearGradient colors={[...brandGradient]} style={StyleSheet.absoluteFill} />
      <StatusBar
        barStyle="light-content"
        backgroundColor={brand.splashBackground}
        translucent={Platform.OS === 'android'}
      />
      <View
        style={[
          styles.container,
          { paddingTop: insets.top, paddingBottom: insets.bottom },
        ]}
      >
        <View style={styles.topSection}>
          <BrandLogo size={108} showTile={false} />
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
            <Text style={styles.primaryBtnText}>Sign Up</Text>
          </PressableScale>

          <PressableScale
            style={styles.secondaryBtn}
            onPress={() => {
              void hapticMedium();
              navigation.navigate('Login');
            }}
            enableHaptic={false}
          >
            <Text style={styles.secondaryBtnText}>Log In</Text>
          </PressableScale>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  container: { flex: 1 },
  topSection: {
    flex: 2,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.xl,
    gap: spacing.md,
  },
  title: {
    fontSize: 36,
    fontWeight: '700',
    color: colors.white,
    letterSpacing: -0.5,
    marginTop: spacing.sm,
  },
  tagline: {
    ...typography.body,
    color: 'rgba(255,255,255,0.78)',
    textAlign: 'center',
  },
  coverageLine: {
    fontSize: 12,
    color: 'rgba(255,255,255,0.55)',
    letterSpacing: 0.3,
    textAlign: 'center',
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
    color: brand.gradientTop,
  },
  secondaryBtn: {
    height: 56,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: 'rgba(255,255,255,0.45)',
    backgroundColor: 'rgba(255,255,255,0.08)',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.base,
  },
  secondaryBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
});
