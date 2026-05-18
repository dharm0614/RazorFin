import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';

import { OnboardingModal } from '../components/OnboardingModal';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';
import { isOnboardingCompleted, setOnboardingCompleted } from '../utils/onboardingStorage';
import { AlertDetailScreen } from '../screens/AlertDetailScreen';
import { AlertsScreen } from '../screens/AlertsScreen';
import { ChatScreen } from '../screens/ChatScreen';
import { CompanyProfileScreen } from '../screens/CompanyProfileScreen';
import { EarningsBriefScreen } from '../screens/EarningsBriefScreen';
import { EmailVerificationScreen } from '../screens/EmailVerificationScreen';
import { HomeScreen } from '../screens/HomeScreen';
import { LandingScreen } from '../screens/LandingScreen';
import { LoginScreen } from '../screens/LoginScreen';
import { ConnectPortfolioScreen } from '../screens/ConnectPortfolioScreen';
import { PaywallScreen } from '../screens/PaywallScreen';
import { TranscriptDetailScreen } from '../screens/TranscriptDetailScreen';
import { RegisterScreen } from '../screens/RegisterScreen';
import { isManualPortfolioSetup } from '../utils/portfolioSetupStorage';
import { consumeOpenSearchOnMain } from '../utils/pendingNavigation';
import { SearchScreen } from '../screens/SearchScreen';
import { SettingsScreen } from '../screens/SettingsScreen';
import { SplashScreen } from '../screens/SplashScreen';
import { navigationRef } from './navigationRef';
import type {
  AlertsStackParamList,
  AuthStackParamList,
  HomeStackParamList,
  MainTabParamList,
  RootStackParamList,
  SearchStackParamList,
} from './types';

const RootStack = createNativeStackNavigator<RootStackParamList>();
const AuthStack = createNativeStackNavigator<AuthStackParamList>();
const HomeStack = createNativeStackNavigator<HomeStackParamList>();
const AlertsStack = createNativeStackNavigator<AlertsStackParamList>();
const SearchStack = createNativeStackNavigator<SearchStackParamList>();
const Tab = createBottomTabNavigator<MainTabParamList>();

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }} initialRouteName="Landing">
      <AuthStack.Screen name="Landing" component={LandingScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
      <AuthStack.Screen name="Login" component={LoginScreen} />
    </AuthStack.Navigator>
  );
}

function HomeNavigator() {
  return (
    <HomeStack.Navigator>
      <HomeStack.Screen name="HomeMain" component={HomeScreen} options={{ title: 'Portfolio' }} />
      <HomeStack.Screen name="CompanyProfile" component={CompanyProfileScreen} options={{ title: 'Company' }} />
      <HomeStack.Screen name="AlertDetail" component={AlertDetailScreen} options={{ title: 'Alert' }} />
      <HomeStack.Screen name="Chat" component={ChatScreen} options={{ title: 'Ask AI' }} />
      <HomeStack.Screen name="EarningsBrief" component={EarningsBriefScreen} options={{ title: 'Earnings Brief' }} />
      <HomeStack.Screen name="TranscriptDetail" component={TranscriptDetailScreen} options={{ title: 'Earnings Call' }} />
    </HomeStack.Navigator>
  );
}

function AlertsNavigator() {
  return (
    <AlertsStack.Navigator>
      <AlertsStack.Screen name="AlertsMain" component={AlertsScreen} options={{ title: 'Alerts' }} />
      <AlertsStack.Screen name="AlertDetail" component={AlertDetailScreen} options={{ title: 'Alert' }} />
      <AlertsStack.Screen name="Chat" component={ChatScreen} options={{ title: 'Ask AI' }} />
    </AlertsStack.Navigator>
  );
}

function SearchNavigator() {
  return (
    <SearchStack.Navigator>
      <SearchStack.Screen name="SearchMain" component={SearchScreen} options={{ title: 'Search' }} />
      <SearchStack.Screen name="CompanyProfile" component={CompanyProfileScreen} options={{ title: 'Company' }} />
    </SearchStack.Navigator>
  );
}

