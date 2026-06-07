import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors } from '../../constants/theme';

type Props = {
  content: string;
};

export function UserMessage({ content }: Props) {
  if (!content.trim()) return null;

  return (
    <View style={styles.row}>
      <View style={styles.bubble}>
        <Text style={styles.text} selectable>
          {content}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    marginBottom: 20,
    paddingLeft: 48,
  },
  bubble: {
    backgroundColor: '#0D2B1A',
    borderRadius: 18,
    borderBottomRightRadius: 4,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: '#1A3A2A',
    maxWidth: '100%',
  },
  text: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 22,
  },
});
