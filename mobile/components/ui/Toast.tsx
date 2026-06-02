import React, { useCallback, useState } from 'react';
import { Animated, StyleSheet, Text } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, radius, spacing } from '../../constants/theme';

interface Props {
  message: string;
  visible: boolean;
}

export function ToastBanner({ message, visible }: Props) {
  const insets = useSafeAreaInsets();
  if (!visible) return null;
  return (
    <Animated.View style={[styles.toast, { bottom: insets.bottom + spacing.base }]}>
      <Text style={styles.text}>{message}</Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  toast: {
    position: 'absolute',
    left: spacing.base,
    right: spacing.base,
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.accentGreen,
    padding: spacing.base,
    zIndex: 100,
  },
  text: { color: colors.textPrimary, fontWeight: '600', textAlign: 'center' },
});

export function useToast() {
  const [message, setMessage] = useState('');
  const [visible, setVisible] = useState(false);

  const show = useCallback((msg: string) => {
    setMessage(msg);
    setVisible(true);
    setTimeout(() => setVisible(false), 2500);
  }, []);

  return { message, visible, show, Toast: () => <ToastBanner message={message} visible={visible} /> };
}
