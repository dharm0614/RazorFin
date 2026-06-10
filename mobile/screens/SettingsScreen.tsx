import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { auth, subscriptions, user as userApi } from '../api/client';
import {
  mergeNotificationPreferences,
  NOTIFICATION_SECTIONS,
  type NotificationPreferenceKey,
  type NotificationPreferences,
} from '../constants/notificationTypes';
import { PRIVACY_URL, TERMS_URL } from '../config';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { PressableScale } from '../components/ui/PressableScale';
import { IAP_RESPONSE_OK, initIAP, restorePurchases } from '../services/iap';
import { navigationRef } from '../navigation/navigationRef';

function Group({ children }: { children: React.ReactNode }) {
  return <View style={styles.group}>{children}</View>;
}

function ToggleRow({
  label,
  value,
  onChange,
  last,
}: {
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
  last?: boolean;
}) {
  return (
    <View style={[styles.toggleRow, !last && styles.rowBorder]}>
      <Text style={styles.rowLabel}>{label}</Text>
      <View style={styles.switchWrap}>
        <Switch
          value={value}
          onValueChange={onChange}
          trackColor={{ false: colors.border, true: colors.accentGreen }}
          ios_backgroundColor={colors.border}
        />
      </View>
    </View>
  );
}

function LinkRow({
  label,
  onPress,
  last,
}: {
  label: string;
  onPress: () => void;
  last?: boolean;
}) {
  return (
    <PressableScale
      style={[styles.linkRow, !last && styles.rowBorder]}
      onPress={onPress}
    >
      <Text style={styles.rowLabel}>{label}</Text>
      <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
    </PressableScale>
  );
}

