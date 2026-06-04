import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { notes as notesApi } from '../api/client';
import { DARK_PLACEHOLDER, DARK_TEXT_INPUT } from '../constants/textInput';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';

interface Props {
  ticker: string;
  alertId?: string;
  filingId?: string;
}

export function MyNotesSection({ ticker, alertId, filingId }: Props) {
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const note = await notesApi.getForTarget({ alertId, filingId });
        if (note) setText(note.note_text);
      } catch {
        /* ignore */
      } finally {
        setLoading(false);
      }
    })();
  }, [alertId, filingId]);

  const save = async () => {
    if (!text.trim()) return;
    setSaving(true);
    try {
      await notesApi.save({
        ticker,
        note_text: text.trim(),
        alert_id: alertId,
        filing_id: filingId,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } finally {
      setSaving(false);
    }
  };

  return (
    <View style={styles.wrap}>
      <Text style={styles.title}>My Notes</Text>
      {loading ? (
        <ActivityIndicator color={colors.accentGreen} />
      ) : (
        <>
          <TextInput
            style={styles.input}
            multiline
            placeholder="Add your thoughts on this filing change. Your notes are private and only visible to you."
            placeholderTextColor={DARK_PLACEHOLDER}
            value={text}
            onChangeText={setText}
          />
          <PressableScale
            style={[styles.saveBtn, saving && styles.saveBtnDisabled]}
            onPress={save}
            disabled={saving || !text.trim()}
          >
            <Text style={styles.saveBtnText}>
              {saving ? 'Saving…' : saved ? 'Saved' : 'Save'}
            </Text>
          </PressableScale>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginTop: spacing.xl,
    paddingTop: spacing.base,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  title: {
    fontWeight: '700',
    fontSize: 16,
    color: colors.textPrimary,
    marginBottom: spacing.sm,
  },
  input: {
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.base,
    minHeight: 100,
    fontSize: 14,
    textAlignVertical: 'top',
    ...DARK_TEXT_INPUT,
  },
  saveBtn: {
    marginTop: spacing.sm,
    backgroundColor: colors.accentGreen,
    borderRadius: radius.md,
    padding: spacing.md,
    alignItems: 'center',
  },
  saveBtnDisabled: { opacity: 0.6 },
  saveBtnText: { color: colors.background, fontWeight: '700' },
  hint: { ...typography.caption, marginTop: spacing.xs },
});
