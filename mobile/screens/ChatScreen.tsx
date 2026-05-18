import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Modal,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { chat } from '../api/client';
import type { Receipt } from '../api/types';
import { HighlightedText } from '../components/HighlightedText';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';
import type { HomeStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<HomeStackParamList, 'Chat'>;

interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  receipts?: Receipt[];
}

export function ChatScreen({ route }: Props) {
  const { ticker, initialQuestion, autoFocus } = route.params;
  const { userProfile, user } = useAuth();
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

  const credits =
    userProfile?.plan_type === 'platinum'
      ? 'Unlimited'
      : String(userProfile?.credits_remaining ?? user?.credits_remaining ?? 0);

  const send = async () => {
    const q = input.trim();
    if (!q || loading) return;
    setInput('');
    const userMsg: Message = { id: Date.now().toString(), role: 'user', text: q };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);
    try {
      const res = await chat.query(q, ticker);
      setMessages((m) => [
        ...m,
        {
          id: `${Date.now()}-ai`,
          role: 'assistant',
          text: res.answer,
          receipts: res.receipts,
        },
      ]);
    } catch (e: unknown) {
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
                style={styles.cite}
                onPress={() => receipt && setSelectedReceipt(receipt)}
              >
                [source]
              </Text>
            );
          }
          return <Text key={i}>{part}</Text>;
        })}
      </Text>
    );
  };

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>{ticker}</Text>
        <Text style={styles.headerSub}>Credits: {credits}</Text>
      </View>
      <FlatList
        data={messages}
        keyExtractor={(item) => item.id}
        contentContainerStyle={{ padding: 12 }}
        renderItem={({ item }) => (
          <View
            style={[
              styles.bubble,
              item.role === 'user' ? styles.userBubble : styles.aiBubble,
            ]}
          >
            {item.role === 'user' ? (
              <Text style={styles.userText}>{item.text}</Text>
            ) : (
              renderCitation(item.text, item.receipts)
            )}
          </View>
        )}
        ListFooterComponent={
          loading ? (
            <View style={styles.typing}>
              <ActivityIndicator color={COLORS.primary} />
              <Text style={styles.typingText}>Analyzing filings…</Text>
            </View>
          ) : null
        }
      />
      <View style={styles.inputRow}>
        <TextInput
          ref={inputRef}
          style={styles.input}
          value={input}
          onChangeText={setInput}
          placeholder="Ask about this company…"
          multiline
        />
        <TouchableOpacity style={styles.sendBtn} onPress={send} disabled={loading}>
          <Text style={styles.sendText}>Send</Text>
        </TouchableOpacity>
      </View>
      <Modal visible={selectedReceipt != null} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modal}>
            <Text style={styles.modalTitle}>{selectedReceipt?.section_name}</Text>
            <Text style={styles.modalMeta}>Page {selectedReceipt?.page_number}</Text>
            {selectedReceipt && (
              <HighlightedText
                text={selectedReceipt.chunk_raw_text}
                highlightStart={(() => {
                  const s = selectedReceipt.sentence_text;
                  const idx = s
                    ? selectedReceipt.chunk_raw_text.indexOf(s)
                    : -1;
                  return idx >= 0 ? idx : selectedReceipt.sentence_char_start;
                })()}
                highlightEnd={(() => {
                  const s = selectedReceipt.sentence_text;
                  const idx = s
                    ? selectedReceipt.chunk_raw_text.indexOf(s)
                    : -1;
                  return idx >= 0
                    ? idx + s.length
                    : selectedReceipt.sentence_char_end;
                })()}
                style={styles.modalBody}
              />
            )}
            <TouchableOpacity onPress={() => setSelectedReceipt(null)}>
              <Text style={styles.close}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100 },
  header: { backgroundColor: COLORS.primary, padding: 14 },
  headerTitle: { color: COLORS.white, fontSize: 18, fontWeight: '700' },
  headerSub: { color: COLORS.textMuted, fontSize: 12, marginTop: 2 },
  bubble: { maxWidth: '85%', padding: 12, borderRadius: 14, marginBottom: 8 },
  userBubble: { alignSelf: 'flex-end', backgroundColor: COLORS.primary },
  aiBubble: { alignSelf: 'flex-start', backgroundColor: COLORS.white },
  userText: { color: COLORS.white, fontSize: 15 },
  aiText: { color: COLORS.text, fontSize: 15, lineHeight: 22 },
  cite: { color: COLORS.primary, fontWeight: '700', textDecorationLine: 'underline' },
  typing: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 8 },
  typingText: { color: COLORS.gray600 },
  inputRow: { flexDirection: 'row', padding: 10, backgroundColor: COLORS.white, alignItems: 'flex-end', gap: 8 },
  input: { flex: 1, borderWidth: 1, borderColor: COLORS.gray200, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 10, maxHeight: 100 },
  sendBtn: { backgroundColor: COLORS.primary, paddingHorizontal: 16, paddingVertical: 12, borderRadius: 20 },
  sendText: { color: COLORS.white, fontWeight: '700' },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  modal: { backgroundColor: COLORS.white, padding: 20, borderTopLeftRadius: 16, borderTopRightRadius: 16, maxHeight: '70%' },
  modalTitle: { fontSize: 18, fontWeight: '700' },
  modalMeta: { color: COLORS.gray600, marginBottom: 12 },
  modalBody: { fontSize: 14, lineHeight: 22 },
  close: { color: COLORS.primary, textAlign: 'center', marginTop: 16, fontWeight: '600' },
});
