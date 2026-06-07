import React from 'react';
import { Text } from 'react-native';

/** Markdown render rules so assistant answers support native copy/paste selection. */
export const selectableMarkdownRules = {
  text: (
    node: { key: string; content: string },
    _c: unknown,
    _p: unknown,
    styles: Record<string, object>,
    inheritedStyles = {}
  ) => (
    <Text key={node.key} selectable style={[inheritedStyles, styles.text]}>
      {node.content}
    </Text>
  ),
  textgroup: (
    node: { key: string },
    children: React.ReactNode,
    _p: unknown,
    styles: Record<string, object>
  ) => (
    <Text key={node.key} selectable style={styles.textgroup}>
      {children}
    </Text>
  ),
  code_inline: (
    node: { key: string; content: string },
    _c: unknown,
    _p: unknown,
    styles: Record<string, object>,
    inheritedStyles = {}
  ) => (
    <Text key={node.key} selectable style={[inheritedStyles, styles.code_inline]}>
      {node.content}
    </Text>
  ),
  code_block: (
    node: { key: string; content: string },
    _c: unknown,
    _p: unknown,
    styles: Record<string, object>,
    inheritedStyles = {}
  ) => (
    <Text key={node.key} selectable style={[inheritedStyles, styles.code_block]}>
      {node.content}
    </Text>
  ),
  fence: (
    node: { key: string; content: string },
    _c: unknown,
    _p: unknown,
    styles: Record<string, object>
  ) => (
    <Text key={node.key} selectable style={styles.fence}>
      {node.content}
    </Text>
  ),
  th: (
    node: { key: string },
    children: React.ReactNode,
    _p: unknown,
    styles: Record<string, object>
  ) => (
    <Text key={node.key} selectable style={styles.th}>
      {children}
    </Text>
  ),
  td: (
    node: { key: string },
    children: React.ReactNode,
    _p: unknown,
    styles: Record<string, object>
  ) => (
    <Text key={node.key} selectable style={styles.td}>
      {children}
    </Text>
  ),
};
