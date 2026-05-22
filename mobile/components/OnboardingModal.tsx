import React, { useEffect, useRef, useState } from 'react';
import {
  Alert,
  Animated,
  FlatList,
  Modal,
  NativeScrollEvent,
  NativeSyntheticEvent,
  Platform,
  StyleSheet,
  Text,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';

import { LinearGradient } from 'expo-linear-gradient';

import { TAGLINE } from '../config';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { HealthBattery } from './HealthBattery';
import { HEALTH_SCORE_DISCLAIMER } from '../utils/healthScore';
import { PressableScale } from './ui/PressableScale';
import { hapticMedium } from '../utils/haptics';

const SLIDE_COUNT = 5;

interface Props {
  visible: boolean;
  referralCode: string | null | undefined;
  onComplete: () => void;
}

function ProgressDots({ index }: { index: number }) {
  return (
    <View style={styles.dotsRow}>
      {Array.from({ length: SLIDE_COUNT }).map((_, i) => (
        <View
          key={i}
          style={[styles.dot, i === index ? styles.dotActive : styles.dotInactive]}
        />
      ))}
    </View>
  );
}

function SlideIcon({ name }: { name: keyof typeof Ionicons.glyphMap }) {
  return (
    <View style={styles.iconHalo}>
      <Ionicons name={name} size={40} color={colors.white} />
    </View>
  );
}

function SlideShell({
  icon,
  children,
  width,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  children: React.ReactNode;
  width: number;
  height: number;
}) {
  return (
    <View style={[styles.slidePage, { width }]}>
      <LinearGradient
        colors={[colors.primaryDark, colors.primaryLight]}
        style={styles.slideGradient}
      >
        <SlideIcon name={icon} />
      </LinearGradient>
      <View style={styles.slideContent}>{children}</View>
    </View>
  );
}

function Slide1({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell icon="shield-checkmark" width={width} height={height}>
      <Text style={styles.title}>Welcome to RazorFin</Text>
      <Text style={styles.subtitle}>{TAGLINE}</Text>
      <Text style={styles.body}>
        RazorFin tracks everything companies officially disclose. Filings. Earnings calls.
        Insider transactions. The moment anything material changes in a company you own you
        will know about it before most people do.
      </Text>
      <Text style={styles.footnote}>Used by serious investors who want the edge.</Text>
    </SlideShell>
  );
}

function Slide2({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell icon="notifications" width={width} height={height}>
      <Text style={styles.title}>Know within minutes. Not days.</Text>
      <Text style={styles.subtitle}>Real-time alerts. Real documents.</Text>
      <Text style={styles.body}>
        The moment a company you own discloses something material you receive a push
        notification showing exactly what changed in the actual document with the specific
        sentence highlighted so you can verify it yourself.
      </Text>
      <View style={styles.alertMock}>
        <View style={styles.alertBorder} />
        <View style={styles.alertContent}>
          <Text style={styles.alertTitle}>Apple · 10-Q filed · 4 min ago</Text>
          <Text style={styles.alertChange}>Revenue recognition language changed</Text>
          <Text style={styles.alertMeta}>Note 3 · Page 18</Text>
        </View>
      </View>
    </SlideShell>
  );
}

function Slide3({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell icon="chatbubble-ellipses" width={width} height={height}>
      <Text style={styles.title}>The analyst your portfolio deserves.</Text>
      <Text style={styles.subtitle}>Answers sourced from real filings.</Text>
      <Text style={styles.body}>
        Our AI reads every filing for every company you own. Ask it anything. It answers
        using only what the company actually disclosed in their legal documents and cites
        the exact source so you can verify every claim.
      </Text>
      <View style={styles.pillRow}>
        <View style={styles.pill}>
          <Text style={styles.pillText}>Did Apple change their revenue guidance?</Text>
        </View>
        <View style={styles.pill}>
          <Text style={styles.pillText}>What new risks did Tesla disclose?</Text>
        </View>
      </View>
    </SlideShell>
  );
}

function Slide4({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell icon="battery-half" width={width} height={height}>
      <Text style={styles.title}>Always know the health of your positions.</Text>
      <Text style={styles.subtitle}>Signals from every filing.</Text>
      <Text style={styles.body}>
        Every company you monitor gets a health score from 0 to 100 updated every time they
        file. The score reflects disclosure quality, risk factor changes, going concern
        signals, and management transparency. Green means clean. Red means pay attention.
      </Text>
      <View style={styles.healthRows}>
        <View style={styles.healthRow}>
          <View>
            <Text style={styles.healthTicker}>AAPL</Text>
            <Text style={styles.healthName}>Apple Inc.</Text>
          </View>
          <HealthBattery score={88} />
        </View>
        <View style={styles.healthRow}>
          <View>
            <Text style={styles.healthTicker}>TSLA</Text>
            <Text style={styles.healthName}>Tesla, Inc.</Text>
          </View>
          <HealthBattery score={71} />
        </View>
        <View style={styles.healthRow}>
          <View style={styles.healthRowLeft}>
            <View>
              <Text style={styles.healthTicker}>XYZC</Text>
              <Text style={styles.healthName}>Example Corp</Text>
            </View>
            <Ionicons name="warning" size={18} color={colors.danger} style={{ marginLeft: 6 }} />
          </View>
          <HealthBattery score={34} />
        </View>
      </View>
      <Text style={styles.healthDisclaimer}>{HEALTH_SCORE_DISCLAIMER}</Text>
    </SlideShell>
  );
}

function Slide5({
  width,
  height,
  referralCode,
}: {
  width: number;
  height: number;
  referralCode: string | null | undefined;
}) {
  const code = referralCode ?? '········';

  const onCopy = async () => {
    if (!referralCode) return;
    await Clipboard.setStringAsync(referralCode);
    Alert.alert('Copied', 'Referral code copied to clipboard.');
  };

  return (
    <SlideShell icon="gift" width={width} height={height}>
      <Text style={styles.title}>Share RazorFin. Save on RazorFin.</Text>
      <Text style={styles.subtitle}>The more you share the less you pay.</Text>
      <Text style={styles.body}>
        Every time someone joins RazorFin using your referral code you save on your
        subscription permanently.
      </Text>
      <View style={styles.referralCard}>
        <View style={styles.referralRow}>
          <View style={styles.referralLeft}>
            <Ionicons name="person" size={20} color={colors.primaryDark} />
            <Text style={styles.referralLabel}>1–2 referrals</Text>
          </View>
          <Ionicons name="arrow-forward" size={18} color={colors.textTertiary} />
          <Text style={styles.referralDiscount}>25% off forever</Text>
        </View>
        <View style={styles.referralDivider} />
        <View style={styles.referralRow}>
          <View style={styles.referralLeft}>
            <Ionicons name="people" size={20} color={colors.primaryDark} />
            <Text style={styles.referralLabel}>3+ referrals</Text>
          </View>
          <Ionicons name="arrow-forward" size={18} color={colors.textTertiary} />
          <Text style={styles.referralDiscount}>50% off forever</Text>
        </View>
      </View>
      <Text style={styles.referralFine}>
        Discount applies as long as your referrals remain active subscribers. Your referral
        code is shown in the Settings tab.
      </Text>
      <View style={styles.codeBox}>
        <Text style={styles.codeText}>{code}</Text>
        <TouchableOpacity
          style={styles.copyBtn}
          onPress={onCopy}
          disabled={!referralCode}
        >
          <Text style={styles.copyBtnText}>Copy Code</Text>
        </TouchableOpacity>
      </View>
    </SlideShell>
  );
}

export function OnboardingModal({ visible, referralCode, onComplete }: Props) {
  const { width: screenW, height: screenH } = useWindowDimensions();
  const cardW = screenW * 0.9;
  const cardH = screenH * 0.8;
  const slideW = cardW;
  const slideH = cardH - 120;

  const [index, setIndex] = useState(0);
  const listRef = useRef<FlatList>(null);
  const translateY = useRef(new Animated.Value(screenH)).current;
  const [modalVisible, setModalVisible] = useState(visible);

  useEffect(() => {
    if (!visible) return;
    setModalVisible(true);
    setIndex(0);
    translateY.setValue(screenH);
    const animation = Animated.spring(translateY, {
      toValue: 0,
      useNativeDriver: true,
      damping: 22,
      stiffness: 180,
    });
    animation.start();
    return () => animation.stop();
  }, [visible, screenH, translateY]);

  const dismiss = () => {
    Animated.timing(translateY, {
      toValue: screenH,
      duration: 320,
      useNativeDriver: true,
    }).start(() => {
      setModalVisible(false);
      onComplete();
    });
  };

  const updateIndexFromOffset = (offsetX: number) => {
    const i = Math.round(offsetX / slideW);
    setIndex(Math.max(0, Math.min(SLIDE_COUNT - 1, i)));
  };

  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    updateIndexFromOffset(e.nativeEvent.contentOffset.x);
  };

  const onScrollEnd = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    updateIndexFromOffset(e.nativeEvent.contentOffset.x);
  };

  const goNext = () => {
    if (index >= SLIDE_COUNT - 1) {
      dismiss();
      return;
    }
    const next = index + 1;
    listRef.current?.scrollToOffset({ offset: next * slideW, animated: true });
    setIndex(next);
  };

  const renderSlide = ({ item }: { item: number }) => {
    switch (item) {
      case 0:
        return <Slide1 width={slideW} height={slideH} />;
      case 1:
        return <Slide2 width={slideW} height={slideH} />;
      case 2:
        return <Slide3 width={slideW} height={slideH} />;
      case 3:
        return <Slide4 width={slideW} height={slideH} />;
      case 4:
        return <Slide5 width={slideW} height={slideH} referralCode={referralCode} />;
      default:
        return null;
    }
  };

  const isLast = index === SLIDE_COUNT - 1;

  return (
    <Modal visible={modalVisible} transparent animationType="none" statusBarTranslucent>
      <View style={styles.overlay}>
        <Animated.View
          style={[
            styles.card,
            {
              width: cardW,
              height: cardH,
              transform: [{ translateY }],
            },
          ]}
        >
          <FlatList
            ref={listRef}
            data={[0, 1, 2, 3, 4]}
            keyExtractor={(item) => String(item)}
            horizontal
            pagingEnabled
            bounces={false}
            decelerationRate="fast"
            snapToInterval={slideW}
            snapToAlignment="start"
            disableIntervalMomentum
            showsHorizontalScrollIndicator={false}
            scrollEventThrottle={16}
            onScroll={onScroll}
            onMomentumScrollEnd={onScrollEnd}
            nestedScrollEnabled
            getItemLayout={(_, i) => ({
              length: slideW,
              offset: slideW * i,
              index: i,
            })}
            renderItem={renderSlide}
            style={[styles.list, { width: cardW }]}
          />

          <View style={styles.footer}>
            <ProgressDots index={index} />
            <PressableScale
              style={styles.nextBtn}
              onPress={() => {
                void hapticMedium();
                goNext();
              }}
              enableHaptic={false}
            >
              <Text style={styles.nextText}>
                {isLast ? 'Get Started ✨' : 'Next'}
              </Text>
            </PressableScale>
          </View>
        </Animated.View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: colors.overlay,
    justifyContent: 'center',
    alignItems: 'center',
  },
  card: {
    backgroundColor: colors.background,
    borderRadius: 28,
    overflow: 'hidden',
    ...shadows.modal,
  },
  dotsRow: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.base,
  },
  dot: { borderRadius: 3 },
  dotActive: {
    width: 24,
    height: 6,
    backgroundColor: colors.primaryDark,
  },
  dotInactive: {
    width: 6,
    height: 6,
    backgroundColor: colors.dotInactive,
  },
  list: { flex: 1 },
  slidePage: { overflow: 'hidden' },
  slideGradient: {
    height: 200,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconHalo: {
    width: 100,
    height: 100,
    borderRadius: 50,
    backgroundColor: 'rgba(255,255,255,0.15)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  slideContent: {
    padding: spacing.xl,
    flex: 1,
  },
  title: {
    fontSize: 22,
    fontWeight: '700',
    letterSpacing: -0.3,
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.sm,
  },
  subtitle: {
    ...typography.caption,
    fontSize: 14,
    color: colors.textSecondary,
    textAlign: 'center',
    marginBottom: spacing.md,
    lineHeight: 20,
  },
  body: {
    ...typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    marginBottom: spacing.base,
    lineHeight: 20,
  },
  footnote: {
    ...typography.caption,
    color: colors.textTertiary,
    textAlign: 'center',
    fontStyle: 'italic',
  },
  alertMock: {
    flexDirection: 'row',
    backgroundColor: colors.backgroundSubtle,
    borderRadius: radius.md,
    overflow: 'hidden',
    width: '100%',
    ...shadows.subtle,
  },
  alertBorder: { width: 3, backgroundColor: colors.success },
  alertContent: { flex: 1, padding: 14 },
  alertTitle: {
    ...typography.caption,
    fontWeight: '600',
    marginBottom: spacing.xs,
  },
  alertChange: { ...typography.body },
  alertMeta: { ...typography.caption, color: colors.textTertiary },
  pillRow: { gap: spacing.md, width: '100%' },
  pill: {
    backgroundColor: colors.inputBackground,
    borderRadius: radius.xl,
    paddingVertical: spacing.md,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: colors.border,
  },
  pillText: { ...typography.body, textAlign: 'center' },
  healthRows: { width: '100%', gap: spacing.md },
  healthRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.backgroundSubtle,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  healthRowLeft: { flexDirection: 'row', alignItems: 'center' },
  healthTicker: { ...typography.title, fontSize: 16 },
  healthName: { ...typography.caption, color: colors.textTertiary, marginTop: 2 },
  healthDisclaimer: {
    ...typography.caption,
    color: colors.textTertiary,
    marginTop: spacing.md,
    lineHeight: 16,
    fontSize: 11,
  },
  referralCard: {
    width: '100%',
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: 14,
    marginBottom: spacing.md,
  },
  referralRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  referralLeft: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flex: 1 },
  referralLabel: { ...typography.body, fontWeight: '600' },
  referralDiscount: { ...typography.body, fontWeight: '700', color: colors.success },
  referralDivider: {
    height: 1,
    backgroundColor: colors.borderLight,
    marginVertical: spacing.md,
  },
  referralFine: {
    ...typography.caption,
    textAlign: 'center',
    lineHeight: 17,
    marginBottom: 14,
  },
  codeBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.referralBg,
    borderRadius: radius.md,
    padding: spacing.md,
    gap: spacing.md,
    width: '100%',
  },
  codeText: {
    flex: 1,
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
    fontSize: 18,
    fontWeight: '700',
    color: colors.primaryDark,
    letterSpacing: 1,
  },
  copyBtn: {
    backgroundColor: colors.primaryDark,
    paddingHorizontal: 14,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  copyBtnText: { color: colors.white, fontWeight: '700', fontSize: 13 },
  footer: {
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.xl,
  },
  nextBtn: {
    height: 52,
    borderRadius: 14,
    backgroundColor: colors.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: spacing.sm,
  },
  nextText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
});
