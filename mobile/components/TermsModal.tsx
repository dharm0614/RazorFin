import React from 'react';
import {
  Modal,
  View,
  Text,
  TouchableOpacity,
  ScrollView,
  SafeAreaView,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';

interface TermsModalProps {
  visible: boolean;
  onClose: () => void;
}

export const TermsModal: React.FC<TermsModalProps> = ({ visible, onClose }) => {
  return (
    <Modal
      visible={visible}
      animationType="slide"
      presentationStyle="pageSheet"
    >
      <SafeAreaView style={{ flex: 1, backgroundColor: '#0A0A0F' }}>
        <View
          style={{
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
            paddingHorizontal: 20,
            paddingVertical: 16,
            borderBottomWidth: 1,
            borderBottomColor: '#1E1E2E',
          }}
        >
          <Text
            style={{
              color: '#FFFFFF',
              fontSize: 18,
              fontWeight: '700',
            }}
          >
            Terms of Service & Privacy Policy
          </Text>
          <TouchableOpacity
            onPress={onClose}
            style={{
              width: 32,
              height: 32,
              borderRadius: 16,
              backgroundColor: '#141420',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Ionicons name="close" size={18} color="#8B8FA8" />
          </TouchableOpacity>
        </View>

        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: 20 }}
          showsVerticalScrollIndicator={false}
        >
          <Text style={{ color: '#8B8FA8', fontSize: 12, marginBottom: 20 }}>
            Last updated: June 2026
          </Text>

          <Text style={styles.h1}>Terms of Service</Text>

          <Text style={styles.h2}>1. Acceptance of Terms</Text>
          <Text style={styles.body}>
            By creating an account and using RazorFin you agree to these Terms of Service and our Privacy Policy. If you do not agree to these terms do not use the application. These terms constitute a legally binding agreement between you and RazorFin.
          </Text>

          <Text style={styles.h2}>2. Description of Service</Text>
          <Text style={styles.body}>
            RazorFin is a financial intelligence platform that provides access to publicly available SEC filing data, earnings call transcripts, insider transaction data, and AI-powered analysis. RazorFin monitors SEC EDGAR filings and provides alerts, summaries, and analytical tools to help subscribers stay informed about companies in their portfolio.
          </Text>

          <Text style={styles.h2}>3. Not Investment Advice</Text>
          <Text style={styles.body}>
            RAZORFIN DOES NOT PROVIDE INVESTMENT ADVICE. All information provided through the RazorFin platform including but not limited to SEC filing analysis, AI-generated summaries, decision support analysis, pre-earnings briefs, earnings aftermath analysis, alerts, and any other content is for informational purposes only.{'\n\n'}
            Nothing on RazorFin constitutes investment advice, financial advice, trading advice, or any other type of advice. You should not make any investment decision based solely on information provided by RazorFin. Always conduct your own research and consult with a qualified financial advisor before making investment decisions.{'\n\n'}
            RazorFin is not a registered investment adviser, broker-dealer, or financial planner. We are not registered with the Securities and Exchange Commission or any state securities regulator.
          </Text>

          <Text style={styles.h2}>4. Subscription and Payment</Text>
          <Text style={styles.body}>
            RazorFin offers paid subscription plans at $19.99 per month for Gold and $49.99 per month for Platinum. All subscriptions include a 14-day free trial for new subscribers.{'\n\n'}
            Subscriptions are processed through Apple in-app purchase. By subscribing you authorize Apple to charge your payment method on a recurring monthly basis until you cancel.{'\n\n'}
            Subscriptions automatically renew unless cancelled at least 24 hours before the end of the current period. You can cancel your subscription at any time through your iPhone Settings under Subscriptions.{'\n\n'}
            No refunds are provided for partial subscription periods except where required by applicable law.
          </Text>

          <Text style={styles.h2}>5. Free Trial</Text>
          <Text style={styles.body}>
            New subscribers receive a 14-day free trial. Your payment method will be charged at the end of the trial period unless you cancel before the trial ends. Only one free trial per Apple ID. RazorFin reserves the right to modify or discontinue the free trial offer at any time.
          </Text>

          <Text style={styles.h2}>6. Accuracy of Information</Text>
          <Text style={styles.body}>
            RazorFin sources data from publicly available sources including SEC EDGAR, Financial Modeling Prep, and other third party data providers. While we strive to provide accurate and timely information we cannot guarantee the accuracy, completeness, or timeliness of any data or analysis.{'\n\n'}
            SEC filing data is sourced directly from EDGAR and is subject to the accuracy of the original filings. AI-generated analysis is based on available data and may contain errors or omissions. You should always verify important information from primary sources before making any decision.
          </Text>

          <Text style={styles.h2}>7. Limitation of Liability</Text>
          <Text style={styles.body}>
            TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, RAZORFIN AND ITS OFFICERS, DIRECTORS, EMPLOYEES, AND AGENTS SHALL NOT BE LIABLE FOR ANY INDIRECT, INCIDENTAL, SPECIAL, CONSEQUENTIAL, OR PUNITIVE DAMAGES INCLUDING BUT NOT LIMITED TO LOSS OF PROFITS, LOSS OF DATA, OR LOSS OF INVESTMENT ARISING FROM YOUR USE OF OR INABILITY TO USE THE SERVICE.{'\n\n'}
            IN NO EVENT SHALL RAZORFIN'S TOTAL LIABILITY TO YOU EXCEED THE AMOUNT YOU PAID FOR THE SERVICE IN THE TWELVE MONTHS PRECEDING THE CLAIM.
          </Text>

          <Text style={styles.h2}>8. Disclaimer of Warranties</Text>
          <Text style={styles.body}>
            THE SERVICE IS PROVIDED ON AN AS IS AND AS AVAILABLE BASIS WITHOUT ANY WARRANTIES OF ANY KIND EXPRESS OR IMPLIED. RAZORFIN DOES NOT WARRANT THAT THE SERVICE WILL BE UNINTERRUPTED ERROR-FREE OR FREE OF VIRUSES OR OTHER HARMFUL COMPONENTS.
          </Text>

          <Text style={styles.h2}>9. User Conduct</Text>
          <Text style={styles.body}>
            You agree not to use RazorFin to violate any applicable laws or regulations. You agree not to reverse engineer, decompile, or attempt to extract the source code of the application. You agree not to use automated tools to scrape or extract data from the platform. You agree not to share your account credentials with any third party. One account per subscriber. Each subscription is for individual use only.
          </Text>

          <Text style={styles.h2}>10. Intellectual Property</Text>
          <Text style={styles.body}>
            All content, features, and functionality of RazorFin including but not limited to the AI analysis, filing summaries, decision support output, and application design are owned by RazorFin and protected by intellectual property laws. You may not reproduce, distribute, or create derivative works from any RazorFin content without express written permission.{'\n\n'}
            SEC filings and other public documents accessed through RazorFin remain the property of their respective owners and are subject to applicable copyright and public records laws.
          </Text>

          <Text style={styles.h2}>11. Data and Privacy</Text>
          <Text style={styles.body}>
            Your use of RazorFin is also governed by our Privacy Policy below. By using the service you consent to the collection and use of your data as described in the Privacy Policy.
          </Text>

          <Text style={styles.h2}>12. Termination</Text>
          <Text style={styles.body}>
            RazorFin reserves the right to suspend or terminate your account at any time for violation of these terms or for any other reason at our sole discretion. Upon termination your right to use the service ceases immediately. You may cancel your subscription at any time through your iPhone Settings.
          </Text>

          <Text style={styles.h2}>13. Changes to Terms</Text>
          <Text style={styles.body}>
            RazorFin reserves the right to modify these terms at any time. We will notify you of material changes through the application or by email. Your continued use of the service after changes constitutes acceptance of the updated terms.
          </Text>

          <Text style={styles.h2}>14. Governing Law</Text>
          <Text style={styles.body}>
            These terms are governed by the laws of the State of North Carolina without regard to conflict of law principles. Any disputes shall be resolved in the courts of Mecklenburg County, North Carolina.
          </Text>

          <Text style={styles.h2}>15. Contact</Text>
          <Text style={styles.body}>
            For questions about these terms contact us at support@razorfin.app
          </Text>

          <View
            style={{
              height: 1,
              backgroundColor: '#1E1E2E',
              marginVertical: 32,
            }}
          />

          <Text style={styles.h1}>Privacy Policy</Text>

          <Text style={styles.h2}>1. Information We Collect</Text>
          <Text style={styles.body}>
            Account information. Name, email address, date of birth, and password when you register.{'\n\n'}
            Portfolio data. Companies you add to your portfolio and watchlist. If you connect a brokerage account via Plaid we receive read-only access to your holdings data. We never receive your brokerage login credentials and we cannot execute trades on your behalf.{'\n\n'}
            Usage data. How you interact with the application including screens viewed, features used, alerts opened, and AI queries submitted.{'\n\n'}
            Device information. Device type, operating system version, and push notification token for delivering alerts.{'\n\n'}
            Payment information. We do not store your payment information. All payment processing is handled by Apple through in-app purchase.
          </Text>

          <Text style={styles.h2}>2. How We Use Your Information</Text>
          <Text style={styles.body}>
            To provide and improve the RazorFin service including filing alerts, AI analysis, and portfolio monitoring.{'\n\n'}
            To send push notifications about filing changes, earnings events, and other portfolio relevant alerts you have enabled.{'\n\n'}
            To send transactional emails including account verification, password reset, and subscription confirmations.{'\n\n'}
            To analyze usage patterns and improve product features and performance.{'\n\n'}
            To generate anonymized and aggregated behavioral data that may be used for research and commercial purposes including licensing to institutional data buyers. This data does not identify individual subscribers.
          </Text>

          <Text style={styles.h2}>3. Plaid Integration</Text>
          <Text style={styles.body}>
            If you connect a brokerage account RazorFin uses Plaid to establish a read-only connection to your holdings data. We receive your portfolio holdings to enable monitoring and alerts. We do not receive your brokerage credentials and we cannot execute transactions. Plaid's privacy policy governs the data connection between you and your brokerage. You can disconnect your brokerage at any time from the Settings screen.
          </Text>

          <Text style={styles.h2}>4. Data Sharing</Text>
          <Text style={styles.body}>
            We do not sell your personal information to third parties.{'\n\n'}
            We may share anonymized aggregate data with institutional research partners. This data cannot identify individual subscribers.{'\n\n'}
            We share data with service providers who help us operate the platform including cloud infrastructure providers, AI API providers, and email delivery services. These providers are bound by confidentiality obligations.{'\n\n'}
            We may disclose your information if required by law or in response to valid legal process.
          </Text>

          <Text style={styles.h2}>5. Data Security</Text>
          <Text style={styles.body}>
            We implement industry standard security measures to protect your data including encryption in transit and at rest, secure authentication, and access controls. No method of transmission over the internet is 100% secure. We cannot guarantee absolute security of your data.
          </Text>

          <Text style={styles.h2}>6. Data Retention</Text>
          <Text style={styles.body}>
            We retain your account data for as long as your account is active. If you delete your account we will delete your personal information within 30 days. Portfolio and usage data may be retained in anonymized form for research purposes.
          </Text>

          <Text style={styles.h2}>7. Your Rights</Text>
          <Text style={styles.body}>
            You have the right to access, correct, or delete your personal information. You can update your account information in the Settings screen. To delete your account and all associated data contact support@razorfin.app. You can opt out of push notifications at any time through your iPhone Settings.
          </Text>

          <Text style={styles.h2}>8. Children's Privacy</Text>
          <Text style={styles.body}>
            RazorFin is not directed to children under 18. We do not knowingly collect personal information from anyone under 18. If you believe we have inadvertently collected data from a minor please contact support@razorfin.app.
          </Text>

          <Text style={styles.h2}>9. California Privacy Rights</Text>
          <Text style={styles.body}>
            California residents have additional rights under the California Consumer Privacy Act including the right to know what personal information is collected, the right to delete personal information, and the right to opt out of the sale of personal information. We do not sell personal information. To exercise your rights contact support@razorfin.app.
          </Text>

          <Text style={styles.h2}>10. Changes to Privacy Policy</Text>
          <Text style={styles.body}>
            We may update this Privacy Policy from time to time. We will notify you of material changes through the application or by email. Your continued use of the service constitutes acceptance of the updated policy.
          </Text>

          <Text style={styles.h2}>11. Contact</Text>
          <Text style={styles.body}>
            For privacy questions or to exercise your rights contact us at support@razorfin.app
          </Text>

          <TouchableOpacity
            onPress={onClose}
            activeOpacity={0.8}
            style={{
              backgroundColor: '#00D26A',
              borderRadius: 14,
              paddingVertical: 16,
              alignItems: 'center',
              marginTop: 32,
              marginBottom: 16,
            }}
          >
            <Text
              style={{
                color: '#000000',
                fontSize: 16,
                fontWeight: '700',
              }}
            >
              I Understand
            </Text>
          </TouchableOpacity>
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
};

const styles = {
  h1: {
    color: '#FFFFFF',
    fontSize: 22,
    fontWeight: '700' as const,
    marginBottom: 16,
    marginTop: 8,
  },
  h2: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '700' as const,
    marginBottom: 8,
    marginTop: 20,
  },
  body: {
    color: '#8B8FA8',
    fontSize: 13,
    lineHeight: 21,
    marginBottom: 4,
  },
};