function MainTabsNavigator() {
  const initialRouteName = consumeOpenSearchOnMain() ? 'Search' : 'Home';

  return (
    <Tab.Navigator
      initialRouteName={initialRouteName}
      screenOptions={({ route }) => ({
        tabBarActiveTintColor: COLORS.primary,
        headerShown: false,
        tabBarIcon: ({ color, size }) => {
          const map: Record<string, keyof typeof Ionicons.glyphMap> = {
            Home: 'home',
            Alerts: 'notifications',
            Search: 'search',
            Settings: 'settings',
          };
          return <Ionicons name={map[route.name] ?? 'ellipse'} size={size} color={color} />;
        },
      })}
    >
      <Tab.Screen name="Home" component={HomeNavigator} />
      <Tab.Screen name="Alerts" component={AlertsNavigator} />
      <Tab.Screen name="Search" component={SearchNavigator} />
      <Tab.Screen name="Settings" component={SettingsScreen} options={{ headerShown: true, title: 'Settings' }} />
    </Tab.Navigator>
  );
}

function MainWithOnboarding() {
  const { user, userProfile, refreshUser } = useAuth();
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    (async () => {
      const done = await isOnboardingCompleted();
      setShowOnboarding(!done);
      setChecked(true);
      if (!done) {
        try {
          await refreshUser();
        } catch {
          /* referral code from profile is optional */
        }
      }
    })();
  }, [refreshUser]);

  const handleComplete = useCallback(async () => {
    await setOnboardingCompleted();
    setShowOnboarding(false);
  }, []);

  const referralCode = user?.referral_code ?? userProfile?.referral_code;

  return (
    <>
      <MainTabsNavigator />
      {checked && showOnboarding && (
        <OnboardingModal
          visible
          referralCode={referralCode}
          onComplete={handleComplete}
        />
      )}
    </>
  );
}

function PortfolioSetupGate({
  onConnected,
  onManualSetup,
}: {
  onConnected: () => void;
  onManualSetup: () => void;
}) {
  return (
    <ConnectPortfolioScreen
      onPortfolioConnected={onConnected}
      onManualSetup={onManualSetup}
    />
  );
}

function AppRoutes() {
  const { isAuthenticated, isEmailVerified, isSubscribed, isPlaidConnected, refreshUser } =
    useAuth();
  const [manualSetup, setManualSetup] = useState<boolean | null>(null);
  const [setupGateReady, setSetupGateReady] = useState(false);

  useEffect(() => {
    if (!isSubscribed) {
      setManualSetup(null);
      setSetupGateReady(false);
      return;
    }
    let cancelled = false;
    (async () => {
      const manual = await isManualPortfolioSetup();
      if (!cancelled) {
        setManualSetup(manual);
        setSetupGateReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isSubscribed, isPlaidConnected]);

  const needsPortfolioSetup =
    isSubscribed && setupGateReady && !isPlaidConnected && !manualSetup;

  const handlePortfolioConnected = useCallback(async () => {
    await refreshUser();
    setManualSetup(false);
  }, [refreshUser]);

  const handleManualSetup = useCallback(() => {
    setManualSetup(true);
  }, []);

  return (
    <RootStack.Navigator screenOptions={{ headerShown: false }}>
      {!isAuthenticated ? (
        <RootStack.Screen name="Auth" component={AuthNavigator} />
      ) : !isEmailVerified ? (
        <RootStack.Screen name="EmailVerification" component={EmailVerificationScreen} />
      ) : !isSubscribed ? (
        <RootStack.Screen name="Paywall" component={PaywallScreen} />
      ) : !setupGateReady ? (
        <RootStack.Screen name="ConnectPortfolio">
          {() => (
            <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: COLORS.white }}>
              <ActivityIndicator size="large" color={COLORS.primary} />
            </View>
          )}
        </RootStack.Screen>
      ) : needsPortfolioSetup ? (
        <RootStack.Screen name="ConnectPortfolio">
          {() => (
            <PortfolioSetupGate
              onConnected={handlePortfolioConnected}
              onManualSetup={handleManualSetup}
            />
          )}
        </RootStack.Screen>
      ) : (
        <RootStack.Screen name="Main" component={MainWithOnboarding} />
      )}
    </RootStack.Navigator>
  );
}

export function AppNavigator() {
  const { isLoading } = useAuth();
  const [splashDone, setSplashDone] = useState(false);
  const onSplashFinish = useCallback(() => setSplashDone(true), []);

  return (
    <View style={{ flex: 1, backgroundColor: COLORS.splash }}>
      {splashDone && (
        <NavigationContainer ref={navigationRef}>
          <AppRoutes />
        </NavigationContainer>
      )}
      {!splashDone && (
        <SplashScreen authReady={!isLoading} onFinish={onSplashFinish} />
      )}
    </View>
  );
}
