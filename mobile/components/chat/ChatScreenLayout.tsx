import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Keyboard,
  NativeScrollEvent,
  NativeSyntheticEvent,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { KeyboardStickyView } from 'react-native-keyboard-controller';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';

import { AIMessage } from './AIMessage';
import { AILoadingMessage } from './AILoadingMessage';
import { ChatEmptyState } from './ChatEmptyState';
import { UserMessage } from './UserMessage';
import type { Receipt } from '../../api/types';
import { DARK_PLACEHOLDER } from '../../constants/textInput';
import { colors, spacing } from '../../constants/theme';
import type { ChatContextType } from '../../navigation/chatParams';

export interface ChatLayoutMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  receipts?: Receipt[];
}

export type ChatScreenLayoutProps = {
  title?: string;
  contextLabel?: string | null;
  contextType: ChatContextType;
  isModal?: boolean;
  onBack: () => void;
  messages: ChatLayoutMessage[];
  inputText: string;
  onChangeInput: (text: string) => void;
  isFocused: boolean;
  onFocusInput: () => void;
  onBlurInput: () => void;
  isLoading: boolean;
  showTyping: boolean;
  streamingMessageId?: string | null;
  canSend: boolean;
  onSend: () => void;
  onSuggestedQuestion: (question: string) => void;
  onOpenFiling: (
    filingId: string,
    sectionName: string,
    receipts?: Receipt[],
    nearbyText?: string
  ) => void;
  inputRef?: React.RefObject<TextInput | null>;
  autoFocus?: boolean;
  suggestedQuestions?: string[];
};

const STATIC_DISCLAIMER =
  'RazorFin provides information from public SEC filings. Not investment advice.';

