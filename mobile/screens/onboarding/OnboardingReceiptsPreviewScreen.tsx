import React from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { OnboardingStepHeader } from '../../components/onboarding/OnboardingStepHeader';
import { HighlightedText } from '../../components/HighlightedText';
import { useAuth } from '../../context/AuthContext';
import { PressableScale } from '../../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../../constants/theme';
import { useOnboardingFlow } from '../../context/OnboardingFlowContext';
import { navigationRef } from '../../navigation/navigationRef';
import { completeOnboardingForUser } from '../../utils/completeOnboarding';
import { isBypassAccountEmail } from '../../utils/reviewer';
import type { OnboardingStackParamList } from '../../navigation/types';
import { formatFilingSubtext } from '../../utils/filingActivity';

type Props = NativeStackScreenProps<OnboardingStackParamList, 'OnboardingReceiptsPreview'>;

const OUTCOMES = [
  {
    icon: 'notifications-outline' as const,
    text: 'Know the moment something changes in a company you own.',
  },
  {
    icon: 'document-text-outline' as const,
    text: 'Read what changed in the actual SEC document with the exact sentence highlighted.',
  },
  {
    icon: 'chatbubble-ellipses-outline' as const,
    text: 'Ask our AI anything and get answers sourced directly from their filings.',
  },
];

export function OnboardingReceiptsPreviewScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { teaser } = useOnboardingFlow();

  const goToPlanSelection = () => {
    if (navigationRef.isReady()) {
      navigationRef.navigate('PlanSelection', { fromOnboarding: true });
    }
  };

  if (!teaser) {
    return (
      <View style={styles.centered}>
        <Text style={typography.body}>Loading preview…</Text>
      </View>
    );
  }

  const previewText =
    teaser.filing_excerpt.length > 600
      ? `${teaser.filing_excerpt.slice(0, 600)}…`
      : teaser.filing_excerpt;

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.lg }]}>
      <ScrollView
        contentContainerStyle={[styles.scroll, { paddingBottom: insets.bottom + spacing['3xl'] }]}
        showsVerticalScrollIndicator={false}
      >
        <OnboardingStepHeader step={5} title="Filing intelligence preview" />
        <Text style={styles.heading}>See exactly what changed</Text>
        <Text style={styles.meta}>
          {teaser.company_name} · {formatFilingSubtext(teaser.filing_type, teaser.filed_at)}
        </Text>

        <View style={styles.previewWrap}>
          <View style={styles.previewInner}>
            <HighlightedText
              text={previewText}
              highlightStart={teaser.highlight_start}
              highlightEnd={Math.min(teaser.highlight_end, previewText.length)}
              style={styles.previewText}
              dimSurrounding
            />
          </View>
          <View style={styles.blurOverlay} pointerEvents="none">
            <View style={styles.blurFadeTop} />
            <View style={styles.blurBody} />
          </View>
          <PressableScale style={styles.gatedTap} onPress={goToPlanSelection}>
            <Ionicons name="lock-closed" size={14} color={colors.textSecondary} />
            <Text style={styles.gatedTapText}>Tap to unlock full filing</Text>
          </PressableScale>
        </View>

        <View style={styles.outcomes}>
          {OUTCOMES.map((item) => (
            <View key={item.text} style={styles.outcomeRow}>
              <View style={styles.outcomeIcon}>
                <Ionicons name={item.icon} size={20} color={colors.accentGreen} />
              </View>
              <Text style={styles.outcomeText}>{item.text}</Text>
            </View>
          ))}
        </View>

        <PressableScale
          style={styles.trialBtn}
          onPress={() => {
            if (bypassPaywall) {
              void finishOnboarding();
              return;
            }
            goToPlanSelection();
          }}
        >
          <Text style={styles.trialBtnText}>
            {bypassPaywall ? 'Continue to app' : 'Start Free Trial'}
          </Text>
        </PressableScale>
        {!bypassPaywall ? (
          <Text style={styles.trialNote}>14-day free trial · Cancel anytime</Text>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  centered: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  scroll: {
    paddingHorizontal: spacing.xl,
  },
  heading: {
    fontSize: 26,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  meta: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.xl,
  },
  previewWrap: {
    position: 'relative',
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.backgroundSubtle,
    overflow: 'hidden',
    marginBottom: spacing['2xl'],
    minHeight: 220,
  },
  previewInner: {
    padding: spacing.lg,
    paddingBottom: spacing['3xl'],
  },
  previewText: {
    ...typography.body,
    fontSize: 15,
    lineHeight: 24,
    color: colors.textPrimary,
  },
  blurOverlay: {
    ...StyleSheet.absoluteFillObject,
  },
  blurFadeTop: {
    height: 80,
    backgroundColor: 'transparent',
  },
  blurBody: {
    flex: 1,
    backgroundColor: 'rgba(255,255,255,0.72)',
  },
  gatedTap: {
    position: 'absolute',
    bottom: spacing.md,
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    backgroundColor: colors.white,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
  },
  gatedTapText: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  outcomes: {
    gap: spacing.lg,
    marginBottom: spacing['2xl'],
  },
  outcomeRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
  },
  outcomeIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.receiptCurrentBg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  outcomeText: {
    flex: 1,
    ...typography.body,
    color: colors.textPrimary,
    lineHeight: 22,
  },
  trialBtn: {
    height: 56,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.sm,
  },
  trialBtnText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
  trialNote: {
    textAlign: 'center',
    fontSize: 13,
    color: colors.textTertiary,
  },
});
