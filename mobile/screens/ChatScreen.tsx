import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  Animated,
  Keyboard,
  KeyboardEvent,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';

import { chat } from '../api/client';
import type { Receipt } from '../api/types';
import { ChatAssistantMessage } from '../components/ChatAssistantMessage';
import { SuggestedQuestions } from '../components/SuggestedQuestions';
import { TypingDot } from '../components/TypingDot';
import { colors, spacing } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
import type { ChatContextType } from '../navigation/chatParams';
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
  content: string;
  receipts?: Receipt[];
}

const STATIC_DISCLAIMER =
  'RazorFin provides information from public SEC filings. Not investment advice.';

function contextLabelFor(
  ticker: string,
  contextType?: ChatContextType | null,
  filingLabel?: string
): string | null {
  if (filingLabel) return filingLabel;
  if (!contextType || contextType === 'general') return null;
  if (contextType === 'pre_earnings_brief') return `${ticker} Pre-Earnings Brief`;
  if (contextType === 'company_profile') return `${ticker} Company Profile`;
  if (contextType === 'alert_detail') return `${ticker} Alert`;
  return null;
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
  const scrollViewRef = useRef<ScrollView>(null);
  const keyboardHeight = useRef(new Animated.Value(0)).current;

  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationHistory, setConversationHistory] = useState<
    Array<{ role: string; content: string }>
  >([]);
  const [inputText, setInputText] = useState(initialQuestion ?? '');
  const [isFocused, setIsFocused] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [awaitingFirstToken, setAwaitingFirstToken] = useState(false);

  const isModal =
    presentationModal === true || route.name === 'ContextChat';
  const contextLabel = contextLabelFor(
    ticker,
    contextType ?? 'general',
    filingLabel
  );
  const resolvedContextType = (contextType ?? 'general') as ChatContextType;

  const scrollToBottom = useCallback((animated = true) => {
    requestAnimationFrame(() => {
      scrollViewRef.current?.scrollToEnd({ animated });
    });
  }, []);

  useLayoutEffect(() => {
    navigation.setOptions({ headerShown: false });
  }, [navigation]);

  useEffect(() => {
    const showEvent = Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow';
    const hideEvent = Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide';

    const showSub = Keyboard.addListener(showEvent, (e: KeyboardEvent) => {
      Animated.timing(keyboardHeight, {
        toValue: e.endCoordinates.height,
        duration: e.duration || 250,
        useNativeDriver: false,
      }).start(() => scrollToBottom(true));
    });

    const hideSub = Keyboard.addListener(hideEvent, (e: KeyboardEvent) => {
      Animated.timing(keyboardHeight, {
        toValue: 0,
        duration: e.duration || 250,
        useNativeDriver: false,
      }).start();
    });

    return () => {
      showSub.remove();
      hideSub.remove();
    };
  }, [keyboardHeight, scrollToBottom]);

  useEffect(() => {
    if (autoFocus) {
      const t = setTimeout(() => inputRef.current?.focus(), 300);
      return () => clearTimeout(t);
    }
  }, [autoFocus]);

  useEffect(() => {
    if (messages.length > 0 || isLoading) {
      const t = setTimeout(() => scrollToBottom(true), 50);
      return () => clearTimeout(t);
    }
  }, [messages, isLoading, scrollToBottom]);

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

  const handleSend = useCallback(
    async (overrideMessage?: string) => {
      const message = (overrideMessage ?? inputText).trim();
      if (!message || isLoading) return;

      void hapticMedium();
      setInputText('');
      Keyboard.dismiss();
      setIsLoading(true);
      setAwaitingFirstToken(true);

      const userMessage: Message = {
        id: Date.now().toString(),
        role: 'user',
        content: message,
      };
      const assistantId = `${Date.now() + 1}-ai`;
      const historyForApi = [...conversationHistory];

      setMessages((prev) => [
        ...prev,
        userMessage,
        { id: assistantId, role: 'assistant', content: '' },
      ]);
      setTimeout(() => scrollToBottom(true), 50);

      let assistantAnswer = '';

      try {
        await chat.send(
          {
            question: message,
            ticker,
            contextType: resolvedContextType,
            contextData: contextData ?? null,
            conversationHistory: historyForApi,
            filingId: filingId ?? null,
          },
          {
            onText: (text) => {
              setAwaitingFirstToken(false);
              assistantAnswer += text;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + text }
                    : m
                )
              );
              scrollToBottom(false);
            },
            onDone: (meta) => {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, receipts: meta.receipts } : m
                )
              );
            },
            onError: () => {
              /* handled via catch / fallback in client */
            },
          }
        );
      } catch {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: 'Something went wrong. Please try again.',
                }
              : m
          )
        );
        assistantAnswer = 'Something went wrong. Please try again.';
      } finally {
        setIsLoading(false);
        setAwaitingFirstToken(false);
        const finalAssistant = assistantAnswer.trim();
        if (finalAssistant) {
          setConversationHistory((prev) => [
            ...prev,
            { role: 'user', content: message },
            { role: 'assistant', content: finalAssistant },
          ]);
        }
        setTimeout(() => scrollToBottom(true), 100);
      }
    },
    [
      inputText,
      isLoading,
      conversationHistory,
      ticker,
      resolvedContextType,
      contextData,
      filingId,
      scrollToBottom,
    ]
  );

  const handleSuggestedQuestion = useCallback(
    (question: string) => {
      if (!requireTrial(() => void handleSend(question))) return;
    },
    [requireTrial, handleSend]
  );

  const trySend = () => {
    const q = inputText.trim();
    if (!q || isLoading) return;
    if (!requireTrial(() => void handleSend())) return;
  };

  const canSend = inputText.trim().length > 0 && !isLoading;
  const showTyping = isLoading && awaitingFirstToken;

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.header}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={[
            styles.headerBtn,
            isModal && styles.headerBtnModal,
          ]}
        >
          <Ionicons
            name={isModal ? 'close' : 'chevron-back'}
            size={16}
            color={isModal ? colors.accentGreen : colors.textPrimary}
          />
          <Text
            style={[
              styles.headerBtnText,
              isModal && styles.headerBtnTextModal,
            ]}
          >
            {isModal ? 'Close' : 'Back'}
          </Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Ask AI</Text>
        <View style={styles.headerSpacer} />
      </View>

      {contextLabel ? (
        <View style={styles.contextBanner}>
          <Ionicons name="document-text-outline" size={14} color={colors.accentGreen} />
          <Text style={styles.contextText}>{contextLabel}</Text>
        </View>
      ) : null}

      <Text style={styles.disclaimer}>{STATIC_DISCLAIMER}</Text>

      <ScrollView
        ref={scrollViewRef}
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="interactive"
        showsVerticalScrollIndicator={false}
        scrollEventThrottle={16}
        onContentSizeChange={() => scrollToBottom(true)}
        onLayout={() => scrollToBottom(false)}
      >
        {messages.length === 0 && (
          <View style={styles.emptyState}>
            <View style={styles.emptyIconWrap}>
              <Ionicons name="hardware-chip-outline" size={28} color={colors.accentGreen} />
            </View>
            <Text style={styles.emptyTitle}>Ask me anything</Text>
            <Text style={styles.emptySubtitle}>
              I have access to SEC filings, earnings transcripts, and insider activity.
              I also use my full knowledge of finance and markets.
            </Text>
            <SuggestedQuestions
              contextType={resolvedContextType}
              onSelect={handleSuggestedQuestion}
            />
          </View>
        )}

        {messages.map((message, index) => (
          <View
            key={message.id}
            style={[
              styles.messageRow,
              message.role === 'user' ? styles.messageRowUser : styles.messageRowAi,
              index === messages.length - 1 && styles.messageRowLast,
            ]}
          >
            {message.role === 'assistant' && (
              <View style={styles.assistantAvatar}>
                <Ionicons name="hardware-chip-outline" size={16} color={colors.accentGreen} />
              </View>
            )}
            <View
              style={[
                styles.messageBubble,
                message.role === 'user' && styles.userBubble,
              ]}
            >
              {message.role === 'assistant' ? (
                message.content.length > 0 ? (
                  <ChatAssistantMessage
                    text={message.content}
                    onOpenFiling={openFiling}
                  />
                ) : null
              ) : (
                <Text style={styles.userText}>{message.content}</Text>
              )}
            </View>
          </View>
        ))}

        {showTyping && (
          <View style={styles.typingRow}>
            <View style={styles.assistantAvatar}>
              <Ionicons name="hardware-chip-outline" size={16} color={colors.accentGreen} />
            </View>
            <View style={styles.typingDots}>
              <TypingDot delay={0} />
              <TypingDot delay={150} />
              <TypingDot delay={300} />
            </View>
          </View>
        )}
      </ScrollView>

      <Animated.View
        style={[
          styles.inputBar,
          {
            paddingBottom: Math.max(insets.bottom, 10),
            marginBottom: keyboardHeight,
          },
        ]}
      >
        <TextInput
          ref={inputRef}
          style={[styles.input, isFocused && styles.inputFocused]}
          placeholder="Ask about this company..."
          placeholderTextColor={colors.textTertiary}
          value={inputText}
          onChangeText={setInputText}
          multiline
          editable={!isLoading}
          onFocus={() => {
            setIsFocused(true);
            setTimeout(() => scrollToBottom(true), 300);
          }}
          onBlur={() => setIsFocused(false)}
          returnKeyType="done"
          blurOnSubmit={false}
          enablesReturnKeyAutomatically={false}
          onSubmitEditing={() => {
            if (inputText.trim() && !isLoading) trySend();
          }}
        />
        <TouchableOpacity
          onPress={() => {
            Keyboard.dismiss();
            trySend();
          }}
          disabled={!canSend}
          activeOpacity={0.75}
          style={[styles.sendBtn, canSend && styles.sendBtnActive]}
        >
          <Ionicons
            name="arrow-up"
            size={20}
            color={canSend ? colors.background : colors.textTertiary}
          />
        </TouchableOpacity>
      </Animated.View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  headerBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.inputBackground,
    borderRadius: 20,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: colors.border,
  },
  headerBtnModal: {
    borderColor: colors.accentGreen,
  },
  headerBtnText: {
    color: colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
    marginLeft: 4,
  },
  headerBtnTextModal: {
    color: colors.accentGreen,
  },
  headerTitle: {
    flex: 1,
    textAlign: 'center',
    color: colors.textPrimary,
    fontSize: 17,
    fontWeight: '600',
  },
  headerSpacer: {
    width: 70,
  },
  contextBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    backgroundColor: '#0D1F14',
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  contextText: {
    color: colors.textSecondary,
    fontSize: 12,
    marginLeft: 6,
    flex: 1,
  },
  disclaimer: {
    fontSize: 11,
    color: colors.textTertiary,
    paddingHorizontal: spacing.md,
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: 24,
    flexGrow: 1,
  },
  emptyState: {
    flex: 1,
  },
  emptyIconWrap: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#0D2B1A',
    alignItems: 'center',
    justifyContent: 'center',
    alignSelf: 'center',
    marginTop: 40,
    marginBottom: spacing.base,
  },
  emptyTitle: {
    color: colors.textPrimary,
    fontSize: 17,
    fontWeight: '600',
    textAlign: 'center',
    marginBottom: 8,
  },
  emptySubtitle: {
    color: colors.textSecondary,
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
    paddingHorizontal: 24,
    marginBottom: spacing.lg,
  },
  messageRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    marginBottom: spacing.base,
  },
  messageRowUser: {
    flexDirection: 'row-reverse',
  },
  messageRowAi: {},
  messageRowLast: {
    marginBottom: 8,
  },
  assistantAvatar: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: '#0D2B1A',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
    marginTop: 2,
  },
  messageBubble: {
    maxWidth: '82%',
    flex: 1,
  },
  userBubble: {
    backgroundColor: '#0D2B1A',
    borderRadius: 18,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: '#1A3A2A',
    maxWidth: '82%',
    flex: 0,
  },
  userText: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 22,
  },
  typingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 8,
  },
  typingDots: {
    flexDirection: 'row',
    gap: 4,
    alignItems: 'center',
  },
  inputBar: {
    paddingHorizontal: spacing.md,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 10,
  },
  input: {
    flex: 1,
    backgroundColor: colors.inputBackground,
    borderRadius: 22,
    paddingHorizontal: spacing.md,
    paddingVertical: 11,
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 20,
    maxHeight: 100,
    borderWidth: 1,
    borderColor: '#2A2A3A',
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
    flexShrink: 0,
  },
  sendBtnActive: {
    backgroundColor: colors.accentGreen,
  },
});
