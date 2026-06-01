import React, { useEffect, useRef, useState } from 'react';
import {
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import Animated, { FadeInUp } from 'react-native-reanimated';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { chat } from '../api/client';
import type { Receipt } from '../api/types';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { HighlightedText } from '../components/HighlightedText';
import { PressableScale } from '../components/ui/PressableScale';
import { TypingIndicator } from '../components/ui/TypingIndicator';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type {
  AlertsStackParamList,
  ChatStackParamList,
  HomeStackParamList,
  SearchStackParamList,
} from '../navigation/types';
import { hapticMedium } from '../utils/haptics';

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'Chat'>
  | NativeStackScreenProps<AlertsStackParamList, 'Chat'>
  | NativeStackScreenProps<SearchStackParamList, 'Chat'>
  | NativeStackScreenProps<ChatStackParamList, 'Chat'>;

interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  receipts?: Receipt[];
}

export function ChatScreen({ route }: Props) {
  const { ticker, initialQuestion, autoFocus, filingId, filingLabel } = route.params;
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const inputRef = useRef<TextInput>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState(initialQuestion ?? '');
  const [loading, setLoading] = useState(false);
  const [selectedReceipt, setSelectedReceipt] = useState<Receipt | null>(null);

  useEffect(() => {
    if (autoFocus) {
      const t = setTimeout(() => inputRef.current?.focus(), 300);
      return () => clearTimeout(t);
    }
  }, [autoFocus]);

  const performSend = async (q: string) => {
    void hapticMedium();
    setInput('');
    const userMsg: Message = { id: Date.now().toString(), role: 'user', text: q };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);
    try {
      const res = await chat.query(q, ticker, null, filingId ?? null);
      setMessages((m) => [
        ...m,
        {
          id: `${Date.now()}-ai`,
          role: 'assistant',
          text: res.answer,
          receipts: res.receipts,
        },
      ]);
    } catch {
      setMessages((m) => [
        ...m,
        {
          id: `${Date.now()}-err`,
          role: 'assistant',
          text: 'Sorry, I could not answer that. Check your credits or connection.',
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const send = () => {
    const q = input.trim();
    if (!q || loading) return;
    if (!requireTrial(() => void performSend(q))) return;
  };

  const renderCitation = (text: string, receipts?: Receipt[]) => {
    if (!receipts?.length) {
      return <Text style={styles.aiText}>{text}</Text>;
    }
    const parts = text.split(/(\[CITE:[0-9a-fA-F-]{36}\])/g);
    return (
      <Text style={styles.aiText}>
        {parts.map((part, i) => {
          const match = part.match(/\[CITE:([0-9a-fA-F-]{36})\]/);
          if (match) {
            const receipt = receipts.find((r) => r.chunk_id === match[1]);
            return (
              <Text
                key={i}
                style={styles.citePill}
                onPress={() => receipt && setSelectedReceipt(receipt)}
              >
                source
              </Text>
            );
          }
          return <Text key={i}>{part}</Text>;
        })}
      </Text>
    );
  };

  const canSend = input.trim().length > 0 && !loading;

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      keyboardVerticalOffset={Platform.OS === 'ios' ? 88 : 0}
    >
      <View style={styles.container}>
        {filingLabel ? (
          <View style={styles.contextBanner}>
            <Ionicons name="document-text-outline" size={16} color={colors.primaryDark} />
            <Text style={styles.contextText} numberOfLines={2}>
              Asking about {filingLabel}
            </Text>
          </View>
        ) : null}
        <FlatList
          data={messages}
          keyExtractor={(item) => item.id}
          contentContainerStyle={{
            padding: spacing.md,
            paddingBottom: spacing.base,
          }}
          renderItem={({ item, index }) => (
            <Animated.View
              entering={FadeInUp.duration(280).springify()}
              style={[
                styles.bubble,
                item.role === 'user' ? styles.userBubble : styles.aiBubble,
              ]}
            >
              {item.role === 'user' ? (
                <Text style={styles.userText}>{item.text}</Text>
              ) : (
                <>
                  {renderCitation(item.text, item.receipts)}
                  <InvestmentDisclaimer />
                </>
              )}
            </Animated.View>
          )}
          ListFooterComponent={loading ? <TypingIndicator /> : null}
        />

        <View style={[styles.inputArea, { paddingBottom: Math.max(insets.bottom, spacing.sm) }]}>
          <TextInput
            ref={inputRef}
            style={styles.input}
            value={input}
            onChangeText={setInput}
            placeholder="Ask about this company…"
            placeholderTextColor={colors.textTertiary}
            multiline
          />
          <PressableScale
            style={[styles.sendBtn, !canSend && styles.sendBtnDisabled]}
            onPress={send}
            disabled={!canSend}
            scaleTo={0.95}
            enableHaptic={false}
          >
            <Ionicons name="arrow-up" size={20} color={colors.white} />
          </PressableScale>
        </View>
      </View>

      <Modal visible={selectedReceipt != null} animationType="slide" transparent>
        <Pressable style={styles.sheetOverlay} onPress={() => setSelectedReceipt(null)}>
          <Pressable style={styles.sheet} onPress={(e) => e.stopPropagation()}>
            <View style={styles.sheetHandle} />
            <Text style={styles.sheetTitle}>{selectedReceipt?.section_name}</Text>
            <Text style={styles.sheetMeta}>Page {selectedReceipt?.page_number}</Text>
            {selectedReceipt && (
              <HighlightedText
                text={selectedReceipt.chunk_raw_text}
                highlightStart={(() => {
                  const s = selectedReceipt.sentence_text;
                  const idx = s ? selectedReceipt.chunk_raw_text.indexOf(s) : -1;
                  return idx >= 0 ? idx : selectedReceipt.sentence_char_start;
                })()}
                highlightEnd={(() => {
                  const s = selectedReceipt.sentence_text;
                  const idx = s ? selectedReceipt.chunk_raw_text.indexOf(s) : -1;
                  return idx >= 0
                    ? idx + s.length
                    : selectedReceipt.sentence_char_end;
                })()}
                style={styles.sheetBody}
                dimSurrounding
              />
            )}
            <PressableScale onPress={() => setSelectedReceipt(null)}>
              <Text style={styles.sheetClose}>Close</Text>
            </PressableScale>
          </Pressable>
        </Pressable>
      </Modal>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  container: { flex: 1 },
  contextBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    backgroundColor: colors.inputBackground,
    borderBottomWidth: 1,
    borderBottomColor: colors.borderLight,
  },
  contextText: { ...typography.caption, flex: 1, color: colors.textSecondary },
  bubble: {
    maxWidth: '85%',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    marginBottom: spacing.sm,
    borderRadius: radius.xl,
  },
  userBubble: {
    alignSelf: 'flex-end',
    maxWidth: '78%',
    backgroundColor: colors.primaryDark,
    borderBottomRightRadius: spacing.xs,
  },
  aiBubble: {
    alignSelf: 'flex-start',
    maxWidth: '85%',
    backgroundColor: colors.inputBackground,
    borderBottomLeftRadius: spacing.xs,
  },
  userText: {
    ...typography.body,
    color: colors.white,
    lineHeight: 22,
  },
  aiText: {
    ...typography.body,
    lineHeight: 22,
    color: colors.textPrimary,
  },
  citePill: {
    backgroundColor: colors.citationBg,
    color: colors.citationText,
    fontSize: 12,
    fontWeight: '600',
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
    borderRadius: radius.full,
    overflow: 'hidden',
  },
  inputArea: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.base,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.borderLight,
    backgroundColor: colors.background,
  },
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    backgroundColor: colors.inputBackground,
    borderRadius: 22,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    ...typography.body,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendBtnDisabled: {
    opacity: 0.4,
  },
  sheetOverlay: {
    flex: 1,
    backgroundColor: colors.overlay,
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: colors.background,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing['3xl'],
    maxHeight: '70%',
  },
  sheetHandle: {
    width: 36,
    height: 4,
    borderRadius: 2,
    backgroundColor: colors.sheetHandle,
    alignSelf: 'center',
    marginTop: spacing.sm,
    marginBottom: spacing.base,
  },
  sheetTitle: { ...typography.title, fontSize: 18 },
  sheetMeta: {
    ...typography.caption,
    color: colors.textTertiary,
    marginBottom: spacing.md,
  },
  sheetBody: {
    fontSize: 14,
    lineHeight: 22,
    marginBottom: spacing.xl,
  },
  sheetClose: {
    ...typography.body,
    fontWeight: '600',
    color: colors.primaryDark,
    textAlign: 'center',
  },
});
