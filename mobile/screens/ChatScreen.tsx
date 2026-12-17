import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ActivityIndicator, Keyboard, TextInput, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { chat } from '../api/client';
import type { Receipt } from '../api/types';
import { ChatScreenLayout, type ChatLayoutMessage } from '../components/chat/ChatScreenLayout';
import { useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
import type { ChatContextType } from '../navigation/chatParams';
import type {
  WatchlistStackParamList,
  ChatStackParamList,
  HomeStackParamList,
  RootStackParamList,
  SearchStackParamList,
} from '../navigation/types';
import { hapticMedium } from '../utils/haptics';
import { createWordStreamReveal } from '../utils/streamingText';
import { openCitationSource, sentenceOffsetsForCitation } from '../utils/openCitation';
import { stripChatDisclaimer } from '../utils/stripChatDisclaimer';

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'Chat'>
  | NativeStackScreenProps<WatchlistStackParamList, 'Chat'>
  | NativeStackScreenProps<SearchStackParamList, 'Chat'>
  | NativeStackScreenProps<ChatStackParamList, 'Chat'>
  | NativeStackScreenProps<RootStackParamList, 'ContextChat'>;

interface Message extends ChatLayoutMessage {
  receipts?: Receipt[];
}

function contextLabelFor(
  ticker: string,
  contextType?: ChatContextType | null,
  filingLabel?: string
): string | null {
  if (filingLabel) return filingLabel;
  if (!contextType || contextType === 'general') return null;
  if (contextType === 'pre_earnings_brief') return `Asking about ${ticker} Pre-Earnings Brief`;
  if (contextType === 'company_profile') return `${ticker} Company Profile`;
  if (contextType === 'alert_detail') return `${ticker} Alert`;
  if (contextType === 'portfolio') return 'Your portfolio';
  if (contextType === 'watchlist') return 'Research watchlist';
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
    sessionId: routeSessionId,
    autoSend,
    suggestedQuestions,
  } = route.params;
  const { requireTrial } = useTrial();
  const inputRef = useRef<TextInput>(null);
  const sessionIdRef = useRef<string | undefined>(routeSessionId);
  const didAutoSendRef = useRef(false);

  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingSession, setLoadingSession] = useState(!!routeSessionId);
  const [conversationHistory, setConversationHistory] = useState<
    Array<{ role: string; content: string }>
  >([]);
  const [inputText, setInputText] = useState(initialQuestion ?? '');
  const [isFocused, setIsFocused] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [awaitingFirstToken, setAwaitingFirstToken] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);

  const isModal = presentationModal === true || route.name === 'ContextChat';
  const contextLabel = contextLabelFor(ticker, contextType ?? 'general', filingLabel);
  const resolvedContextType = (contextType ?? 'general') as ChatContextType;

  useLayoutEffect(() => {
    navigation.setOptions({ headerShown: false });
  }, [navigation]);

  useEffect(() => {
    if (autoFocus) {
      const t = setTimeout(() => inputRef.current?.focus(), 300);
      return () => clearTimeout(t);
    }
  }, [autoFocus]);

  useEffect(() => {
    sessionIdRef.current = routeSessionId;
  }, [routeSessionId]);

  useEffect(() => {
    if (!routeSessionId) {
      setLoadingSession(false);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const detail = await chat.getSession(routeSessionId);
        if (cancelled) return;
        sessionIdRef.current = detail.id;
        const restored: Message[] = detail.messages.map((m) => ({
          id: m.id,
          role: m.role as 'user' | 'assistant',
          content: m.content,
          receipts: m.receipts,
        }));
        setMessages(restored);
        setConversationHistory(
          detail.messages.map((m) => ({ role: m.role, content: m.content }))
        );
      } catch {
        if (!cancelled) {
          setMessages([]);
          setConversationHistory([]);
        }
      } finally {
        if (!cancelled) setLoadingSession(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [routeSessionId]);

  const openFiling = useCallback(
    (sourceId: string, sectionName: string, receipts?: Receipt[], nearbyText?: string) => {
      const offsets = sentenceOffsetsForCitation(receipts, sourceId, sectionName, nearbyText);
      void openCitationSource({
        sourceId,
        sectionName,
        ticker:
          ticker === 'PORTFOLIO' || ticker === 'WATCHLIST' || ticker === 'COMPARE'
            ? ''
            : ticker,
        stackNav: navigation as {
          navigate: (screen: string, params: object) => void;
          getState: () => { routeNames: string[] };
        },
        sentenceCharStart: offsets?.sentenceCharStart,
        sentenceCharEnd: offsets?.sentenceCharEnd,
      });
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
      setStreamingMessageId(assistantId);

      const reveal = createWordStreamReveal({
        wordDelayMs: 28,
        onUpdate: (text) => {
          const streamed = stripChatDisclaimer(text);
          if (streamed.trim()) {
            setAwaitingFirstToken(false);
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: streamed } : m
            )
          );
        },
      });

      let failed = false;
      try {
        await chat.send(
          {
            question: message,
            ticker,
            contextType: resolvedContextType,
            contextData: contextData ?? null,
            conversationHistory: historyForApi,
            filingId: filingId ?? null,
            sessionId: sessionIdRef.current ?? null,
          },
          {
            onText: (chunk) => {
              const piece = chunk ?? '';
              if (!piece) return;
              reveal.push(piece);
            },
            onDone: (meta) => {
              if (meta.session_id) {
                sessionIdRef.current = meta.session_id;
              }
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, receipts: meta.receipts } : m
                )
              );
            },
            onError: () => {},
          }
        );
      } catch {
        const partial = stripChatDisclaimer(reveal.getFullText().trim());
        if (!partial) {
          failed = true;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: 'Something went wrong. Please try again.' }
                : m
            )
          );
        }
      } finally {
        await reveal.flush();
        setIsLoading(false);
        setAwaitingFirstToken(false);
        setStreamingMessageId(null);
        if (!failed) {
          const finalAssistant = stripChatDisclaimer(reveal.getFullText().trim());
          if (finalAssistant) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: finalAssistant } : m
              )
            );
            setConversationHistory((prev) => [
              ...prev,
              { role: 'user', content: message },
              { role: 'assistant', content: finalAssistant },
            ]);
          }
        }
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
    ]
  );

  useEffect(() => {
    if (didAutoSendRef.current || !autoSend || !initialQuestion?.trim()) return;
    if (routeSessionId || loadingSession) return;
    if (
      !requireTrial(() => {
        didAutoSendRef.current = true;
        void handleSend(initialQuestion);
      })
    ) {
      return;
    }
  }, [
    autoSend,
    initialQuestion,
    routeSessionId,
    loadingSession,
    requireTrial,
    handleSend,
  ]);

  const trySend = useCallback(() => {
    const q = inputText.trim();
    if (!q) return;
    if (!requireTrial(() => void handleSend())) return;
  }, [inputText, requireTrial, handleSend]);

  const handleSuggestedQuestion = useCallback(
    (question: string) => {
      if (!requireTrial(() => void handleSend(question))) return;
    },
    [requireTrial, handleSend]
  );

  const canSend = inputText.trim().length > 0 && !loadingSession;
  const showTyping = isLoading && awaitingFirstToken;

  if (loadingSession) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator size="large" />
      </View>
    );
  }

  return (
    <ChatScreenLayout
      isModal={isModal}
      contextLabel={contextLabel}
      contextType={resolvedContextType}
      onBack={() => navigation.goBack()}
      messages={messages}
      inputText={inputText}
      onChangeInput={setInputText}
      isFocused={isFocused}
      onFocusInput={() => setIsFocused(true)}
      onBlurInput={() => setIsFocused(false)}
      isLoading={isLoading}
      showTyping={showTyping}
      streamingMessageId={streamingMessageId}
      canSend={canSend}
      onSend={trySend}
      onSuggestedQuestion={handleSuggestedQuestion}
      onOpenFiling={openFiling}
      inputRef={inputRef}
      autoFocus={autoFocus}
      suggestedQuestions={suggestedQuestions}
    />
  );
}
