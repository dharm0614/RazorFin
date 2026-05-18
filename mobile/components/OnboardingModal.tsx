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

import { HealthBattery } from './HealthBattery';
import { COLORS, TAGLINE } from '../config';

const ACCENT = '#0a3d2a';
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
    <View style={styles.iconCircle}>
      <Ionicons name={name} size={36} color={ACCENT} />
    </View>
  );
}

function SlideShell({
  children,
  width,
  height,
}: {
  children: React.ReactNode;
  width: number;
  height: number;
}) {
  return (
    <View style={[styles.slidePage, styles.slideScroll, { width, height }]}>
      {children}
    </View>
  );
}

function Slide1({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell width={width} height={height}>
      <SlideIcon name="shield-checkmark" />
      <Text style={styles.title}>Welcome to RazorFin</Text>
      <Text style={styles.subtitle}>{TAGLINE}</Text>
      <Text style={styles.body}>
        RazorFin monitors every SEC filing for every company you own and alerts you the
        moment something material changes. You will never be caught off guard by news that
        was hiding in plain sight.
      </Text>
      <Text style={styles.footnote}>Used by serious investors who want the edge.</Text>
    </SlideShell>
  );
}

function Slide2({ width, height }: { width: number; height: number }) {
  return (
    <SlideShell width={width} height={height}>
      <SlideIcon name="notifications" />
      <Text style={styles.title}>Know within minutes. Not days.</Text>
      <Text style={styles.subtitle}>Real alerts. Real documents.</Text>
      <Text style={styles.body}>
        When Apple, Tesla, or any company you own files with the SEC we detect it within 4
        minutes. You get a push notification showing exactly what changed in the actual
        filing document with the specific sentence highlighted so you can verify it
        yourself.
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
    <SlideShell width={width} height={height}>
      <SlideIcon name="chatbubble-ellipses" />
      <Text style={styles.title}>Ask anything about your stocks.</Text>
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
    <SlideShell width={width} height={height}>
      <SlideIcon name="battery-half" />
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
            <Ionicons name="warning" size={18} color={COLORS.red} style={{ marginLeft: 6 }} />
          </View>
          <HealthBattery score={34} />
        </View>
      </View>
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
    <SlideShell width={width} height={height}>
      <SlideIcon name="gift" />
      <Text style={styles.title}>Share RazorFin. Save on RazorFin.</Text>
      <Text style={styles.subtitle}>The more you share the less you pay.</Text>
      <Text style={styles.body}>
        Every time someone joins RazorFin using your referral code you save on your
        subscription permanently.
      </Text>
      <View style={styles.referralCard}>
        <View style={styles.referralRow}>
          <View style={styles.referralLeft}>
            <Ionicons name="person" size={20} color={ACCENT} />
            <Text style={styles.referralLabel}>1–2 referrals</Text>
          </View>
          <Ionicons name="arrow-forward" size={18} color={COLORS.gray600} />
          <Text style={styles.referralDiscount}>25% off forever</Text>
        </View>
        <View style={styles.referralDivider} />
        <View style={styles.referralRow}>
          <View style={styles.referralLeft}>
            <Ionicons name="people" size={20} color={ACCENT} />
            <Text style={styles.referralLabel}>3+ referrals</Text>
          </View>
          <Ionicons name="arrow-forward" size={18} color={COLORS.gray600} />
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
  const cardH = screenH * 0.85;
  const slideW = cardW;
  const slideH = cardH - 120;

  const [index, setIndex] = useState(0);
  const listRef = useRef<FlatList>(null);
  const translateY = useRef(new Animated.Value(screenH)).current;
  const [modalVisible, setModalVisible] = useState(visible);

  useEffect(() => {
    if (visible) {
      setModalVisible(true);
      setIndex(0);
      translateY.setValue(screenH);
      Animated.spring(translateY, {
        toValue: 0,
        useNativeDriver: true,
        damping: 22,
        stiffness: 180,
      }).start();
    }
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
          <ProgressDots index={index} />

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
            <TouchableOpacity style={styles.nextBtn} onPress={goNext} activeOpacity={0.85}>
              <Text style={styles.nextText}>{isLast ? 'Get Started' : 'Next'}</Text>
              {!isLast && (
                <Ionicons name="chevron-forward" size={20} color={ACCENT} />
              )}
            </TouchableOpacity>
          </View>
        </Animated.View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.55)',
    justifyContent: 'center',
    alignItems: 'center',
  },
  card: {
    backgroundColor: COLORS.white,
    borderRadius: 20,
    overflow: 'hidden',
    paddingTop: 20,
    paddingBottom: 16,
  },
  dotsRow: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  dot: {
    borderRadius: 999,
  },
  dotActive: {
    width: 10,
    height: 10,
    backgroundColor: ACCENT,
  },
  dotInactive: {
    width: 7,
    height: 7,
    backgroundColor: COLORS.gray200,
  },
  list: { flex: 1 },
  slidePage: {
    overflow: 'hidden',
  },
  slideScroll: {
    paddingHorizontal: 20,
    paddingBottom: 8,
    alignItems: 'center',
    justifyContent: 'flex-start',
  },
  iconCircle: {
    width: 72,
    height: 72,
    borderRadius: 36,
    backgroundColor: '#ecfdf5',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 16,
    alignSelf: 'center',
  },
  title: {
    fontSize: 22,
    fontWeight: '800',
    color: COLORS.text,
    textAlign: 'center',
    marginBottom: 8,
    lineHeight: 28,
  },
  subtitle: {
    fontSize: 15,
    fontWeight: '600',
    color: ACCENT,
    textAlign: 'center',
    marginBottom: 12,
  },
  body: {
    fontSize: 15,
    lineHeight: 22,
    color: COLORS.gray600,
    textAlign: 'center',
    marginBottom: 16,
  },
  footnote: {
    fontSize: 13,
    color: '#9ca3af',
    textAlign: 'center',
    fontStyle: 'italic',
  },
  alertMock: {
    flexDirection: 'row',
    backgroundColor: COLORS.gray100,
    borderRadius: 12,
    overflow: 'hidden',
    width: '100%',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.08,
    shadowRadius: 6,
    elevation: 3,
  },
  alertBorder: {
    width: 4,
    backgroundColor: COLORS.green,
  },
  alertContent: {
    flex: 1,
    padding: 14,
  },
  alertTitle: {
    fontSize: 14,
    fontWeight: '700',
    color: COLORS.text,
    marginBottom: 4,
  },
  alertChange: {
    fontSize: 14,
    color: COLORS.text,
    marginBottom: 2,
  },
  alertMeta: {
    fontSize: 12,
    color: COLORS.gray600,
  },
  pillRow: { gap: 10, width: '100%' },
  pill: {
    backgroundColor: COLORS.gray100,
    borderRadius: 20,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: COLORS.gray200,
  },
  pillText: {
    fontSize: 14,
    color: COLORS.text,
    textAlign: 'center',
  },
  healthRows: { width: '100%', gap: 10 },
  healthRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: COLORS.gray100,
    borderRadius: 10,
    padding: 12,
  },
  healthRowLeft: { flexDirection: 'row', alignItems: 'center' },
  healthTicker: { fontSize: 16, fontWeight: '800', color: COLORS.text },
  healthName: { fontSize: 12, color: COLORS.gray600, marginTop: 2 },
  referralCard: {
    width: '100%',
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
  },
  referralRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  referralLeft: { flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1 },
  referralLabel: { fontSize: 14, color: COLORS.text, fontWeight: '600' },
  referralDiscount: { fontSize: 14, fontWeight: '800', color: COLORS.green },
  referralDivider: {
    height: 1,
    backgroundColor: COLORS.gray200,
    marginVertical: 12,
  },
  referralFine: {
    fontSize: 12,
    color: COLORS.gray600,
    textAlign: 'center',
    lineHeight: 17,
    marginBottom: 14,
  },
  codeBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#ecfdf5',
    borderRadius: 12,
    padding: 12,
    gap: 10,
    width: '100%',
  },
  codeText: {
    flex: 1,
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
    fontSize: 18,
    fontWeight: '700',
    color: ACCENT,
    letterSpacing: 1,
  },
  copyBtn: {
    backgroundColor: ACCENT,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
  },
  copyBtnText: { color: COLORS.white, fontWeight: '700', fontSize: 13 },
  footer: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingTop: 8,
  },
  nextBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingVertical: 8,
    paddingHorizontal: 4,
  },
  nextText: {
    fontSize: 17,
    fontWeight: '700',
    color: ACCENT,
  },
});
