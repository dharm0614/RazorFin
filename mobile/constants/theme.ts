/**
 * RazorFin design system — single source of truth for colors, type, spacing, and elevation.
 */

import { Platform, TextStyle, ViewStyle } from 'react-native';

export const colors = {
  primaryDark: '#0a3d2a',
  primaryLight: '#0d5238',
  accentGreen: '#16a34a',
  background: '#ffffff',
  backgroundSubtle: '#f8fafb',
  cardBackground: '#ffffff',
  border: '#e8eff0',
  borderLight: '#f0f4f5',
  inputBackground: '#f0f4f5',
  textPrimary: '#0a0f0d',
  textSecondary: '#4a5568',
  textTertiary: '#94a3b8',
  success: '#22c55e',
  warning: '#eab308',
  danger: '#ef4444',
  gold: '#f59e0b',
  white: '#ffffff',
  highlight: '#fef9c3',
  receiptPreviousBg: '#fff5f5',
  receiptCurrentBg: '#f0fdf4',
  unreadTint: '#fafffe',
  citationBg: '#dcfce7',
  citationText: '#16a34a',
  referralBg: '#f0fdf4',
  referralBorder: '#bbf7d0',
  settingsGroupedBg: '#f2f2f7',
  dotInactive: '#e2e8f0',
  sheetHandle: '#e2e8f0',
  overlay: 'rgba(0,0,0,0.5)',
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
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.04,
    shadowRadius: 3,
    elevation: 1,
  } satisfies ViewStyle,
  card: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.06,
    shadowRadius: 8,
    elevation: 2,
  } satisfies ViewStyle,
  modal: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.12,
    shadowRadius: 16,
    elevation: 3,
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
    fontSize: 32,
    fontWeight: '700',
    letterSpacing: -0.5,
    color: colors.textPrimary,
  } satisfies TextStyle,
  headline: {
    fontFamily,
    fontSize: 24,
    fontWeight: '600',
    letterSpacing: -0.3,
    color: colors.textPrimary,
  } satisfies TextStyle,
  title: {
    fontFamily,
    fontSize: 18,
    fontWeight: '600',
    letterSpacing: -0.2,
    color: colors.textPrimary,
  } satisfies TextStyle,
  body: {
    fontFamily,
    fontSize: 15,
    fontWeight: '400',
    letterSpacing: 0,
    color: colors.textPrimary,
  } satisfies TextStyle,
  caption: {
    fontFamily,
    fontSize: 13,
    fontWeight: '400',
    letterSpacing: 0.1,
    color: colors.textSecondary,
  } satisfies TextStyle,
  micro: {
    fontFamily,
    fontSize: 11,
    fontWeight: '500',
    letterSpacing: 0.3,
    color: colors.textTertiary,
  } satisfies TextStyle,
} as const;

/** Semantic aliases for legacy imports via config.ts */
export const legacyColors = {
  splash: colors.primaryDark,
  primary: colors.primaryDark,
  primaryDark: colors.primaryLight,
  white: colors.white,
  text: colors.textPrimary,
  textMuted: 'rgba(255,255,255,0.65)',
  gray100: colors.backgroundSubtle,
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
