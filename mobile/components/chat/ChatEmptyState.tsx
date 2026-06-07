import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { colors } from '../../constants/theme';
import type { ChatContextType } from '../../navigation/chatParams';

const QUESTIONS: Record<string, string[]> = {
  portfolio: [
    'What are the key risks across my portfolio?',
    'Which of my companies has upcoming earnings?',
    'Are any insiders selling in my holdings?',
    'Which of my stocks looks most concerning?',
  ],
  watchlist: [
    'Should I consider buying NVDA based on recent filings?',
    'How does NVDA compare to AMD on margins and growth?',
    'What are the biggest risks in NVDA latest 10-K?',
    'What did management say about guidance in the last earnings call?',
  ],
  company_profile: [
    'What changed in the latest filing?',
    'What did management guide for next quarter?',
    'Any concerning risk factors?',
    'What are insiders doing?',
  ],
  pre_earnings_brief: [
    'Summarize the pre-earnings brief',
    'What are the biggest risks before earnings?',
    'How accurate has management guidance been?',
    'What should I listen for on the call?',
  ],
  alert_detail: [
    'Why does this change matter?',
    'How significant is this versus prior filings?',
    'What should I watch for next?',
    'Has management addressed this before?',
  ],
  general: [
    'What are the key risks across my portfolio?',
    'Which companies have upcoming earnings?',
    'Any material changes in the last 30 days?',
    'What should I be watching this week?',
  ],
};

type Props = {
  contextType: ChatContextType | string;
  onSelect: (question: string) => void;
};

export function ChatEmptyState({ contextType, onSelect }: Props) {
  const qs = QUESTIONS[contextType] ?? QUESTIONS.general;

  return (
    <View style={styles.wrap}>
      <View style={styles.hero}>
        <View style={styles.iconWrap}>
          <Ionicons name="hardware-chip-outline" size={26} color={colors.accentGreen} />
        </View>
        <Text style={styles.title}>Ask me anything</Text>
        <Text style={styles.subtitle}>
          I combine your portfolio data, SEC filings, and comprehensive financial knowledge to
          give you the best possible answers.
        </Text>
      </View>

      <Text style={styles.sectionLabel}>Try asking</Text>

      <View style={styles.list}>
        {qs.map((q) => (
          <TouchableOpacity
            key={q}
            onPress={() => onSelect(q)}
            activeOpacity={0.7}
            style={styles.chip}
          >
            <Text style={styles.chipText}>{q}</Text>
            <Ionicons name="arrow-forward" size={16} color="#4B5563" style={styles.chipArrow} />
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flex: 1,
    paddingTop: 32,
  },
  hero: {
    alignItems: 'center',
    marginBottom: 24,
  },
  iconWrap: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#0D2B1A',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: 'rgba(0, 184, 92, 0.13)',
    marginBottom: 16,
  },
  title: {
    color: colors.textPrimary,
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 8,
    textAlign: 'center',
  },
  subtitle: {
    color: colors.textSecondary,
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
    paddingHorizontal: 32,
  },
  sectionLabel: {
    color: '#4B5563',
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'uppercase',
    letterSpacing: 0.8,
    marginBottom: 12,
    paddingHorizontal: 16,
  },
  list: {
    paddingHorizontal: 16,
    gap: 8,
  },
  chip: {
    backgroundColor: colors.cardBackground,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderWidth: 1,
    borderColor: colors.border,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  chipText: {
    color: '#D1D5DB',
    fontSize: 14,
    lineHeight: 20,
    flex: 1,
  },
  chipArrow: {
    marginLeft: 8,
  },
});
