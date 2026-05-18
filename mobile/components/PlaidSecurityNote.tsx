import React from 'react';
import { StyleSheet, Text } from 'react-native';

import { COLORS } from '../config';

export function PlaidSecurityNote() {
  return (
    <Text style={styles.note}>
      We use Plaid to securely connect your account. RazorFin never sees your brokerage
      username or password. Your credentials go directly to Plaid, which is trusted by
      millions of Americans and used by apps like Venmo and Robinhood.
    </Text>
  );
}

const styles = StyleSheet.create({
  note: {
    fontSize: 11,
    lineHeight: 16,
    color: '#9ca3af',
    textAlign: 'center',
    marginTop: 20,
    paddingHorizontal: 8,
  },
});
