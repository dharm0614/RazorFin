import React, { useMemo } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { OnboardingStepHeader } from '../../components/onboarding/OnboardingStepHeader';
import { CompanyCard } from '../../components/CompanyCard';
import { PressableScale } from '../../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../../constants/theme';
import { useOnboardingFlow } from '../../context/OnboardingFlowContext';
import { useLiveStockPrices } from '../../hooks/useLiveStockPrices';
import { navigationRef } from '../../navigation/navigationRef';
import type { OnboardingStackParamList } from '../../navigation/types';
import { formatFilingSubtext } from '../../utils/filingActivity';

type Props = NativeStackScreenProps<OnboardingStackParamList, 'OnboardingPortfolioReveal'>;

export function OnboardingPortfolioRevealScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { mode, holdings, teaser } = useOnboardingFlow();
  const tickers = useMemo(() => holdings.map((h) => h.ticker), [holdings]);
  const { prices, loading: pricesLoading } = useLiveStockPrices(tickers);

  const yellowHolding = holdings.find((h) => h.material_changes_detected);
  const topHolding = holdings[0];
  const hasYellow = Boolean(yellowHolding);

  const goToReceipts = () => navigation.navigate('OnboardingReceiptsPreview');
  const goToPlanSelection = () => {
    if (navigationRef.isReady()) {
      navigationRef.navigate('PlanSelection', { fromOnboarding: true });
    }
  };

  const onGatedPress = () => goToPlanSelection();

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.lg }]}>
      <ScrollView
        contentContainerStyle={[styles.scroll, { paddingBottom: insets.bottom + spacing['3xl'] }]}
        showsVerticalScrollIndicator={false}
      >
        <OnboardingStepHeader
          step={4}
          title={mode === 'demo' ? 'Preview with sample holdings' : 'Your synced portfolio'}
        />
        <Text style={styles.heading}>
          {mode === 'demo' ? 'Portfolio preview' : 'Your portfolio'}
        </Text>
        {mode === 'demo' && (
          <Text style={styles.demoNote}>
            Sample data for onboarding only — connect Plaid on the home screen for your real holdings.
          </Text>
        )}

        {hasYellow && teaser && (
          <PressableScale style={styles.teaserCard} onPress={goToReceipts}>
            <View style={styles.teaserHeader}>
              <View style={[styles.dot, { backgroundColor: colors.warning }]} />
              <Text style={styles.teaserLabel}>Material changes detected</Text>
            </View>
            <Text style={styles.teaserCompany}>
              {teaser.company_name} ({teaser.ticker})
            </Text>
            <Text style={styles.teaserMeta}>
              {formatFilingSubtext(teaser.filing_type, teaser.filed_at)}
            </Text>
            <Text style={styles.teaserLine} numberOfLines={2}>
              Tap to see what changed.
            </Text>
            <View style={styles.teaserCta}>
              <Text style={styles.teaserCtaText}>View full analysis</Text>
              <Ionicons name="chevron-forward" size={16} color={colors.accentGreen} />
            </View>
          </PressableScale>
        )}

        {!hasYellow && teaser && topHolding && (
          <PressableScale style={styles.greenCard} onPress={goToReceipts}>
            <View style={styles.teaserHeader}>
              <View style={[styles.dot, { backgroundColor: colors.success }]} />
              <Text style={styles.greenLabel}>No new material changes detected</Text>
            </View>
            <Text style={styles.greenSub}>
              Here is the most recent filing for your top holding.
            </Text>
            <Text style={styles.teaserCompany}>
              {topHolding.company_name ?? topHolding.ticker} ({topHolding.ticker})
            </Text>
            <Text style={styles.teaserMeta}>
              {formatFilingSubtext(topHolding.last_filing_type, topHolding.last_filing_date)}
            </Text>
          </PressableScale>
        )}

        <Text style={styles.sectionTitle}>Holdings</Text>
        {holdings.map((item) => (
          <CompanyCard
            key={item.ticker}
            item={item}
            stock={prices[item.ticker.toUpperCase()]}
            priceLoading={pricesLoading}
            onPress={onGatedPress}
            onPressChanges={onGatedPress}
            onPressFiling={onGatedPress}
          />
        ))}

        <PressableScale style={styles.continueBtn} onPress={goToReceipts}>
          <Text style={styles.continueBtnText}>Continue to filing preview</Text>
        </PressableScale>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.backgroundSubtle,
  },
  scroll: {
    paddingHorizontal: spacing.base,
  },
  heading: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
    paddingHorizontal: spacing.xs,
  },
  demoNote: {
    ...typography.caption,
    color: colors.textTertiary,
    marginBottom: spacing.lg,
    paddingHorizontal: spacing.xs,
  },
  teaserCard: {
    backgroundColor: '#fffbeb',
    borderRadius: radius.lg,
    padding: spacing.lg,
    marginBottom: spacing.lg,
    borderWidth: 1,
    borderColor: '#fde68a',
    ...shadows.card,
  },
  greenCard: {
    backgroundColor: colors.receiptCurrentBg,
    borderRadius: radius.lg,
    padding: spacing.lg,
    marginBottom: spacing.lg,
    borderWidth: 1,
    borderColor: '#bbf7d0',
    ...shadows.card,
  },
  teaserHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.sm,
  },
  dot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  teaserLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.warning,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  greenLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.success,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  greenSub: {
    ...typography.body,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  teaserCompany: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  teaserMeta: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  teaserLine: {
    ...typography.body,
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  teaserCta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  teaserCtaText: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.accentGreen,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.textSecondary,
    marginBottom: spacing.md,
    paddingHorizontal: spacing.xs,
  },
  continueBtn: {
    marginTop: spacing.lg,
    height: 52,
    borderRadius: 14,
    backgroundColor: colors.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
  },
  continueBtnText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
});
