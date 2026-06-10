/**
 * RazorFin premium dark design system.
 */

import { Platform, TextStyle, ViewStyle } from 'react-native';

import { fontSize as responsiveFontSize } from '../utils/responsive';

export const colors = {
  // Core palette
  background: '#0A0A0F',
  backgroundSubtle: '#0A0A0F',
  cardBackground: '#141420',
  cardGradientEnd: '#0D1F14',

  primaryDark: '#00B85C',
  primaryLight: '#00B85C',
  accentGreen: '#00B85C',
  accentAmber: '#FFB800',
  accentBlue: '#4DA6FF',

  border: '#1E1E2E',
  borderLight: '#1E1E2E',
  inputBackground: '#141420',

  textPrimary: '#FFFFFF',
  textSecondary: '#8B8FA8',
  textTertiary: '#8B8FA8',

  success: '#00B85C',
  warning: '#FFB800',
  danger: '#FF4444',
  gold: '#FFB800',
  white: '#FFFFFF',

  // Semantic surfaces
  highlight: 'rgba(255, 184, 0, 0.15)',
  highlightBorder: '#FFB800',
  highlightGlow: 'rgba(255, 184, 0, 0.3)',
  receiptPreviousBg: 'rgba(255, 68, 68, 0.15)',
  receiptCurrentBg: 'rgba(0, 184, 92, 0.15)',
  diffDeleteBg: 'rgba(255, 68, 68, 0.15)',
  diffInsertBg: 'rgba(0, 184, 92, 0.15)',
  userBubble: '#0D2618',
  unreadTint: '#141420',
  citationBg: '#141420',
  citationText: '#00B85C',
  citationBorder: '#1E1E2E',
  referralBg: '#141420',
  referralBorder: '#1E1E2E',
  settingsGroupedBg: '#0A0A0F',
  dotInactive: '#1E1E2E',
  sheetHandle: '#1E1E2E',
  overlay: 'rgba(0,0,0,0.72)',
  glowGreen: 'rgba(0, 184, 92, 0.45)',
  glowAmber: 'rgba(255, 184, 0, 0.5)',
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  base: 16,
  lg: 20,
  xl: 24,
  '2xl': 32,
  '3xl': 40,
  '4xl': 48,
  '5xl': 64,
} as const;

export const radius = {
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  full: 9999,
} as const;

export const shadows = {
  subtle: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 6,
    elevation: 2,
  } satisfies ViewStyle,
  card: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.35,
    shadowRadius: 12,
    elevation: 4,
  } satisfies ViewStyle,
  modal: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.45,
    shadowRadius: 20,
    elevation: 8,
  } satisfies ViewStyle,
  glowGreen: {
    shadowColor: colors.accentGreen,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.35,
    shadowRadius: 8,
    elevation: 0,
  } satisfies ViewStyle,
  glowAmber: {
    shadowColor: colors.accentAmber,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.4,
    shadowRadius: 10,
    elevation: 0,
  } satisfies ViewStyle,
} as const;

const fontFamily = Platform.select({
  ios: 'System',
  android: 'Roboto',
  default: 'System',
});

export const typography = {
  display: {
    fontFamily,
    fontSize: responsiveFontSize.xlarge,
    fontWeight: '700',
    letterSpacing: -0.5,
    color: colors.textPrimary,
  } satisfies TextStyle,
  headline: {
    fontFamily,
    fontSize: responsiveFontSize.large,
    fontWeight: '700',
    letterSpacing: -0.3,
    color: colors.textPrimary,
  } satisfies TextStyle,
  title: {
    fontFamily,
    fontSize: responsiveFontSize.title,
    fontWeight: '700',
    letterSpacing: -0.2,
    color: colors.textPrimary,
  } satisfies TextStyle,
  body: {
    fontFamily,
    fontSize: responsiveFontSize.body,
    fontWeight: '400',
    letterSpacing: 0,
    color: colors.textPrimary,
  } satisfies TextStyle,
  caption: {
    fontFamily,
    fontSize: responsiveFontSize.small,
    fontWeight: '300',
    letterSpacing: 0.1,
    color: colors.textSecondary,
  } satisfies TextStyle,
  micro: {
    fontFamily,
    fontSize: responsiveFontSize.xs,
    fontWeight: '300',
    letterSpacing: 0.4,
    color: colors.textTertiary,
  } satisfies TextStyle,
  label: {
    fontFamily,
    fontSize: responsiveFontSize.xs,
    fontWeight: '600',
    letterSpacing: 1.2,
    textTransform: 'uppercase',
    color: colors.accentAmber,
  } satisfies TextStyle,
} as const;

export const legacyColors = {
  splash: colors.background,
  primary: colors.accentGreen,
  primaryDark: colors.accentGreen,
  white: colors.white,
  text: colors.textPrimary,
  textMuted: colors.textSecondary,
  gray100: colors.cardBackground,
  gray200: colors.border,
  gray600: colors.textSecondary,
  green: colors.success,
  yellow: colors.warning,
  red: colors.danger,
  highlight: colors.highlight,
  oldTextBg: colors.receiptPreviousBg,
  newTextBg: colors.receiptCurrentBg,
};

export function healthColor(score: number, colorToken?: string | null): string {
  if (colorToken) {
    switch (colorToken) {
      case 'green':
        return colors.success;
      case 'light_green':
        return '#4ade80';
      case 'yellow':
        return colors.warning;
      case 'orange':
        return '#f97316';
      case 'red':
        return colors.danger;
      default:
        break;
    }
  }
  if (score >= 85) return colors.success;
  if (score >= 70) return '#4ade80';
  if (score >= 55) return colors.warning;
  if (score >= 40) return '#f97316';
  return colors.danger;
}

export function healthLabel(score: number | null | undefined): string {
  if (score == null || Number.isNaN(score)) return '—';
  if (score >= 85) return 'Strong';
  if (score >= 70) return 'Stable';
  if (score >= 55) return 'Watch';
  if (score >= 40) return 'Caution';
  return 'Alert';
}

export const screenTransition = {
  animation: 'slide_from_right' as const,
  animationDuration: 280,
};
