import React, { useCallback, useRef, useState } from 'react';
import {
  Dimensions,
  FlatList,
  NativeScrollEvent,
  NativeSyntheticEvent,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { PressableScale } from '../../components/ui/PressableScale';
import { colors, spacing, typography } from '../../constants/theme';
import { useAuth } from '../../context/AuthContext';
import { navigationRef } from '../../navigation/navigationRef';
import type { OnboardingStackParamList } from '../../navigation/types';
import { completeOnboardingForUser } from '../../utils/completeOnboarding';
import { isBypassAccountEmail } from '../../utils/reviewer';

type Props = NativeStackScreenProps<OnboardingStackParamList, 'OnboardingIntro'>;

const { width: SCREEN_WIDTH } = Dimensions.get('window');

const SLIDES = [
  {
    icon: 'pulse-outline' as const,
    title: 'Know what changed in your holdings',
    body: 'RazorFin monitors SEC filings for every company in your portfolio and surfaces what actually matters.',
  },
  {
    icon: 'grid-outline' as const,
    title: 'Your portfolio at a glance',
    body: 'See holdings with live prices and a clear signal when new material changes are detected.',
  },
  {
    icon: 'document-text-outline' as const,
    title: 'Receipts show the exact change',
    body: 'Read the filing with the precise sentence highlighted — no more digging through 200-page documents.',
  },
  {
    icon: 'chatbubble-ellipses-outline' as const,
    title: 'Ask AI with filing context',
    body: 'Every answer is grounded in the company’s SEC filings, not generic market commentary.',
  },
  {
    icon: 'checkmark-circle-outline' as const,
    title: 'You are ready to go',
    body: 'Connect your brokerage from the home screen and start monitoring what changed in the companies you own.',
  },
];

export function OnboardingIntroCarouselScreen({ navigation: _navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { user } = useAuth();
  const listRef = useRef<FlatList<(typeof SLIDES)[number]>>(null);
  const [index, setIndex] = useState(0);

  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const next = Math.round(e.nativeEvent.contentOffset.x / SCREEN_WIDTH);
    if (next !== index) {
      setIndex(next);
    }
  };

  const finishOnboarding = useCallback(async () => {
    const email = user?.email;
    if (!email) {
      return;
    }
    if (isBypassAccountEmail(email)) {
      await completeOnboardingForUser(email);
      return;
    }
    if (navigationRef.isReady()) {
      navigationRef.navigate('PlanSelection', { fromOnboarding: true });
    }
  }, [user?.email]);

  const goNext = () => {
    if (index < SLIDES.length - 1) {
      listRef.current?.scrollToIndex({ index: index + 1, animated: true });
      return;
    }
    void finishOnboarding();
  };

  const isLast = index === SLIDES.length - 1;

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.lg }]}>
      <FlatList
        ref={listRef}
        data={SLIDES}
        keyExtractor={(_, i) => String(i)}
        horizontal
        pagingEnabled
        showsHorizontalScrollIndicator={false}
        onScroll={onScroll}
        scrollEventThrottle={16}
        renderItem={({ item, index: slideIndex }) => (
          <View style={[styles.slide, { width: SCREEN_WIDTH }]}>
            <Text style={styles.slideCount}>
              {slideIndex + 1} of {SLIDES.length}
            </Text>
            <View style={styles.iconWrap}>
              <Ionicons name={item.icon} size={40} color={colors.accentGreen} />
            </View>
            <Text style={styles.title}>{item.title}</Text>
            <Text style={styles.body}>{item.body}</Text>
          </View>
        )}
      />

      <View style={styles.dots}>
        {SLIDES.map((_, i) => (
          <View key={i} style={[styles.dot, i === index && styles.dotActive]} />
        ))}
      </View>

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.xl }]}>
        <PressableScale style={styles.primaryBtn} onPress={goNext}>
          <Text style={styles.primaryBtnText}>{isLast ? 'Get Started' : 'Next'}</Text>
        </PressableScale>
        {!isLast ? (
          <PressableScale style={styles.skipBtn} onPress={() => void finishOnboarding()}>
            <Text style={styles.skipText}>Skip intro</Text>
          </PressableScale>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  slide: {
    flex: 1,
    paddingHorizontal: spacing.xl,
    justifyContent: 'center',
  },
  slideCount: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.accentGreen,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: spacing['2xl'],
  },
  iconWrap: {
    width: 72,
    height: 72,
    borderRadius: 36,
    backgroundColor: colors.receiptCurrentBg,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.xl,
  },
  title: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.md,
    letterSpacing: -0.5,
  },
  body: {
    ...typography.body,
    fontSize: 18,
    lineHeight: 28,
    color: colors.textSecondary,
  },
  dots: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 8,
    marginBottom: spacing.lg,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.border,
  },
  dotActive: {
    backgroundColor: colors.accentGreen,
    width: 24,
  },
  footer: {
    paddingHorizontal: spacing.xl,
    gap: spacing.md,
  },
  primaryBtn: {
    height: 56,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primaryBtnText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
  skipBtn: {
    alignItems: 'center',
    paddingVertical: spacing.sm,
  },
  skipText: {
    fontSize: 14,
    color: colors.textTertiary,
    fontWeight: '500',
  },
});
