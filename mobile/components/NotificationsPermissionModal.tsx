import React, { useEffect, useRef } from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  Modal,
  Animated,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Notifications from 'expo-notifications';

import { syncPushTokensWithBackend } from '../services/notifications';
import { markNotificationsPromptShown } from '../utils/notificationPromptStorage';

interface NotificationsPermissionModalProps {
  visible: boolean;
  onDismiss: () => void;
  userEmail?: string | null;
}

export const NotificationsPermissionModal: React.FC<NotificationsPermissionModalProps> = ({
  visible,
  onDismiss,
  userEmail,
}) => {
  const scaleAnim = useRef(new Animated.Value(0.8)).current;
  const opacityAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (visible) {
      scaleAnim.setValue(0.8);
      opacityAnim.setValue(0);
      Animated.parallel([
        Animated.spring(scaleAnim, {
          toValue: 1,
          tension: 65,
          friction: 8,
          useNativeDriver: true,
        }),
        Animated.timing(opacityAnim, {
          toValue: 1,
          duration: 300,
          useNativeDriver: true,
        }),
      ]).start();
    }
  }, [visible, scaleAnim, opacityAnim]);

  const markPromptShown = async () => {
    if (userEmail?.trim()) {
      await markNotificationsPromptShown(userEmail);
    }
  };

  const handleTurnOn = async () => {
    try {
      const { status } = await Notifications.requestPermissionsAsync();
      if (status === 'granted') {
        await syncPushTokensWithBackend();
      }
    } catch (error) {
      console.log('Notification permission error:', error);
    } finally {
      await markPromptShown();
      onDismiss();
    }
  };

  const handleDismiss = async () => {
    await markPromptShown();
    onDismiss();
  };

  return (
    <Modal visible={visible} transparent animationType="none" statusBarTranslucent>
      <View
        style={{
          flex: 1,
          backgroundColor: 'rgba(0,0,0,0.85)',
          alignItems: 'center',
          justifyContent: 'center',
          paddingHorizontal: 24,
        }}
      >
        <Animated.View
          style={{
            transform: [{ scale: scaleAnim }],
            opacity: opacityAnim,
            backgroundColor: '#141420',
            borderRadius: 24,
            width: '100%',
            maxWidth: 380,
            borderWidth: 1,
            borderColor: '#00D26A33',
            overflow: 'hidden',
          }}
        >
          <TouchableOpacity
            onPress={handleDismiss}
            style={{
              position: 'absolute',
              top: 16,
              right: 16,
              width: 32,
              height: 32,
              borderRadius: 16,
              backgroundColor: '#1E1E2E',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 10,
            }}
            activeOpacity={0.75}
          >
            <Ionicons name="close" size={18} color="#8B8FA8" />
          </TouchableOpacity>

          <View
            style={{
              height: 4,
              backgroundColor: '#00D26A',
              width: '100%',
            }}
          />

          <View style={{ padding: 32, paddingTop: 40 }}>
            <View
              style={{
                width: 80,
                height: 80,
                borderRadius: 40,
                backgroundColor: '#0D2B1A',
                alignItems: 'center',
                justifyContent: 'center',
                marginBottom: 24,
                alignSelf: 'center',
                borderWidth: 2,
                borderColor: '#00D26A',
              }}
            >
              <Ionicons name="notifications" size={38} color="#00D26A" />
            </View>

            <Text
              style={{
                color: '#FFFFFF',
                fontSize: 26,
                fontWeight: '800',
                textAlign: 'center',
                marginBottom: 16,
                lineHeight: 32,
              }}
            >
              Turn On Notifications
            </Text>

            <Text
              style={{
                color: '#8B8FA8',
                fontSize: 16,
                textAlign: 'center',
                lineHeight: 24,
                marginBottom: 32,
              }}
            >
              Get real-time alerts on all the major changes happening throughout your
              portfolio — the moment they happen.
            </Text>

            <View style={{ gap: 12, marginBottom: 32 }}>
              {[
                { icon: 'document-text-outline' as const, text: 'Material SEC filing changes in your portfolio' },
                { icon: 'trending-up-outline' as const, text: 'Pre-earnings briefs 48 hours before reports' },
                { icon: 'analytics-outline' as const, text: 'Earnings aftermath when results are filed' },
                { icon: 'people-outline' as const, text: 'Significant insider buying and selling' },
              ].map((item, index) => (
                <View
                  key={index}
                  style={{
                    flexDirection: 'row',
                    alignItems: 'center',
                    backgroundColor: '#0A0A0F',
                    borderRadius: 12,
                    paddingHorizontal: 16,
                    paddingVertical: 12,
                    borderWidth: 1,
                    borderColor: '#1E1E2E',
                    gap: 12,
                  }}
                >
                  <View
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: 18,
                      backgroundColor: '#0D2B1A',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                    }}
                  >
                    <Ionicons name={item.icon} size={18} color="#00D26A" />
                  </View>
                  <Text
                    style={{
                      color: '#D1D5DB',
                      fontSize: 14,
                      flex: 1,
                      lineHeight: 20,
                    }}
                  >
                    {item.text}
                  </Text>
                </View>
              ))}
            </View>

            <TouchableOpacity
              onPress={handleTurnOn}
              activeOpacity={0.8}
              style={{
                backgroundColor: '#00D26A',
                borderRadius: 14,
                paddingVertical: 18,
                alignItems: 'center',
                marginBottom: 12,
              }}
            >
              <Text
                style={{
                  color: '#000000',
                  fontSize: 17,
                  fontWeight: '800',
                  letterSpacing: 0.3,
                }}
              >
                Turn On Notifications
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              onPress={handleDismiss}
              activeOpacity={0.6}
              style={{ alignItems: 'center', paddingVertical: 8 }}
            >
              <Text
                style={{
                  color: '#4B5563',
                  fontSize: 14,
                }}
              >
                Maybe later
              </Text>
            </TouchableOpacity>
          </View>
        </Animated.View>
      </View>
    </Modal>
  );
};
