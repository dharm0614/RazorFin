import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Bot, ArrowUp, FileText, X } from 'lucide-react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { chat } from '../api/client';
import type { Receipt } from '../api/types';
import { ChatAssistantMessage } from '../components/ChatAssistantMessage';
import { PressableScale } from '../components/ui/PressableScale';
import { TypingIndicator } from '../components/ui/TypingIndicator';
import { colors, spacing } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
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
  streaming?: boolean;
}

const STATIC_DISCLAIMER =
  'RazorFin provides information from public SEC filings. This is not investment advice.';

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
  const scrollRef = useRef<ScrollView>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState(initialQuestion ?? '');
  const [inputFocused, setInputFocused] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [awaitingFirstToken, setAwaitingFirstToken] = useState(false);

  const keyboardOffset = Platform.OS === 'ios' ? insets.top + 44 : 0;

  const scrollToBottom = useCallback((animated = true) => {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollToEnd({ animated });
    });
  }, []);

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
    if (messages.length > 0 || awaitingFirstToken || streaming) {
      const t = setTimeout(() => scrollToBottom(true), 50);
      return () => clearTimeout(t);
    }
  }, [messages, awaitingFirstToken, streaming, scrollToBottom]);

  const openFiling = useCallback(
    (targetFilingId: string, sectionName: string) => {
      const params = {
        ticker,
        filingId: targetFilingId,
        highlight: sectionName.replace(/_/g, ' '),
      };
      const state = navigation.getState();
      if ((state.routeNames as string[]).includes('FilingDetail')) {
        (navigation as { navigate: (s: string, p: object) => void }).navigate(
          'FilingDetail',
          params
        );
        return;
      }
      if (navigationRef.isReady()) {
        navigationRef.navigate('Main', {
          screen: 'Home',
          params: { screen: 'FilingDetail', params },
        });
      }
    },
    [navigation, ticker]
  );

  const performSend = async (q: string) => {
    Keyboard.dismiss();
    void hapticMedium();
    setInput('');

    const conversationHistory = messages.map((m) => ({
      role: m.role,
      content: m.text,
    }));

    const userMsg: Message = { id: Date.now().toString(), role: 'user', text: q };
    const assistantId = `${Date.now()}-ai`;

    setMessages((m) => [...m, userMsg]);
    setStreaming(true);
    setAwaitingFirstToken(true);

    setMessages((m) => [
      ...m,
      { id: assistantId, role: 'assistant', text: '', streaming: true },
    ]);

    try {
      await chat.stream(
        {
          question: q,
          ticker,
          contextType: contextType ?? 'general',
          contextData: contextData ?? null,
          conversationHistory,
          filingId: filingId ?? null,
        },
        {
          onText: (text) => {
            setAwaitingFirstToken(false);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantId ? { ...msg, text: msg.text + text } : msg
              )
            );
            scrollToBottom(false);
          },
          onDone: (meta) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantId
                  ? {
                      ...msg,
                      streaming: false,
                      receipts: meta.receipts,
                    }
                  : msg
              )
            );
          },
          onError: (detail) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantId
                  ? {
                      ...msg,
                      streaming: false,
                      text:
                        detail.includes('429') || detail.toLowerCase().includes('credit')
                          ? 'You have used all your query credits. Upgrade to Platinum for unlimited queries.'
                          : `Sorry, I could not answer that. (${detail})`,
                    }
                  : msg
              )
            );
          },
        }
      );
    } catch (err: unknown) {
      if (__DEV__) {
        console.warn('[ChatScreen] stream failed', err);
      }
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantId
            ? {
                ...msg,
                streaming: false,
                text: 'Sorry, I could not answer that. Check your credits or connection.',
              }
            : msg
        )
      );
    } finally {
      setStreaming(false);
      setAwaitingFirstToken(false);
      Keyboard.dismiss();
      scrollToBottom(true);
    }
  };

  const send = () => {
    const q = input.trim();
    if (!q || streaming) return;
    if (!requireTrial(() => void performSend(q))) return;
  };

  const canSend = input.trim().length > 0 && !streaming;

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      keyboardVerticalOffset={keyboardOffset}
    >
      {filingLabel ? (
        <View style={styles.contextBanner}>
          <FileText size={12} color={colors.accentGreen} />
          <Text style={styles.contextText} numberOfLines={1}>
            Asking about {filingLabel}
          </Text>
        </View>
      ) : null}

      <Text style={styles.staticDisclaimer}>{STATIC_DISCLAIMER}</Text>

      <ScrollView
        ref={scrollRef}
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        onContentSizeChange={() => scrollToBottom(false)}
      >
        {messages.map((item) =>
          item.role === 'user' ? (
            <View key={item.id} style={styles.userRow}>
              <View style={styles.userBubble}>
                <Text style={styles.userText}>{item.text}</Text>
              </View>
            </View>
          ) : (
            <View key={item.id} style={styles.aiRow}>
              <View style={styles.aiIcon}>
                <Bot size={16} color={colors.accentGreen} />
              </View>
              <View style={styles.aiContent}>
                {item.text.length > 0 ? (
                  <ChatAssistantMessage
                    text={item.text}
                    onOpenFiling={openFiling}
                  />
                ) : item.streaming && awaitingFirstToken ? (
                  <TypingIndicator />
                ) : null}
              </View>
            </View>
          )
        )}
      </ScrollView>

      <View
        style={[
          styles.inputArea,
          { paddingBottom: Math.max(insets.bottom, spacing.sm) },
        ]}
      >
        <TextInput
          ref={inputRef}
          style={[styles.input, inputFocused && styles.inputFocused]}
          value={input}
          onChangeText={setInput}
          onFocus={() => setInputFocused(true)}
          onBlur={() => setInputFocused(false)}
          placeholder="Ask about this company…"
          placeholderTextColor={colors.textTertiary}
          multiline
          editable={!streaming}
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
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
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
    gap: 6,
    height: 28,
    paddingHorizontal: spacing.md,
    backgroundColor: colors.inputBackground,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  contextText: {
    fontSize: 12,
    color: colors.textSecondary,
    flex: 1,
  },
  staticDisclaimer: {
    fontSize: 11,
    lineHeight: 14,
    color: colors.textTertiary,
    paddingHorizontal: spacing.md,
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  scroll: { flex: 1 },
  scrollContent: {
    flexGrow: 1,
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: spacing.base,
  },
  userRow: {
    alignItems: 'flex-end',
    marginBottom: spacing.base,
  },
  userBubble: {
    maxWidth: '80%',
    backgroundColor: '#0D2B1A',
    borderRadius: 18,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
  },
  userText: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 22,
  },
  aiRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: spacing.base,
    maxWidth: '100%',
  },
  aiIcon: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: 'rgba(0, 210, 106, 0.12)',
    borderWidth: 1,
    borderColor: 'rgba(0, 210, 106, 0.35)',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 8,
    marginTop: 2,
  },
  aiContent: {
    flex: 1,
    paddingRight: spacing.xs,
  },
  inputArea: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.base,
    paddingTop: spacing.sm,
    backgroundColor: '#141420',
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    backgroundColor: colors.background,
    borderRadius: 24,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    fontSize: 15,
    color: colors.textPrimary,
  },
  inputFocused: {
    borderColor: colors.accentGreen,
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
  },
  sendBtnDisabled: {
    opacity: 0.45,
  },
});
