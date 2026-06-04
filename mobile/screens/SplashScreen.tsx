import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  Dimensions,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';

import { BrandLogo } from '../components/BrandLogo';
import { brand, brandGradient } from '../constants/brand';
import { colors, typography } from '../constants/theme';
import { TAGLINE } from '../config';

const TOTAL_MS = 2200;
const FADE_IN_MS = 600;
const TEXT_FADE_MS = 400;
const FADE_OUT_MS = 400;

interface Props {
  authReady: boolean;
  onFinish: () => void;
}

export function SplashScreen({ authReady, onFinish }: Props) {
  const { height: screenH } = Dimensions.get('window');
  const screenOpacity = useRef(new Animated.Value(0)).current;
  const logoOpacity = useRef(new Animated.Value(0)).current;
  const textOpacity = useRef(new Animated.Value(0)).current;
  const textTranslateY = useRef(new Animated.Value(8)).current;
  const [minTimeElapsed, setMinTimeElapsed] = useState(false);
  const finishedRef = useRef(false);

  useEffect(() => {
    Animated.parallel([
      Animated.timing(screenOpacity, {
        toValue: 1,
        duration: FADE_IN_MS,
        useNativeDriver: true,
      }),
      Animated.timing(logoOpacity, {
        toValue: 1,
        duration: FADE_IN_MS,
        useNativeDriver: true,
      }),
    ]).start(() => {
      Animated.parallel([
        Animated.timing(textOpacity, {
          toValue: 1,
          duration: TEXT_FADE_MS,
          useNativeDriver: true,
        }),
        Animated.timing(textTranslateY, {
          toValue: 0,
          duration: TEXT_FADE_MS,
          useNativeDriver: true,
        }),
      ]).start();
    });

    const timer = setTimeout(() => setMinTimeElapsed(true), TOTAL_MS);
    return () => clearTimeout(timer);
  }, [logoOpacity, screenOpacity, textOpacity, textTranslateY]);

  useEffect(() => {
    if (!minTimeElapsed || !authReady || finishedRef.current) {
      return;
    }
    finishedRef.current = true;
    Animated.timing(screenOpacity, {
      toValue: 0,
      duration: FADE_OUT_MS,
      useNativeDriver: true,
    }).start(({ finished }) => {
      if (finished) {
        onFinish();
      }
    });
  }, [minTimeElapsed, authReady, screenOpacity, onFinish]);

  return (
    <Animated.View style={[styles.root, { opacity: screenOpacity }]}>
      <LinearGradient colors={[...brandGradient]} style={StyleSheet.absoluteFill} />
      <StatusBar
        barStyle="light-content"
        backgroundColor={brand.splashBackground}
        translucent={Platform.OS === 'android'}
      />
      <Animated.View
        style={[
          styles.logoWrap,
          { top: screenH * 0.38 - 52, opacity: logoOpacity },
        ]}
      >
        <BrandLogo size={104} showTile={false} />
      </Animated.View>
      <Animated.View
        style={[
          styles.textBlock,
          {
            top: screenH * 0.38 + 80,
            opacity: textOpacity,
            transform: [{ translateY: textTranslateY }],
          },
        ]}
      >
        <Text style={styles.title}>RazorFin</Text>
        <Text style={styles.tagline}>{TAGLINE}</Text>
      </Animated.View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  root: {
    ...StyleSheet.absoluteFillObject,
    zIndex: 100,
  },
  logoWrap: {
    position: 'absolute',
    alignSelf: 'center',
    left: 0,
    right: 0,
    alignItems: 'center',
  },
  textBlock: {
    position: 'absolute',
    alignSelf: 'center',
    left: 0,
    right: 0,
    alignItems: 'center',
    paddingHorizontal: 32,
  },
  title: {
    fontSize: 32,
    fontWeight: '700',
    letterSpacing: -1,
    color: colors.white,
  },
  tagline: {
    ...typography.body,
    color: 'rgba(255,255,255,0.72)',
    letterSpacing: 0.2,
    marginTop: 8,
    textAlign: 'center',
  },
});
