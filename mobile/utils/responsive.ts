import { Dimensions, Platform } from 'react-native';

const { width } = Dimensions.get('window');

export const isIPad = Platform.OS === 'ios' && width >= 768;

export const fontSize = {
  xs: isIPad ? 13 : 11,
  small: isIPad ? 15 : 13,
  body: isIPad ? 17 : 15,
  medium: isIPad ? 19 : 16,
  title: isIPad ? 24 : 20,
  large: isIPad ? 30 : 26,
  xlarge: isIPad ? 36 : 30,
};

export const spacing = {
  xs: isIPad ? 6 : 4,
  small: isIPad ? 12 : 8,
  medium: isIPad ? 20 : 16,
  large: isIPad ? 32 : 24,
  xlarge: isIPad ? 48 : 32,
};
