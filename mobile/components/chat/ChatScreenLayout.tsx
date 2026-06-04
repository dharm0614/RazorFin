import React, { useCallback, useRef } from 'react';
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
import { SafeAreaView } from 'react-native-safe-area-context';

import { ChatAssistantMessage } from '../ChatAssistantMessage';
import { SuggestedQuestions } from '../SuggestedQuestions';
import { TypingDot } from '../TypingDot';
import { DARK_PLACEHOLDER, DARK_TEXT_INPUT } from '../../constants/textInput';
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
  canSend,
  onSend,
  onSuggestedQuestion,
  onOpenFiling,
  inputRef: externalInputRef,
  autoFocus,
}: ChatScreenLayoutProps) {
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

  const handleSendPress = useCallback(() => {
    Keyboard.dismiss();
    onSend();
  }, [onSend]);

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom']}>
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
          onContentSizeChange={() => scrollToBottomIfNeeded(true)}
        >
          {messages.length === 0 && (
            <View style={styles.emptyState}>
              <View style={styles.emptyIconWrap}>
                <Ionicons name="hardware-chip-outline" size={28} color={colors.accentGreen} />
              </View>
              <Text style={styles.emptyTitle}>Ask me anything</Text>
              <Text style={styles.emptySubtitle}>
                I combine SEC filing data with comprehensive financial knowledge to give you
                the best possible answers.
              </Text>
              <SuggestedQuestions contextType={contextType} onSelect={onSuggestedQuestion} />
            </View>
          )}

          {messages.map((message, index) => {
            const content = message?.content ?? '';
            if (!content.trim() && message.role === 'assistant') {
              return null;
            }
            return (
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
                <View style={[styles.messageBubble, message.role === 'user' && styles.userBubble]}>
                  {message.role === 'assistant' ? (
                    <ChatAssistantMessage text={content} onOpenFiling={onOpenFiling} />
                  ) : (
                    <Text style={styles.userText}>{content}</Text>
                  )}
                </View>
              </View>
            );
          })}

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

        <View style={styles.inputBar}>
          <TextInput
            ref={inputRef}
            style={[styles.input, isFocused && styles.inputFocused]}
            placeholder={
              contextType === 'portfolio'
                ? 'Ask about your portfolio...'
                : 'Ask about this company...'
            }
            placeholderTextColor={DARK_PLACEHOLDER}
            value={inputText}
            onChangeText={onChangeInput}
            multiline={false}
            editable
            autoFocus={autoFocus}
            onFocus={onFocusInput}
            onBlur={onBlurInput}
            returnKeyType="send"
            blurOnSubmit
            enablesReturnKeyAutomatically={false}
            onSubmitEditing={handleSendPress}
          />
          <TouchableOpacity
            onPress={handleSendPress}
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
  emptyState: { flex: 1 },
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
  messageRowUser: { flexDirection: 'row-reverse' },
  messageRowAi: {},
  messageRowLast: { marginBottom: 8 },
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
  messageBubble: { maxWidth: '82%', flex: 1 },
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
    paddingBottom: Platform.OS === 'ios' ? 8 : 16,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  input: {
    flex: 1,
    borderRadius: 22,
    paddingHorizontal: spacing.md,
    paddingVertical: 11,
    fontSize: 15,
    borderWidth: 1,
    borderColor: '#2A2A3A',
    ...DARK_TEXT_INPUT,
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
