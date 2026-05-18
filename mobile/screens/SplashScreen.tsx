import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  Image,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { TAGLINE } from '../config';

const SPLASH_GREEN = '#0a3d2a';
const MIN_DISPLAY_MS = 2000;
const FADE_MS = 500;

interface Props {
  authReady: boolean;
  onFinish: () => void;
}

export function SplashScreen({ authReady, onFinish }: Props) {
  const opacity = useRef(new Animated.Value(1)).current;
  const [minTimeElapsed, setMinTimeElapsed] = useState(false);
  const finishedRef = useRef(false);

  useEffect(() => {
    const timer = setTimeout(() => setMinTimeElapsed(true), MIN_DISPLAY_MS);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!minTimeElapsed || !authReady || finishedRef.current) {
      return;
    }
    finishedRef.current = true;
    Animated.timing(opacity, {
      toValue: 0,
      duration: FADE_MS,
      useNativeDriver: true,
    }).start(({ finished }) => {
      if (finished) {
        onFinish();
      }
    });
  }, [minTimeElapsed, authReady, opacity, onFinish]);

  return (
    <Animated.View style={[styles.container, { opacity }]}>
      <StatusBar
        barStyle="light-content"
        backgroundColor={SPLASH_GREEN}
        translucent={Platform.OS === 'android'}
      />
      <Image
        source={require('../assets/logo.png')}
        style={styles.logo}
        resizeMode="contain"
      />
      <Text style={styles.title}>RazorFin</Text>
      <Text style={styles.tagline}>{TAGLINE}</Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  container: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: SPLASH_GREEN,
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 100,
  },
  logo: {
    width: 160,
    height: 160,
    marginBottom: 20,
  },
  title: {
    fontSize: 32,
    fontWeight: '700',
    color: '#ffffff',
  },
  tagline: {
    fontSize: 14,
    color: 'rgba(255,255,255,0.7)',
    marginTop: 8,
  },
});
