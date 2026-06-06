import React, { useCallback, useEffect, useState } from 'react';
import { View } from 'react-native';
import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { CustomTabBar } from '../components/ui/CustomTabBar';
import { colors, screenTransition } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { TrialProvider } from '../context/TrialContext';
import { useUnreadAlertCount } from '../hooks/useUnreadAlertCount';
import { isOnboardingCompleted, setOnboardingCompleted } from '../utils/onboardingStorage';
import { emitOnboardingCompleted, subscribeOnboardingCompleted } from '../utils/onboardingGate';
import { isAppleReviewerEmail } from '../utils/reviewer';
import { AlertDetailScreen } from '../screens/AlertDetailScreen';
import { ArchiveScreen } from '../screens/ArchiveScreen';
import { AlertsScreen } from '../screens/AlertsScreen';
import { PlanSelectionScreen } from '../screens/PlanSelectionScreen';
import { useIAPBootstrap } from '../hooks/useIAPBootstrap';
import { ChatHubScreen } from '../screens/ChatHubScreen';
import { ChatScreen } from '../screens/ChatScreen';
import { CompanyProfileScreen } from '../screens/CompanyProfileScreen';
import { CompareScreen } from '../screens/CompareScreen';
import { EarningsBriefScreen } from '../screens/EarningsBriefScreen';
import { ThesisScreen } from '../screens/ThesisScreen';
import { EarningsCalendarScreen } from '../screens/EarningsCalendarScreen';
import { EmailVerificationScreen } from '../screens/EmailVerificationScreen';
import { HomeScreen } from '../screens/HomeScreen';
import { LandingScreen } from '../screens/LandingScreen';
import { LoginScreen } from '../screens/LoginScreen';
import { ForgotPasswordScreen } from '../screens/ForgotPasswordScreen';
import { ResetPasswordScreen } from '../screens/ResetPasswordScreen';
import { FilingDetailScreen } from '../screens/FilingDetailScreen';
import { TranscriptDetailScreen } from '../screens/TranscriptDetailScreen';
import { RegisterScreen } from '../screens/RegisterScreen';
import { consumeOpenSearchOnMain } from '../utils/pendingNavigation';
import { SearchScreen } from '../screens/SearchScreen';
import { ReferralScreen } from '../screens/ReferralScreen';
import { SettingsScreen } from '../screens/SettingsScreen';
import { SplashScreen } from '../screens/SplashScreen';
import { OnboardingNavigator } from './OnboardingNavigator';
import { homeStackIndex } from './homeTabPress';
import { navigationRef } from './navigationRef';
import type {
  AlertsStackParamList,
  AuthStackParamList,
  HomeStackParamList,
  MainTabParamList,
  RootStackParamList,
  SearchStackParamList,
  ChatStackParamList,
} from './types';

const RootStack = createNativeStackNavigator<RootStackParamList>();
const AuthStack = createNativeStackNavigator<AuthStackParamList>();
const HomeStack = createNativeStackNavigator<HomeStackParamList>();
const AlertsStack = createNativeStackNavigator<AlertsStackParamList>();
const SearchStack = createNativeStackNavigator<SearchStackParamList>();
const ChatStack = createNativeStackNavigator<ChatStackParamList>();
const Tab = createBottomTabNavigator<MainTabParamList>();

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }} initialRouteName="Landing">
      <AuthStack.Screen name="Landing" component={LandingScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
      <AuthStack.Screen name="Login" component={LoginScreen} />
      <AuthStack.Screen name="ForgotPassword" component={ForgotPasswordScreen} />
      <AuthStack.Screen name="ResetPassword" component={ResetPasswordScreen} />
    </AuthStack.Navigator>
  );
}

const stackScreenOptions = {
  ...screenTransition,
  headerStyle: { backgroundColor: colors.background },
  headerTintColor: colors.accentGreen,
  headerTitleStyle: { fontWeight: '600' as const, color: colors.textPrimary },
  /** iOS: chevron only — never show internal route names (e.g. AlertsMain). */
  headerBackTitleVisible: false,
  headerBackTitle: 'Back',
  headerBackButtonDisplayMode: 'minimal' as const,
};

const homeStackScreenOptions = {
  ...stackScreenOptions,
  tabBarLabel: 'Home',
  title: 'Home',
  headerBackTitle: 'Home',
};

function HomeNavigator() {
  return (
    <HomeStack.Navigator screenOptions={homeStackScreenOptions} initialRouteName="Home">
      <HomeStack.Screen
        name="Home"
        component={HomeScreen}
        options={{ headerShown: false, title: 'Home', headerBackTitle: 'Home' }}
      />
      <HomeStack.Screen
        name="CompanyProfile"
        component={CompanyProfileScreen}
        options={{ title: 'Company', headerBackTitleVisible: false }}
      />
      <HomeStack.Screen
        name="AlertDetail"
        component={AlertDetailScreen}
        options={{ headerShown: false, headerBackTitle: 'Home' }}
      />
      <HomeStack.Screen
        name="FilingDetail"
        component={FilingDetailScreen}
        options={{ headerShown: false, headerBackTitle: 'Home' }}
      />
      <HomeStack.Screen
        name="Chat"
        component={ChatScreen}
        options={{ title: 'Ask AI', headerShown: false }}
      />
      <HomeStack.Screen
        name="EarningsBrief"
        component={EarningsBriefScreen}
        options={{
          title: 'Earnings Brief',
          headerBackTitle: 'Home',
          headerTitleAlign: 'center',
        }}
      />
      <HomeStack.Screen
        name="TranscriptDetail"
        component={TranscriptDetailScreen}
        options={{ headerShown: false, title: 'Earnings Call' }}
      />
    </HomeStack.Navigator>
  );
}

