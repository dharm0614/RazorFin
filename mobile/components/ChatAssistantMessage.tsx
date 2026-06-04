import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import Markdown from 'react-native-markdown-display';

import { colors } from '../constants/theme';
import { stripChatDisclaimer } from '../utils/stripChatDisclaimer';

const CITE_REGEX = /\[\[CITE:([0-9a-fA-F-]{36}):([^\]]+)\]\]/g;

const markdownStyles = StyleSheet.create({
  body: { color: colors.textPrimary, fontSize: 15, lineHeight: 24 },
  heading1: {
    color: colors.textPrimary,
    fontSize: 18,
    fontWeight: '700',
    marginTop: 12,
    marginBottom: 6,
  },
  heading2: {
    color: colors.textPrimary,
    fontSize: 16,
    fontWeight: '700',
    marginTop: 10,
    marginBottom: 4,
  },
  heading3: {
    color: colors.textPrimary,
    fontSize: 16,
    fontWeight: '700',
    marginTop: 10,
    marginBottom: 4,
  },
  strong: { color: colors.textPrimary, fontWeight: '700' },
  em: { color: '#D1D5DB', fontStyle: 'italic' },
  bullet_list: { marginLeft: 4, marginTop: 4, marginBottom: 4 },
  ordered_list: { marginLeft: 4, marginTop: 4, marginBottom: 4 },
  list_item: { color: colors.textPrimary, fontSize: 15, lineHeight: 24, marginBottom: 4 },
  hr: { backgroundColor: colors.border, height: 1, marginVertical: 12 },
  paragraph: { marginTop: 0, marginBottom: 8 },
  blockquote: {
    backgroundColor: colors.inputBackground,
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
    paddingLeft: 12,
    paddingVertical: 8,
    marginVertical: 8,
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
    backgroundColor: colors.inputBackground,
    borderRadius: 8,
    padding: 12,
    marginVertical: 8,
  },
});

type Props = {
  text?: string | null;
  onOpenFiling: (filingId: string, sectionName: string) => void;
};

function formatSectionLabel(section: string): string {
  return (section ?? '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ChatAssistantMessage({ text, onOpenFiling }: Props) {
  const displayText = stripChatDisclaimer(text ?? '');
  if (!displayText.trim()) {
    return null;
  }

  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  const regex = new RegExp(CITE_REGEX.source, CITE_REGEX.flags);
  while ((match = regex.exec(displayText)) !== null) {
    if (match.index > lastIndex) {
      const segment = displayText.slice(lastIndex, match.index);
      if (segment.trim()) {
        nodes.push(
          <Markdown key={`md-${key++}`} style={markdownStyles}>
            {segment}
          </Markdown>
        );
      }
    }
    const filingId = match[1] ?? '';
    const sectionName = match[2] ?? '';
    if (filingId) {
      nodes.push(
        <TouchableOpacity
          key={`cite-${key++}`}
          onPress={() => onOpenFiling(filingId, sectionName)}
          style={styles.citeChip}
          activeOpacity={0.7}
        >
          <Text style={styles.citeChipText}>{formatSectionLabel(sectionName)}</Text>
        </TouchableOpacity>
      );
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < displayText.length) {
    const tail = displayText.slice(lastIndex);
    if (tail.trim()) {
      nodes.push(
        <Markdown key={`md-${key++}`} style={markdownStyles}>
          {tail}
        </Markdown>
      );
    }
  }

  if (nodes.length === 0) {
    return (
      <View style={styles.wrap}>
        <Markdown style={markdownStyles}>{displayText}</Markdown>
      </View>
    );
  }

  return <View style={styles.wrap}>{nodes}</View>;
}

const styles = StyleSheet.create({
  wrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-start',
    flex: 1,
  },
  citeChip: {
    backgroundColor: 'rgba(0, 210, 106, 0.15)',
    borderRadius: 4,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderWidth: 1,
    borderColor: colors.accentGreen,
    marginHorizontal: 2,
    marginVertical: 2,
  },
  citeChipText: {
    color: colors.accentGreen,
    fontSize: 11,
    fontWeight: '600',
  },
});
