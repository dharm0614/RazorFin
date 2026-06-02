import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, typography } from '../constants/theme';
import {
  UNREAD_BADGE_COLOR,
  filingActivityDotColor,
  filingActivityLabel,
  filingActivityStatus,
  formatFilingSubtext,
  type FilingActivityStatus,
} from '../utils/filingActivity';

export interface FilingActivityProps {
  lastFilingDate: string | null | undefined;
  lastFilingType?: string | null;
  materialChangesDetected: boolean;
  unreadChanges?: boolean;
  buildStatus?: string | null;
  dataStatus?: string | null;
  onPressFiling?: () => void;
  onPressChanges?: () => void;
  align?: 'left' | 'right';
}

function ActivityDot({
  status,
  showUnreadBadge,
  compact = false,
}: {
  status: FilingActivityStatus;
  showUnreadBadge: boolean;
  compact?: boolean;
}) {
  const dotColor = filingActivityDotColor(status);
  return (
    <View style={[styles.dotWrap, compact && styles.dotWrapCompact]}>
      <View
        style={[
          styles.dot,
          { backgroundColor: dotColor },
          status === 'unavailable' && styles.dotUnavailable,
        ]}
      />
      {showUnreadBadge ? <View style={styles.unreadBadge} /> : null}
    </View>
  );
}

export function FilingActivityIndicator({
  lastFilingDate,
  lastFilingType,
  materialChangesDetected,
  unreadChanges = false,
  buildStatus,
  dataStatus,
  onPressFiling,
  onPressChanges,
  align = 'right',
}: FilingActivityProps) {
  const status = filingActivityStatus(
    lastFilingDate,
    buildStatus,
    materialChangesDetected,
    dataStatus
  );
  const label = filingActivityLabel(status);
  const subtext =
    status === 'loading' ? '' : formatFilingSubtext(lastFilingType, lastFilingDate);
  const showUnread = status === 'changes' && unreadChanges;
  const isLeft = align === 'left';

  const tappable =
    (status === 'changes' && onPressChanges != null) ||
    (status === 'no_changes' && onPressFiling != null);

  const onPress =
    status === 'changes' ? onPressChanges : status === 'no_changes' ? onPressFiling : undefined;

  const content = (
    <View style={[styles.wrap, isLeft && styles.wrapLeft]}>
      <ActivityDot
        status={status}
        showUnreadBadge={showUnread}
        compact={isLeft}
      />
      <View style={[styles.textCol, isLeft && styles.textColLeft]}>
        <Text style={[styles.label, isLeft && styles.labelLeft]} numberOfLines={3}>
          {label}
        </Text>
        {subtext ? (
          <Text style={[styles.subtext, isLeft && styles.subtextLeft]} numberOfLines={2}>
            {subtext}
          </Text>
        ) : null}
      </View>
    </View>
  );

  if (tappable && onPress) {
    return (
      <Pressable
        onPress={onPress}
        style={[isLeft ? styles.pressableLeft : styles.pressable]}
        hitSlop={8}
      >
        {content}
      </Pressable>
    );
  }

  return <View style={isLeft ? styles.slotLeft : styles.slot}>{content}</View>;
}

const styles = StyleSheet.create({
  slot: {
    width: 100,
    alignItems: 'flex-end',
  },
  slotLeft: {
    alignItems: 'flex-start',
    width: '100%',
  },
  pressable: {
    width: 100,
    alignItems: 'flex-end',
  },
  pressableLeft: {
    alignItems: 'flex-start',
    width: '100%',
  },
  wrap: {
    alignItems: 'flex-end',
    maxWidth: 100,
  },
  wrapLeft: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    maxWidth: '100%',
  },
  dotWrap: {
    position: 'relative',
    marginBottom: 6,
  },
  dotWrapCompact: {
    marginBottom: 0,
    marginRight: 10,
    marginTop: 4,
  },
  dot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  dotUnavailable: {
    opacity: 0.45,
    borderWidth: 1,
    borderColor: colors.textTertiary,
  },
  unreadBadge: {
    position: 'absolute',
    top: -3,
    right: -3,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: UNREAD_BADGE_COLOR,
    borderWidth: 1.5,
    borderColor: colors.cardBackground,
  },
  textCol: {
    alignItems: 'flex-end',
  },
  textColLeft: {
    alignItems: 'flex-start',
    flex: 1,
  },
  label: {
    ...typography.caption,
    fontSize: 11,
    fontWeight: '600',
    color: colors.textPrimary,
    textAlign: 'right',
  },
  labelLeft: {
    fontSize: 15,
    textAlign: 'left',
  },
  subtext: {
    ...typography.micro,
    fontSize: 10,
    color: colors.textTertiary,
    marginTop: 2,
    textAlign: 'right',
  },
  subtextLeft: {
    fontSize: 13,
    textAlign: 'left',
  },
});