function AlertsNavigator() {
  return (
    <AlertsStack.Navigator screenOptions={stackScreenOptions}>
      <AlertsStack.Screen
        name="AlertsMain"
        component={AlertsScreen}
        options={{ headerShown: false, title: 'Alerts' }}
      />
      <AlertsStack.Screen name="AlertDetail" component={AlertDetailScreen} options={{ headerShown: false }} />
      <AlertsStack.Screen
        name="CompanyProfile"
        component={CompanyProfileScreen}
        options={{ title: 'Company', headerBackTitleVisible: false }}
      />
      <AlertsStack.Screen name="FilingDetail" component={FilingDetailScreen} options={{ headerShown: false }} />
      <AlertsStack.Screen
        name="Chat"
        component={ChatScreen}
        options={{ title: 'Ask AI', headerShown: false }}
      />
      <AlertsStack.Screen
        name="TranscriptDetail"
        component={TranscriptDetailScreen}
        options={{ title: 'Earnings Call', headerBackTitle: 'Back' }}
      />
    </AlertsStack.Navigator>
  );
}

function SearchNavigator() {
  return (
    <SearchStack.Navigator screenOptions={stackScreenOptions}>
      <SearchStack.Screen
        name="SearchMain"
        component={SearchScreen}
        options={{
          title: 'Search',
          headerStyle: { backgroundColor: colors.background },
          contentStyle: { backgroundColor: colors.background },
        }}
      />
      <SearchStack.Screen
        name="CompanyProfile"
        component={CompanyProfileScreen}
        options={{ title: 'Company', headerBackTitleVisible: false }}
      />
      <SearchStack.Screen
        name="AlertDetail"
        component={AlertDetailScreen}
        options={{ headerShown: false }}
      />
      <SearchStack.Screen
        name="FilingDetail"
        component={FilingDetailScreen}
        options={{ headerShown: false }}
      />
      <SearchStack.Screen
        name="Chat"
        component={ChatScreen}
        options={{ title: 'Ask AI', headerShown: false }}
      />
      <SearchStack.Screen
        name="TranscriptDetail"
        component={TranscriptDetailScreen}
        options={{ headerShown: false, title: 'Earnings Call' }}
      />
    </SearchStack.Navigator>
  );
}

function ChatNavigator() {
  return (
    <ChatStack.Navigator screenOptions={stackScreenOptions}>
      <ChatStack.Screen
        name="ChatHub"
        component={ChatHubScreen}
        options={{ title: 'Chat', headerShown: false }}
      />
      <ChatStack.Screen
        name="Chat"
        component={ChatScreen}
        options={{ title: 'Ask AI', headerShown: false }}
      />
      <ChatStack.Screen
        name="FilingDetail"
        component={FilingDetailScreen}
        options={{ headerShown: false }}
      />
    </ChatStack.Navigator>
  );
}

function MainTabsNavigator() {
  const initialRouteName = consumeOpenSearchOnMain() ? 'Search' : 'Home';
  const unreadAlerts = useUnreadAlertCount();

  useEffect(() => {
    if (initialRouteName !== 'Home') return;
    const t = setTimeout(() => {
      if (navigationRef.isReady()) {
        navigationRef.navigate('Main', {
          screen: 'Home',
          params: { screen: 'Home' },
        });
      }
    }, 0);
    return () => clearTimeout(t);
  }, [initialRouteName]);

  return (
    <Tab.Navigator
      initialRouteName={initialRouteName}
      tabBar={(props) => <CustomTabBar {...props} unreadAlerts={unreadAlerts} />}
      screenOptions={{ headerShown: false, tabBarHideOnKeyboard: true }}
    >
      <Tab.Screen
        name="Home"
        component={HomeNavigator}
        options={{ title: 'Home', tabBarLabel: 'Home' }}
        listeners={({ navigation: tabNav }) => ({
          tabPress: (e) => {
            const tabState = tabNav.getState();
            const focused = tabState.routes[tabState.index];
            if (focused.name !== 'Home') {
              return;
            }
            if (homeStackIndex(tabState) > 0) {
              e.preventDefault();
              tabNav.navigate('Home', { screen: 'Home' });
            }
          },
        })}
      />
      <Tab.Screen name="Search" component={SearchNavigator} options={{ title: 'Search' }} />
      <Tab.Screen name="Alerts" component={AlertsNavigator} options={{ title: 'Alerts' }} />
      <Tab.Screen name="Chat" component={ChatNavigator} options={{ title: 'Chat', tabBarLabel: 'Chat' }} />
    </Tab.Navigator>
  );
}

