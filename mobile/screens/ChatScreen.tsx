import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  FlatList,
  Keyboard,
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
import { Bot, ArrowUp, FileText, X } from 'lucide-react-native';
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
  RootStackParamList,
  SearchStackParamList,
} from '../navigation/types';
import { hapticMedium } from '../utils/haptics';

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'Chat'>
  | NativeStackScreenProps<AlertsStackParamList, 'Chat'>
  | NativeStackScreenProps<SearchStackParamList, 'Chat'>
  | NativeStackScreenProps<ChatStackParamList, 'Chat'>
  | NativeStackScreenProps<RootStackParamList, 'ContextChat'>;

interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  receipts?: Receipt[];
}

export function ChatScreen({ route, navigation }: Props) {
  const {
    ticker,
    initialQuestion,
    autoFocus,
    filingId,
    filingLabel,
    contextType,
    contextData,
    presentationModal,
  } = route.params;
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const inputRef = useRef<TextInput>(null);
  const listRef = useRef<FlatList<Message>>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState(initialQuestion ?? '');
  const [loading, setLoading] = useState(false);
  const [selectedReceipt, setSelectedReceipt] = useState<Receipt | null>(null);

  const scrollToBottom = () => {
    requestAnimationFrame(() => {
      listRef.current?.scrollToEnd({ animated: true });
    });
  };

  useLayoutEffect(() => {
    if (presentationModal) {
      navigation.setOptions({
        headerLeft: () => (
          <PressableScale onPress={() => navigation.goBack()} style={styles.modalClose}>
            <X size={22} color={colors.accentGreen} />
            <Text style={styles.modalCloseText}>Close</Text>
          </PressableScale>
        ),
      });
    }
  }, [navigation, presentationModal]);

  useEffect(() => {
    if (autoFocus) {
      const t = setTimeout(() => inputRef.current?.focus(), 300);
      return () => clearTimeout(t);
    }
  }, [autoFocus]);

  useEffect(() => {
    if (messages.length > 0 || loading) {
      const t = setTimeout(scrollToBottom, 80);
      return () => clearTimeout(t);
    }
  }, [messages, loading]);

  const performSend = async (q: string) => {
    Keyboard.dismiss();
    void hapticMedium();
    setInput('');

    const conversationHistory = messages.map((m) => ({
      role: m.role,
      content: m.text,
    }));

    const userMsg: Message = { id: Date.now().toString(), role: 'user', text: q };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);
    try {
      const res = await chat.query({
        question: q,
        ticker,
        contextType: contextType ?? 'general',
        contextData: contextData ?? null,
        conversationHistory,
        filingId: filingId ?? null,
      });
      setMessages((m) => [
        ...m,
        {
          id: `${Date.now()}-ai`,
          role: 'assistant',
          text: res.answer,
          receipts: res.receipts,
        },
      ]);
    } catch (err: unknown) {
      const detail =
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { data?: { detail?: string }; status?: number } }).response
          ?.data?.detail;
      const status = (err as { response?: { status?: number } })?.response?.status;
      let message = 'Sorry, I could not answer that. Check your credits or connection.';
      if (status === 429) {
        message = 'You have used all your query credits. Upgrade to Platinum for unlimited queries.';
      } else if (typeof detail === 'string' && detail.length > 0) {
        message = `Sorry, I could not answer that. (${detail})`;
      }
      if (__DEV__) {
        console.warn('[ChatScreen] query failed', status, detail, err);
      }
      setMessages((m) => [
        ...m,
        {
          id: `${Date.now()}-err`,
          role: 'assistant',
          text: message,
        },
      ]);
    } finally {
      setLoading(false);
      Keyboard.dismiss();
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
    const cleaned = parts.filter((p) => !/\[CITE:/.test(p)).join('');
    return (
      <View>
        <Text style={styles.aiText}>{cleaned}</Text>
        <View style={styles.chipRow}>
          {receipts.map((r) => (
            <PressableScale
              key={r.chunk_id}
              style={styles.citeChip}
              onPress={() => setSelectedReceipt(r)}
            >
              <FileText size={12} color={colors.accentGreen} />
              <Text style={styles.citeChipText}>
                {r.section_name?.slice(0, 24) ?? 'Filing'} · p.{r.page_number ?? '—'}
              </Text>
            </PressableScale>
          ))}
        </View>
      </View>
    );
  };

  const canSend = input.trim().length > 0 && !loading;

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      keyboardVerticalOffset={Platform.OS === 'ios' ? 90 : 0}
    >
      <View style={styles.container}>
        {filingLabel ? (
          <View style={styles.contextBanner}>
            <FileText size={16} color={colors.accentGreen} />
            <Text style={styles.contextText} numberOfLines={2}>
              Asking about {filingLabel}
            </Text>
          </View>
        ) : null}
        <FlatList
          ref={listRef}
          style={styles.list}
          data={messages}
          keyExtractor={(item) => item.id}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          onContentSizeChange={scrollToBottom}
          onLayout={scrollToBottom}
          contentContainerStyle={styles.listContent}
          renderItem={({ item }) => (
            <Animated.View entering={FadeInUp.duration(280).springify()}>
              {item.role === 'user' ? (
                <View style={[styles.bubble, styles.userBubble]}>
                  <Text style={styles.userText}>{item.text}</Text>
                </View>
              ) : (
                <View style={styles.aiRow}>
                  <View style={styles.aiIcon}>
                    <Bot size={18} color={colors.accentGreen} />
                  </View>
                  <View style={styles.aiContent}>
                    {renderCitation(item.text, item.receipts)}
                    <InvestmentDisclaimer />
                  </View>
                </View>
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
            style={[styles.sendBtn, canSend && styles.sendBtnActive, !canSend && styles.sendBtnDisabled]}
            onPress={send}
            disabled={!canSend}
            scaleTo={0.95}
            enableHaptic={false}
          >
            <ArrowUp size={20} color={canSend ? colors.background : colors.textSecondary} />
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
  list: { flex: 1 },
  listContent: {
    padding: spacing.md,
    paddingBottom: spacing.base,
    flexGrow: 1,
  },
  modalClose: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingRight: spacing.sm,
  },
  modalCloseText: {
    fontSize: 17,
    color: colors.accentGreen,
  },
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
    maxWidth: '78%',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    marginBottom: spacing.sm,
    borderRadius: radius.lg,
    alignSelf: 'flex-end',
  },
  userBubble: {
    backgroundColor: colors.userBubble,
    borderBottomRightRadius: spacing.xs,
  },
  aiRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: spacing.md,
    maxWidth: '92%',
  },
  aiIcon: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.sm,
    marginTop: 2,
  },
  aiContent: { flex: 1 },
  userText: {
    ...typography.body,
    color: colors.textPrimary,
    lineHeight: 22,
  },
  aiText: {
    ...typography.body,
    lineHeight: 24,
    color: colors.textPrimary,
  },
  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginTop: spacing.sm,
  },
  citeChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.citationBorder,
    paddingHorizontal: spacing.sm,
    paddingVertical: 6,
    borderRadius: radius.sm,
  },
  citeChipText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  inputArea: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.base,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.cardBackground,
  },
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    backgroundColor: colors.background,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    ...typography.body,
    color: colors.textPrimary,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendBtnActive: {
    backgroundColor: colors.accentGreen,
    shadowColor: colors.accentGreen,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.45,
    shadowRadius: 8,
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
    color: colors.accentGreen,
    textAlign: 'center',
  },
});