export function SettingsScreen() {
  const { userProfile, logout, refreshUser } = useAuth();
  const [notificationPrefs, setNotificationPrefs] = useState<NotificationPreferences>(
    mergeNotificationPreferences()
  );
  const [restoring, setRestoring] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);

  useEffect(() => {
    let mounted = true;
    void userApi
      .getNotificationPreferences()
      .then((res) => {
        if (mounted) {
          setNotificationPrefs(mergeNotificationPreferences(res.preferences));
        }
      })
      .catch(() => {
        if (mounted) {
          setNotificationPrefs(mergeNotificationPreferences());
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const onTogglePreference = useCallback(
    (key: NotificationPreferenceKey, enabled: boolean) => {
      setNotificationPrefs((prev) => {
        const next = { ...prev, [key]: enabled };
        void userApi.updateNotificationPreferences({ [key]: enabled }).catch(() => {
          setNotificationPrefs(prev);
        });
        return next;
      });
    },
    []
  );

  const onSignOut = () => {
    Alert.alert('Sign out', 'Are you sure?', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign Out', style: 'destructive', onPress: () => logout() },
    ]);
  };

  const onCancelSub = () => {
    if (Platform.OS === 'ios') {
      Alert.alert(
        'Cancel subscription',
        'Manage or cancel your subscription in iPhone Settings → Apple ID → Subscriptions.',
        [
          { text: 'Not now', style: 'cancel' },
          {
            text: 'Open Settings',
            onPress: () => Linking.openURL('https://apps.apple.com/account/subscriptions'),
          },
        ]
      );
      return;
    }

    Alert.alert('Cancel subscription', 'Cancel at end of billing period?', [
      { text: 'No', style: 'cancel' },
      {
        text: 'Yes, cancel',
        style: 'destructive',
        onPress: async () => {
          try {
            await subscriptions.cancel();
            await refreshUser();
            Alert.alert('Cancelled', 'Subscription will end at period close');
          } catch {
            Alert.alert('Error', 'Could not cancel subscription');
          }
        },
      },
    ]);
  };

  const onRestorePurchases = async () => {
    if (Platform.OS !== 'ios') {
      Alert.alert('Restore', 'Restore purchases is available on iOS.');
      return;
    }

    setRestoring(true);
    try {
      await initIAP();
      const { responseCode, results } = await restorePurchases();
      if (responseCode !== IAP_RESPONSE_OK || !results?.length) {
        Alert.alert('Restore', 'No purchases to restore.');
        return;
      }

      let restored = false;
      for (const purchase of results) {
        const receipt = purchase.transactionReceipt;
        const productId = purchase.productId;
        if (!receipt || !productId) {
          continue;
        }
        await subscriptions.verifyAppleReceipt(receipt, productId);
        restored = true;
      }

      if (restored) {
        await refreshUser();
        Alert.alert('Restore', 'Purchases restored.');
      } else {
        Alert.alert('Restore', 'No purchases to restore.');
      }
    } catch {
      Alert.alert('Restore', 'Something went wrong. Please try again.');
    } finally {
      setRestoring(false);
    }
  };

  const creditsMax = 100;
  const credits = userProfile?.credits_remaining ?? 0;
  const progress = Math.min(1, credits / creditsMax);

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <Text style={styles.sectionHeader}>Account</Text>
      <Group>
        <View style={styles.staticRow}>
          <Text style={styles.label}>Email</Text>
          <Text style={styles.value}>{userProfile?.email}</Text>
        </View>
        <View style={[styles.staticRow, styles.rowBorder]}>
          <Text style={styles.label}>Plan</Text>
          <Text style={styles.value}>
            {userProfile?.plan_type ?? '—'} ({userProfile?.subscription_status})
          </Text>
        </View>
        <LinkRow
          label={restoring ? 'Restoring…' : 'Restore Purchases'}
          onPress={onRestorePurchases}
        />
        <LinkRow label="Manage Subscription" onPress={() => Linking.openURL('https://apps.apple.com/account/subscriptions')} />
        <PressableScale
          style={[styles.referralRow, styles.rowBorder]}
          onPress={() => navigationRef.navigate('Referral')}
        >
          <View style={styles.referralIcon}>
            <Ionicons name="gift-outline" size={18} color={colors.accentGreen} />
          </View>
          <View style={styles.referralCopy}>
            <Text style={styles.referralTitle}>Refer a Friend</Text>
            <Text style={styles.referralSubtitle}>Give a free month, get a free month</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
        </PressableScale>
      </Group>

      {userProfile?.plan_type === 'gold' && (
        <>
          <Text style={styles.sectionHeader}>Credits</Text>
          <Group>
            <View style={styles.staticRow}>
              <Text style={styles.value}>
                {credits} / {creditsMax} remaining
              </Text>
              <View style={styles.progressBg}>
                <View style={[styles.progressFill, { width: `${progress * 100}%` }]} />
              </View>
              <Text style={styles.muted}>
                Rollover: {userProfile.rollover_credits ?? 0} · Resets each billing period
              </Text>
            </View>
          </Group>
        </>
      )}

      <Text style={styles.sectionHeader}>Notifications</Text>
      {NOTIFICATION_SECTIONS.map((section) => (
        <React.Fragment key={section.title}>
          <Text style={styles.subsectionHeader}>{section.title}</Text>
          <Group>
            {section.items.map((item, index) => (
              <ToggleRow
                key={item.key}
                label={item.label}
                value={notificationPrefs[item.key]}
                onChange={(enabled) => onTogglePreference(item.key, enabled)}
                last={index === section.items.length - 1}
              />
            ))}
          </Group>
        </React.Fragment>
      ))}

      <Text style={styles.sectionHeader}>Archive</Text>
      <Group>
        <LinkRow
          label="Personal Archive"
          onPress={() => navigationRef.navigate('Archive')}
          last
        />
      </Group>

      <Text style={styles.sectionHeader}>Support</Text>
      <Group>
        <LinkRow
          label="Privacy Policy"
          onPress={() => Linking.openURL(PRIVACY_URL)}
        />
        <LinkRow
          label="Terms of Service"
          onPress={() => Linking.openURL(TERMS_URL)}
        />
        <LinkRow
          label="Contact Support"
          onPress={() => Linking.openURL('mailto:support@razorfin.app')}
          last
        />
      </Group>

      <Text style={styles.sectionHeader}>Danger Zone</Text>
      <Group>
        <PressableScale style={styles.dangerRow} onPress={onSignOut}>
          <Text style={styles.dangerText}>Sign Out</Text>
        </PressableScale>
        <PressableScale style={[styles.dangerRow, styles.rowBorder]} onPress={onCancelSub}>
          <Text style={[styles.dangerText, styles.dangerOutlineText]}>Cancel Subscription</Text>
        </PressableScale>
      </Group>

      <TouchableOpacity
        onPress={() => setShowDeleteModal(true)}
        style={styles.deleteAccountBtn}
        activeOpacity={0.75}
      >
        <Text style={styles.deleteAccountText}>Delete Account</Text>
      </TouchableOpacity>

      <Modal visible={showDeleteModal} transparent animationType="fade">
        <View style={styles.deleteModalOverlay}>
          <View style={styles.deleteModalCard}>
            <Text style={styles.deleteModalTitle}>Delete Account</Text>
            <Text style={styles.deleteModalBody}>
              This will permanently delete your account, all portfolio data, notes, investment
              theses, and cancel your subscription. This cannot be undone.
              {Platform.OS === 'ios'
                ? ' If you subscribed through Apple, also cancel in iPhone Settings → Subscriptions.'
                : ''}
            </Text>
            <TouchableOpacity
              onPress={() => void handleDeleteAccount()}
              style={styles.deleteConfirmBtn}
              activeOpacity={0.8}
              disabled={deletingAccount}
            >
              {deletingAccount ? (
                <ActivityIndicator color={colors.white} />
              ) : (
                <Text style={styles.deleteConfirmText}>Yes, Delete My Account</Text>
              )}
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => setShowDeleteModal(false)}
              style={styles.deleteCancelBtn}
              disabled={deletingAccount}
            >
              <Text style={styles.deleteCancelText}>Cancel</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.settingsGroupedBg },
  content: { padding: spacing.base, paddingBottom: spacing['4xl'] },
  sectionHeader: {
    ...typography.micro,
    fontSize: 11,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    color: colors.textTertiary,
    marginTop: spacing.lg,
    marginBottom: spacing.sm,
    marginLeft: spacing.sm,
  },
  subsectionHeader: {
    ...typography.caption,
    fontSize: 12,
    fontWeight: '600',
    color: colors.textSecondary,
    marginTop: spacing.md,
    marginBottom: spacing.xs,
    marginLeft: spacing.sm,
  },
  group: {
    backgroundColor: colors.background,
    borderRadius: radius.sm,
    overflow: 'hidden',
    marginBottom: spacing.sm,
  },
  staticRow: {
    paddingHorizontal: spacing.base,
    paddingVertical: spacing.md,
    minHeight: 50,
    justifyContent: 'center',
  },
  toggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: 52,
    paddingVertical: 10,
    paddingHorizontal: 16,
  },
  switchWrap: {
    width: 51,
    height: 31,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: 12,
  },
  linkRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.base,
    minHeight: 50,
  },
  rowBorder: {
    borderBottomWidth: 1,
    borderBottomColor: colors.borderLight,
  },
  label: {
    ...typography.caption,
    color: colors.textTertiary,
    marginBottom: spacing.xs,
  },
  value: {
    ...typography.body,
    fontWeight: '600',
  },
  muted: {
    ...typography.caption,
    color: colors.textTertiary,
    marginTop: spacing.sm,
  },
  rowLabel: {
    ...typography.body,
    flex: 1,
    paddingRight: 8,
    lineHeight: 20,
  },
  referralRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.base,
    minHeight: 56,
  },
  referralIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: 'rgba(0, 210, 106, 0.12)',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.sm,
  },
  referralCopy: { flex: 1 },
  referralTitle: {
    ...typography.body,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  referralSubtitle: {
    ...typography.caption,
    color: colors.textTertiary,
    marginTop: 2,
  },
  referralBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.referralBg,
    borderWidth: 1,
    borderColor: colors.referralBorder,
    borderRadius: radius.md,
    padding: 14,
    marginBottom: spacing.sm,
  },
  referralCode: {
    flex: 1,
    ...typography.title,
    fontSize: 16,
    color: colors.primaryDark,
  },
  copyText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.accentGreen,
  },
  referralMeta: {
    ...typography.caption,
    color: colors.textTertiary,
    marginBottom: spacing.md,
    marginLeft: spacing.sm,
  },
  progressBg: {
    height: spacing.sm,
    backgroundColor: colors.borderLight,
    borderRadius: spacing.xs,
    marginTop: spacing.sm,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: colors.primaryDark,
  },
  dangerRow: {
    minHeight: 50,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dangerText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.danger,
  },
  dangerOutlineText: {
    color: colors.danger,
  },
  deleteAccountBtn: {
    paddingVertical: 16,
    paddingHorizontal: 20,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    marginTop: 32,
  },
  deleteAccountText: {
    color: colors.danger,
    fontSize: 16,
    fontWeight: '600',
    textAlign: 'center',
  },
  deleteModalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.85)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  deleteModalCard: {
    backgroundColor: colors.cardBackground,
    borderRadius: 20,
    padding: 28,
    width: '100%',
    borderWidth: 1,
    borderColor: 'rgba(255, 68, 68, 0.2)',
  },
  deleteModalTitle: {
    color: colors.textPrimary,
    fontSize: 20,
    fontWeight: '700',
    marginBottom: 12,
    textAlign: 'center',
  },
  deleteModalBody: {
    color: colors.textSecondary,
    fontSize: 14,
    lineHeight: 22,
    textAlign: 'center',
    marginBottom: 28,
  },
  deleteConfirmBtn: {
    backgroundColor: colors.danger,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    marginBottom: 12,
    minHeight: 48,
    justifyContent: 'center',
  },
  deleteConfirmText: {
    color: colors.white,
    fontSize: 16,
    fontWeight: '700',
  },
  deleteCancelBtn: {
    alignItems: 'center',
    paddingVertical: 10,
  },
  deleteCancelText: {
    color: colors.textSecondary,
    fontSize: 15,
  },
});
