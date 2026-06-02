import React, { useEffect } from 'react';
import { StyleSheet, Text, TextStyle, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import { colors, spacing, typography } from '../../constants/theme';

interface Props {
  label?: string;
  sentence: string;
  explanation?: string;
  disclaimer?: React.ReactNode;
  bodyStyle?: TextStyle;
}

export function ReceiptHighlight({
  label = 'MATERIAL CHANGE DETECTED',
  sentence,
  explanation,
  disclaimer,
  bodyStyle,
}: Props) {
  const glow = useSharedValue(0.3);

  useEffect(() => {
    glow.value = withSequence(
      withTiming(0.3, { duration: 0 }),
      withTiming(0, { duration: 1500, easing: Easing.out(Easing.ease) })
    );
  }, [glow, sentence]);

  const glowStyle = useAnimatedStyle(() => ({
    backgroundColor: `rgba(255, 184, 0, ${glow.value})`,
  }));

  return (
    <View style={styles.wrap}>
      <Text style={styles.label}>{label}</Text>
      <Animated.View style={[styles.highlightBox, glowStyle]}>
        <Text style={[styles.sentence, bodyStyle]}>{sentence}</Text>
      </Animated.View>
      {explanation ? <Text style={styles.explanation}>{explanation}</Text> : null}
      {disclaimer}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginVertical: spacing.md,
  },
  label: {
    ...typography.label,
    marginBottom: 8,
  },
  highlightBox: {
    backgroundColor: colors.highlight,
    borderLeftWidth: 3,
    borderLeftColor: colors.highlightBorder,
    paddingVertical: 12,
    paddingHorizontal: 14,
    borderRadius: 4,
  },
  sentence: {
    ...typography.body,
    lineHeight: 24,
    color: colors.textPrimary,
    fontWeight: '500',
  },
  explanation: {
    ...typography.body,
    marginTop: 16,
    lineHeight: 22,
    color: colors.textPrimary,
  },
});

