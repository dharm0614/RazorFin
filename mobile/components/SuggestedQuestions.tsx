import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';

import { colors, spacing } from '../constants/theme';
import type { ChatContextType } from '../navigation/chatParams';

const QUESTIONS: Record<string, string[]> = {
  pre_earnings_brief: [
    'Summarize the pre-earnings brief',
    'What are the biggest risks before earnings?',
    'How accurate has management guidance been?',
    'What should I listen for on the call?',
  ],
  company_profile: [
    'What changed in the latest filing?',
    'What did management guide for next quarter?',
    'Any concerning risk factors?',
    'What are insiders doing?',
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
  portfolio: [
    'What should I watch across my holdings this week?',
    'Which of my companies have the biggest risks right now?',
    'Summarize recent filing changes in my portfolio',
    'Compare my holdings on earnings outlook',
  ],
};

type Props = {
  contextType?: ChatContextType | string | null;
  onSelect: (question: string) => void;
};

export function SuggestedQuestions({ contextType, onSelect }: Props) {
  const qs = QUESTIONS[contextType ?? 'general'] ?? QUESTIONS.general;

  return (
    <View style={styles.wrap}>
      <Text style={styles.label}>Try asking:</Text>
      <View style={styles.chips}>
        {qs.map((q) => (
          <TouchableOpacity
            key={q}
            onPress={() => onSelect(q)}
            activeOpacity={0.7}
            style={styles.chip}
          >
            <Text style={styles.chipText}>{q}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    paddingBottom: spacing.base,
  },
  label: {
    color: colors.textSecondary,
    fontSize: 13,
    marginBottom: spacing.md,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  chip: {
    backgroundColor: colors.inputBackground,
    borderRadius: 16,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: colors.border,
  },
  chipText: {
    color: '#D1D5DB',
    fontSize: 13,
  },
});
