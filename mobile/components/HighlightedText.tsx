import React, { useMemo } from 'react';
import { StyleSheet, Text, TextStyle } from 'react-native';

import { colors } from '../constants/theme';

interface Props {
  text: string;
  highlightStart: number;
  highlightEnd: number;
  style?: TextStyle;
  highlightStyle?: TextStyle;
  dimSurrounding?: boolean;
}

export function HighlightedText({
  text,
  highlightStart,
  highlightEnd,
  style,
  highlightStyle,
  dimSurrounding = false,
}: Props) {
  const parts = useMemo(() => {
    const start = Math.max(0, Math.min(highlightStart, text.length));
    const end = Math.max(start, Math.min(highlightEnd, text.length));
    if (start === end) {
      return [{ text, highlight: false }];
    }
    return [
      { text: text.slice(0, start), highlight: false },
      { text: text.slice(start, end), highlight: true },
      { text: text.slice(end), highlight: false },
    ].filter((p) => p.text.length > 0);
  }, [text, highlightStart, highlightEnd]);

  return (
    <Text style={[styles.base, style]}>
      {parts.map((part, i) => (
        <Text
          key={i}
          style={
            part.highlight
              ? [styles.highlight, highlightStyle]
              : dimSurrounding
                ? styles.dimmed
                : undefined
          }
        >
          {part.text}
        </Text>
      ))}
    </Text>
  );
}

const styles = StyleSheet.create({
  base: {
    color: colors.textPrimary,
    lineHeight: 24,
  },
  highlight: {
    backgroundColor: colors.highlight,
    borderLeftWidth: 3,
    borderLeftColor: colors.highlightBorder,
    paddingHorizontal: 4,
    color: colors.textPrimary,
  },
  dimmed: {
    opacity: 0.55,
    color: colors.textSecondary,
  },
});
