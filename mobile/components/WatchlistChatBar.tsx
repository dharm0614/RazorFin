import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';
import { hapticMedium } from '../utils/haptics';

/** Total height of the fixed watchlist chat bar (border + padding + input row). */
export const WATCHLIST_CHAT_BAR_HEIGHT = 48 + spacing.md * 2 + 1;

interface Props {
  onPress: () => void;
  onSendPress?: () => void;
}

export function WatchlistChatBar({ onPress, onSendPress }: Props) {
  const onSend = onSendPress ?? onPress;

  return (
    <View style={styles.wrapper}>
      <PressableScale style={styles.bar} onPress={onPress} enableHaptic={false}>
        <Ionicons name="sparkles-outline" size={18} color={colors.textTertiary} />
        <Text style={styles.placeholder}>Ask AI about your watchlist</Text>
        <PressableScale
          style={styles.sendBtn}
          onPress={() => {
            void hapticMedium();
            onSend();
          }}
          scaleTo={0.95}
          enableHaptic={false}
        >
          <Ionicons name="arrow-up" size={18} color={colors.white} />
        </PressableScale>
      </PressableScale>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    paddingHorizontal: spacing.base,
    paddingTop: spacing.md,
    paddingBottom: spacing.md,
    backgroundColor: colors.background,
    borderTopWidth: 1,
    borderTopColor: colors.borderLight,
    ...shadows.subtle,
  },
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    height: 48,
    borderRadius: radius.xl,
    backgroundColor: colors.inputBackground,
    borderWidth: 1,
    borderColor: colors.border,
    paddingLeft: spacing.base,
    paddingRight: spacing.sm,
    gap: spacing.sm,
  },
  placeholder: {
    flex: 1,
    ...typography.body,
    color: colors.textTertiary,
  },
  sendBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
