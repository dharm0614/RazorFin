import React, { useCallback, useEffect, useRef } from 'react';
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
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';

import { AIMessage } from './AIMessage';
import { AILoadingMessage } from './AILoadingMessage';
import { ChatEmptyState } from './ChatEmptyState';
import { UserMessage } from './UserMessage';
import { DARK_PLACEHOLDER } from '../../constants/textInput';
import { colors, spacing } from '../../constants/theme';
import type { ChatContextType } from '../../navigation/chatParams';

export interface ChatLayoutMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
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
  onOpenFiling: (filingId: string, sectionName: string) => void;
  inputRef?: React.RefObject<TextInput | null>;
  autoFocus?: boolean;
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
}: ChatScreenLayoutProps) {
  const insets = useSafeAreaInsets();
  const scrollViewRef = useRef<ScrollView>(null);
  const internalInputRef = useRef<TextInput>(null);
  const inputRef = externalInputRef ?? internalInputRef;
  const isNearBottom = useRef(true);

  const handleScroll = useCallback((event: NativeSyntheticEvent<NativeScrollEvent>) => {
    const { layoutMeasurement, contentOffset, contentSize } = event.nativeEvent;
    isNearBottom.current =
      layoutMeasurement.height + contentOffset.y >= contentSize.height - 80;
  }, []);

  const scrollToBottomIfNeeded = useCallback((animated = true) => {
    if (isNearBottom.current) {
      scrollViewRef.current?.scrollToEnd({ animated });
    }
  }, []);

  useEffect(() => {
    if (streamingMessageId) {
      scrollToBottomIfNeeded(false);
    }
  }, [messages, streamingMessageId, scrollToBottomIfNeeded]);

  const handleSendPress = useCallback(() => {
    Keyboard.dismiss();
    onSend();
  }, [onSend]);

  const inputPlaceholder =
    contextType === 'portfolio'
      ? 'Ask about your portfolio...'
      : contextType === 'pre_earnings_brief'
        ? 'Ask about this earnings brief...'
        : 'Ask about this company...';

  const hasSendText = inputText.trim().length > 0;

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <KeyboardAvoidingView style={styles.flex} behavior="padding" keyboardVerticalOffset={0}>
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

        <Text style={styles.disclaimer}>{STATIC_DISCLAIMER}</Text>

        <ScrollView
          ref={scrollViewRef}
          style={styles.scroll}
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="interactive"
          showsVerticalScrollIndicator={false}
          onScroll={handleScroll}
          scrollEventThrottle={16}
          onContentSizeChange={() => scrollToBottomIfNeeded(false)}
        >
          {messages.length === 0 && (
            <ChatEmptyState contextType={contextType} onSelect={onSuggestedQuestion} />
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
                onCitationPress={onOpenFiling}
              />
            );
          })}

          {showTyping && <AILoadingMessage />}
        </ScrollView>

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
      </KeyboardAvoidingView>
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
  scroll: { flex: 1 },
  scrollContent: {
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: 24,
    flexGrow: 1,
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
