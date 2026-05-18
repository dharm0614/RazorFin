import React, { useMemo } from 'react';
import { StyleSheet, Text, TextStyle } from 'react-native';

import { COLORS } from '../config';

interface Props {
  text: string;
  highlightStart: number;
  highlightEnd: number;
  style?: TextStyle;
  highlightStyle?: TextStyle;
}

/**
 * Renders text with a yellow highlight on [highlightStart, highlightEnd).
 * Offsets are relative to the full displayed text string.
 */
export function HighlightedText({
  text,
  highlightStart,
  highlightEnd,
  style,
  highlightStyle,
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
          style={part.highlight ? [styles.highlight, highlightStyle] : undefined}
        >
          {part.text}
        </Text>
      ))}
    </Text>
  );
}

const styles = StyleSheet.create({
  highlight: {
    backgroundColor: COLORS.highlight,
  },
});
