const path = require('path');
const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);

const iapStubPath = path.resolve(__dirname, 'mocks/expo-in-app-purchases.js');

if (process.env.NODE_ENV !== 'production') {
  config.resolver.extraNodeModules = {
    ...config.resolver.extraNodeModules,
    'expo-in-app-purchases': iapStubPath,
  };

  const defaultResolveRequest = config.resolver.resolveRequest;
  config.resolver.resolveRequest = (context, moduleName, platform) => {
    if (moduleName === 'expo-in-app-purchases') {
      return { type: 'sourceFile', filePath: iapStubPath };
    }
    if (defaultResolveRequest) {
      return defaultResolveRequest(context, moduleName, platform);
    }
    return context.resolveRequest(context, moduleName, platform);
  };
}

module.exports = config;
