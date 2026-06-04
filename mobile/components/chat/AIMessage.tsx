import React, { useEffect, useRef } from 'react';
import { Animated, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import Markdown from 'react-native-markdown-display';
import { Ionicons } from '@expo/vector-icons';

import { colors } from '../../constants/theme';

const CITE_REGEX = /\[\[CITE:([0-9a-fA-F-]{36}):([^\]]+)\]\]/g;

type ContentPart =
  | { type: 'text'; content: string }
  | { type: 'citation'; filingId: string; label: string; sectionSlug: string };

function parseCitations(text: string): ContentPart[] {
  const parts: ContentPart[] = [];
  let lastIndex = 0;
  const regex = new RegExp(CITE_REGEX.source, CITE_REGEX.flags);
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ type: 'text', content: text.slice(lastIndex, match.index) });
    }
    const filingId = match[1] ?? '';
    const sectionSlug = match[2] ?? '';
    if (filingId) {
      parts.push({
        type: 'citation',
        filingId,
        sectionSlug,
        label: sectionSlug.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
      });
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push({ type: 'text', content: text.slice(lastIndex) });
  }

  if (parts.length === 0 && text.trim()) {
    parts.push({ type: 'text', content: text });
  }

  return parts;
}

const markdownStyles = StyleSheet.create({
  body: { color: colors.textPrimary, fontSize: 15, lineHeight: 24 },
  heading1: {
    color: colors.textPrimary,
    fontSize: 18,
    fontWeight: '700',
    marginTop: 16,
    marginBottom: 8,
    lineHeight: 26,
  },
  heading2: {
    color: colors.textPrimary,
    fontSize: 16,
    fontWeight: '700',
    marginTop: 14,
    marginBottom: 6,
    lineHeight: 24,
  },
  heading3: {
    color: '#E5E7EB',
    fontSize: 15,
    fontWeight: '600',
    marginTop: 12,
    marginBottom: 4,
  },
  strong: { color: colors.textPrimary, fontWeight: '700' },
  em: { color: '#D1D5DB', fontStyle: 'italic' },
  paragraph: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 24,
    marginBottom: 12,
    marginTop: 0,
  },
  bullet_list: { marginLeft: 0, marginBottom: 8 },
  ordered_list: { marginLeft: 0, marginBottom: 8 },
  list_item: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 24,
    marginBottom: 6,
  },
  bullet_list_icon: {
    color: colors.accentGreen,
    fontSize: 15,
    lineHeight: 24,
    marginRight: 8,
  },
  ordered_list_icon: {
    color: colors.accentGreen,
    fontSize: 15,
    lineHeight: 24,
    marginRight: 8,
  },
  hr: {
    backgroundColor: colors.border,
    height: 1,
    marginVertical: 16,
  },
  blockquote: {
    backgroundColor: '#0D2B1A',
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
    paddingLeft: 12,
    paddingVertical: 8,
    marginVertical: 8,
    borderRadius: 4,
  },
  code_inline: {
    backgroundColor: colors.inputBackground,
    color: colors.accentGreen,
    fontSize: 13,
    borderRadius: 4,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  fence: {
    backgroundColor: colors.cardBackground,
    borderRadius: 8,
    padding: 12,
    marginVertical: 8,
    borderWidth: 1,
    borderColor: colors.border,
  },
  code_block: {
    color: colors.accentGreen,
    fontSize: 13,
  },
  table: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    marginVertical: 8,
  },
  th: {
    backgroundColor: colors.cardBackground,
    padding: 8,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  td: {
    padding: 8,
    color: colors.textSecondary,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
});

function BlinkingCursor() {
  const opacity = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const animation = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0, duration: 500, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 1, duration: 500, useNativeDriver: true }),
      ])
    );
    animation.start();
    return () => animation.stop();
  }, [opacity]);

  return (
    <Animated.View
      style={[styles.cursor, { opacity }]}
    />
  );
}

export type AIMessageProps = {
  content: string;
  isStreaming?: boolean;
  onCitationPress?: (filingId: string, sectionName: string) => void;
};

export function AIMessage({ content, isStreaming = false, onCitationPress }: AIMessageProps) {
  if (!content.trim() && !isStreaming) return null;

  const parts = parseCitations(content);

  return (
    <View style={styles.row}>
      <View style={styles.avatar}>
        <Ionicons name="hardware-chip-outline" size={14} color={colors.accentGreen} />
      </View>

      <View style={styles.body}>
        <View style={styles.contentWrap}>
          {parts.map((part, index) => {
            if (part.type === 'citation') {
              return (
                <TouchableOpacity
                  key={`cite-${index}`}
                  onPress={() => onCitationPress?.(part.filingId, part.sectionSlug)}
                  activeOpacity={0.7}
                  style={styles.citeChip}
                >
                  <Ionicons name="document-text-outline" size={11} color={colors.accentGreen} />
                  <Text style={styles.citeChipText}>{part.label}</Text>
                </TouchableOpacity>
              );
            }

            if (!part.content.trim()) return null;

            return (
              <Markdown key={`md-${index}`} style={markdownStyles}>
                {part.content}
              </Markdown>
            );
          })}

          {isStreaming && (
            <View style={styles.cursorRow}>
              <BlinkingCursor />
            </View>
          )}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: 20,
  },
  avatar: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: '#0D2B1A',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 10,
    marginTop: 2,
    flexShrink: 0,
    borderWidth: 1,
    borderColor: 'rgba(0, 184, 92, 0.13)',
  },
  body: { flex: 1 },
  contentWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-start',
  },
  citeChip: {
    backgroundColor: 'rgba(0, 184, 92, 0.12)',
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderWidth: 1,
    borderColor: 'rgba(0, 184, 92, 0.3)',
    marginHorizontal: 2,
    marginVertical: 2,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    alignSelf: 'flex-start',
  },
  citeChipText: {
    color: colors.accentGreen,
    fontSize: 12,
    fontWeight: '600',
  },
  cursorRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 2,
    width: '100%',
  },
  cursor: {
    width: 2,
    height: 18,
    backgroundColor: colors.accentGreen,
    marginLeft: 2,
    borderRadius: 1,
  },
});