export function ChatScreenLayout({
  title = 'Ask AI',
  contextLabel,
  contextType,
  isModal = false,
  onBack,
  messages,
  inputText,
  onChangeInput,
  isFocused,
  onFocusInput,
  onBlurInput,
  isLoading,
  showTyping,
  streamingMessageId = null,
  canSend,
  onSend,
  onSuggestedQuestion,
  onOpenFiling,
  inputRef: externalInputRef,
  autoFocus,
  suggestedQuestions,
}: ChatScreenLayoutProps) {
  const insets = useSafeAreaInsets();
  const scrollViewRef = useRef<ScrollView>(null);
  const internalInputRef = useRef<TextInput>(null);
  const inputRef = externalInputRef ?? internalInputRef;
  /** When false, user scrolled up — do not auto-scroll during streaming. */
  const stickToBottom = useRef(true);
  const lastMessageCount = useRef(0);
  const [showJumpToBottom, setShowJumpToBottom] = useState(false);

  const distanceFromBottom = useCallback((event: NativeSyntheticEvent<NativeScrollEvent>) => {
    const { layoutMeasurement, contentOffset, contentSize } = event.nativeEvent;
    return contentSize.height - layoutMeasurement.height - contentOffset.y;
  }, []);

  const handleScroll = useCallback(
    (event: NativeSyntheticEvent<NativeScrollEvent>) => {
      const gap = distanceFromBottom(event);
      if (gap < 64) {
        stickToBottom.current = true;
        setShowJumpToBottom(false);
      } else if (gap > 96) {
        stickToBottom.current = false;
        setShowJumpToBottom(true);
      } else {
        setShowJumpToBottom(gap > 64);
      }
    },
    [distanceFromBottom]
  );

  const handleScrollBeginDrag = useCallback(
    (event: NativeSyntheticEvent<NativeScrollEvent>) => {
      if (distanceFromBottom(event) > 48) {
        stickToBottom.current = false;
        setShowJumpToBottom(true);
      }
    },
    [distanceFromBottom]
  );

  const scrollToBottomIfNeeded = useCallback((animated = false) => {
    if (!stickToBottom.current) return;
    scrollViewRef.current?.scrollToEnd({ animated });
  }, []);

  const jumpToBottom = useCallback(() => {
    stickToBottom.current = true;
    setShowJumpToBottom(false);
    scrollViewRef.current?.scrollToEnd({ animated: true });
  }, []);

  useEffect(() => {
    const count = messages.length;
    const grew = count > lastMessageCount.current;
    lastMessageCount.current = count;

    if (!grew) return;

    const last = messages[count - 1];
    if (last?.role === 'user') {
      stickToBottom.current = true;
      setShowJumpToBottom(false);
      requestAnimationFrame(() => {
        scrollViewRef.current?.scrollToEnd({ animated: true });
      });
    }
  }, [messages]);

  const handleSendPress = useCallback(() => {
    Keyboard.dismiss();
    onSend();
  }, [onSend]);

  const inputPlaceholder =
    contextType === 'portfolio'
      ? 'Ask about your portfolio...'
      : contextType === 'watchlist'
        ? 'Ask about your watchlist...'
        : contextType === 'compare' || contextType === 'comparison'
          ? 'Ask about this comparison...'
          : contextType === 'pre_earnings_brief'
            ? 'Ask about this earnings brief...'
            : 'Ask about this company...';

  const hasSendText = inputText.trim().length > 0;

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <View style={styles.flex}>
        <View style={styles.header}>
          <TouchableOpacity
            onPress={onBack}
            activeOpacity={0.75}
            style={[styles.headerBtn, isModal && styles.headerBtnModal]}
          >
            <Ionicons
              name={isModal ? 'close' : 'chevron-back'}
              size={16}
              color={isModal ? colors.accentGreen : colors.textPrimary}
            />
            <Text style={[styles.headerBtnText, isModal && styles.headerBtnTextModal]}>
              {isModal ? 'Close' : 'Back'}
            </Text>
          </TouchableOpacity>
          <Text style={styles.headerTitle}>{title}</Text>
          <View style={styles.headerSpacer} />
        </View>

        {contextLabel ? (
          <View style={styles.contextBanner}>
            <Ionicons name="document-text-outline" size={14} color={colors.accentGreen} />
            <Text style={styles.contextText}>{contextLabel}</Text>
          </View>
        ) : null}

        <Text style={styles.disclaimer} selectable>
          {STATIC_DISCLAIMER}
        </Text>

        <View style={styles.chatBody}>
          <ScrollView
            ref={scrollViewRef}
            style={styles.scroll}
            contentContainerStyle={styles.scrollContent}
            keyboardShouldPersistTaps="handled"
            keyboardDismissMode="interactive"
            showsVerticalScrollIndicator={false}
            onScroll={handleScroll}
            onScrollBeginDrag={handleScrollBeginDrag}
            scrollEventThrottle={16}
            onContentSizeChange={() => scrollToBottomIfNeeded(false)}
          >
            {messages.length === 0 && (
              <ChatEmptyState
                contextType={contextType}
                onSelect={onSuggestedQuestion}
                suggestedQuestions={suggestedQuestions}
              />
            )}

            {messages.map((message) => {
              if (message.role === 'user') {
                return <UserMessage key={message.id} content={message.content} />;
              }

              const isStreaming = streamingMessageId === message.id;
              const content = message.content ?? '';

              if (!content.trim() && !isStreaming) {
                return null;
              }

              return (
                <AIMessage
                  key={message.id}
                  content={content}
                  isStreaming={isStreaming}
                  onCitationPress={(id, section, nearby) =>
                    onOpenFiling(id, section, message.receipts, nearby)
                  }
                />
              );
            })}

            {showTyping && <AILoadingMessage />}
          </ScrollView>

          {showJumpToBottom && messages.length > 0 ? (
            <TouchableOpacity
              style={styles.jumpToBottom}
              onPress={jumpToBottom}
              activeOpacity={0.85}
              accessibilityLabel="Scroll to bottom"
              accessibilityRole="button"
            >
              <Ionicons name="chevron-down" size={22} color={colors.accentGreen} />
            </TouchableOpacity>
          ) : null}
        </View>

        <KeyboardStickyView offset={{ closed: 0, opened: 0 }}>
          <View
            style={[
              styles.inputBar,
              { paddingBottom: Math.max(insets.bottom, Platform.OS === 'ios' ? 8 : 12) },
            ]}
          >
            <View style={[styles.inputWrap, isFocused && styles.inputWrapFocused]}>
              <TextInput
                ref={inputRef}
                style={styles.input}
                placeholder={inputPlaceholder}
                placeholderTextColor={DARK_PLACEHOLDER}
                value={inputText}
                onChangeText={onChangeInput}
                multiline
                editable={!isLoading}
                autoFocus={autoFocus}
                onFocus={onFocusInput}
                onBlur={onBlurInput}
                returnKeyType="default"
                blurOnSubmit={false}
              />
            </View>

            <TouchableOpacity
              onPress={handleSendPress}
              disabled={!hasSendText || isLoading}
              activeOpacity={0.75}
              style={[
                styles.sendBtn,
                hasSendText && !isLoading && styles.sendBtnActive,
              ]}
            >
              <Ionicons
                name="arrow-up"
                size={20}
                color={hasSendText && !isLoading ? colors.background : '#4B5563'}
              />
            </TouchableOpacity>
          </View>
        </KeyboardStickyView>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  flex: { flex: 1 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    minHeight: 56,
  },
  headerBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.inputBackground,
    borderRadius: 20,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: colors.border,
    height: 36,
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
  chatBody: {
    flex: 1,
    position: 'relative',
  },
  scroll: { flex: 1 },
  jumpToBottom: {
    position: 'absolute',
    alignSelf: 'center',
    bottom: spacing.md,
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: 'transparent',
    borderWidth: 1,
    borderColor: 'rgba(0, 184, 92, 0.35)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  scrollContent: {
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: 24,
  },
  inputBar: {
    paddingHorizontal: 16,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 10,
  },
  inputWrap: {
    flex: 1,
    backgroundColor: colors.inputBackground,
    borderRadius: 24,
    borderWidth: 1,
    borderColor: '#2A2A3A',
    paddingHorizontal: 16,
    paddingVertical: 10,
    minHeight: 44,
    justifyContent: 'center',
  },
  inputWrapFocused: {
    borderColor: colors.accentGreen,
  },
  input: {
    flex: 1,
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 22,
    maxHeight: 120,
    paddingTop: 0,
    paddingBottom: 0,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.inputBackground,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: '#2A2A3A',
    flexShrink: 0,
  },
  sendBtnActive: {
    backgroundColor: colors.accentGreen,
    borderColor: colors.accentGreen,
  },
});