/** Verified users only — trial UI lives here, never on auth/landing screens. */
function AuthenticatedNavigator() {
  useIAPBootstrap();
  const { user, isLoading } = useAuth();
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [onboardingChecked, setOnboardingChecked] = useState(false);

  // Read AsyncStorage once per user — do not depend on refreshUser (avoids remount loops).
  useEffect(() => {
    if (isLoading || !user?.email) {
      return;
    }
    const email = user.email;
    let cancelled = false;
    (async () => {
      if (isAppleReviewerEmail(email)) {
        await setOnboardingCompleted(email);
        if (cancelled) return;
        emitOnboardingCompleted();
        setShowOnboarding(false);
        setOnboardingChecked(true);
        return;
      }
      const done = await isOnboardingCompleted(email);
      if (cancelled) return;
      setShowOnboarding(!done);
      setOnboardingChecked(true);
    })();
    return () => {
      cancelled = true;
    };
  }, [isLoading, user?.email]);

  useEffect(() => {
    return subscribeOnboardingCompleted(() => setShowOnboarding(false));
  }, []);

  const onboardingActive = onboardingChecked && showOnboarding;

  if (!onboardingChecked) {
    return null;
  }

  if (onboardingActive) {
    return (
      <TrialProvider onboardingActive>
        <RootStack.Navigator screenOptions={{ headerShown: false }}>
          <RootStack.Screen name="Onboarding" component={OnboardingNavigator} />
          <RootStack.Screen
            name="PlanSelection"
            component={PlanSelectionScreen}
            options={{ presentation: 'modal', headerShown: false }}
          />
        </RootStack.Navigator>
      </TrialProvider>
    );
  }

  return (
    <TrialProvider onboardingActive={false}>
      <RootStack.Navigator screenOptions={{ headerShown: false }}>
        <RootStack.Screen name="Main" component={MainTabsNavigator} />
        <RootStack.Screen
          name="PlanSelection"
          component={PlanSelectionScreen}
          options={{ presentation: 'modal', headerShown: false }}
        />
        <RootStack.Screen
          name="Settings"
          component={SettingsScreen}
          options={{
            presentation: 'modal',
            headerShown: true,
            title: 'Settings',
            headerStyle: { backgroundColor: colors.settingsGroupedBg },
          }}
        />
        <RootStack.Screen
          name="Referral"
          component={ReferralScreen}
          options={{
            presentation: 'modal',
            headerShown: true,
            title: 'Refer a Friend',
            headerStyle: { backgroundColor: colors.background },
            headerTintColor: colors.accentGreen,
          }}
        />
        <RootStack.Screen
          name="Archive"
          component={ArchiveScreen}
          options={{
            presentation: 'modal',
            headerShown: true,
            title: 'Archive',
            headerStyle: { backgroundColor: colors.background },
            headerTintColor: colors.accentGreen,
          }}
        />
        <RootStack.Screen
          name="EarningsCalendar"
          component={EarningsCalendarScreen}
          options={{ presentation: 'modal', headerShown: false }}
        />
        <RootStack.Screen
          name="EarningsBrief"
          component={EarningsBriefScreen}
          options={{
            headerShown: true,
            title: 'Earnings Brief',
            headerTitleAlign: 'center',
            headerStyle: { backgroundColor: colors.background },
            headerTintColor: colors.accentGreen,
            headerTitleStyle: { fontWeight: '600', color: colors.textPrimary },
          }}
        />
        <RootStack.Screen
          name="ContextChat"
          component={ChatScreen}
          options={{
            presentation: 'modal',
            headerShown: false,
            title: 'Ask AI',
          }}
        />
        <RootStack.Screen
          name="Compare"
          component={CompareScreen}
          options={{ presentation: 'modal', headerShown: false }}
        />
        <RootStack.Screen
          name="Thesis"
          component={ThesisScreen}
          options={{ presentation: 'modal', headerShown: false }}
        />
      </RootStack.Navigator>
    </TrialProvider>
  );
}

/**
 * Navigation gates: JWT present + email verified → Main tabs.
 * Subscription is never checked here; use TrialContext.requireTrial on premium actions only.
 */
function AppRoutes() {
  const { isAuthenticated, isEmailVerified, isLoading } = useAuth();

  if (isLoading) {
    return null;
  }

  if (!isAuthenticated) {
    return (
      <RootStack.Navigator screenOptions={{ headerShown: false }}>
        <RootStack.Screen name="Auth" component={AuthNavigator} />
      </RootStack.Navigator>
    );
  }

  if (!isEmailVerified) {
    return (
      <RootStack.Navigator screenOptions={{ headerShown: false }}>
        <RootStack.Screen name="EmailVerification" component={EmailVerificationScreen} />
      </RootStack.Navigator>
    );
  }

  return <AuthenticatedNavigator />;
}

export function AppNavigator() {
  const { isLoading } = useAuth();
  const [splashDone, setSplashDone] = useState(false);
  const onSplashFinish = useCallback(() => setSplashDone(true), []);

  return (
    <View style={{ flex: 1, backgroundColor: colors.primaryDark }}>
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
