import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  Dimensions,
  Image,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';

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
    <Animated.View style={[styles.container, { opacity: screenOpacity }]}>
      <StatusBar
        barStyle="light-content"
        backgroundColor={colors.primaryDark}
        translucent={Platform.OS === 'android'}
      />
      <Animated.View
        style={[
          styles.logoWrap,
          { top: screenH * 0.4 - 60, opacity: logoOpacity },
        ]}
      >
        <View style={styles.logoBackdrop}>
          <Image
            source={require('../assets/logo.png')}
            style={styles.logo}
            resizeMode="contain"
          />
        </View>
      </Animated.View>
      <Animated.View
        style={[
          styles.textBlock,
          {
            top: screenH * 0.4 + 72,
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
  container: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: colors.primaryDark,
    zIndex: 100,
  },
  logoWrap: {
    position: 'absolute',
    alignSelf: 'center',
    left: 0,
    right: 0,
    alignItems: 'center',
  },
  logoBackdrop: {
    width: 120,
    height: 120,
    borderRadius: 28,
    backgroundColor: '#0A3D2A',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  logo: {
    width: 100,
    height: 100,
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
    color: 'rgba(255,255,255,0.65)',
    letterSpacing: 0.2,
    marginTop: 8,
    textAlign: 'center',
  },
});
