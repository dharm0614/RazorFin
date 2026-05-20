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

/**
 * Renders text with Google Docs–style yellow highlight on [highlightStart, highlightEnd).
 */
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
    <Text style={style}>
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
  highlight: {
    backgroundColor: colors.highlight,
    borderRadius: 4,
    paddingHorizontal: 2,
  },
  dimmed: {
    opacity: 0.7,
  },
});
