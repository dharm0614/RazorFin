/**
 * Metro stub for expo-in-app-purchases. Prevents the native module from loading in Expo Go.
 * mobile/metro.config.js redirects the expo-in-app-purchases import in services/iap.ts to this file.
 */

const IAPResponseCode = {
  OK: 0,
  USER_CANCELED: 1,
  ERROR: 2,
  DEFERRED: 3,
};

async function connectAsync() {
  console.log('[expo-in-app-purchases stub] connectAsync');
}

async function disconnectAsync() {
  console.log('[expo-in-app-purchases stub] disconnectAsync');
}

async function getProductsAsync() {
  return { responseCode: IAPResponseCode.OK, results: [] };
}

async function getPurchaseHistoryAsync() {
  return { responseCode: IAPResponseCode.OK, results: [] };
}

async function purchaseItemAsync(productId) {
  console.log('[expo-in-app-purchases stub] purchaseItemAsync', productId);
}

async function finishTransactionAsync() {
  console.log('[expo-in-app-purchases stub] finishTransactionAsync');
}

function setPurchaseListener() {
  console.log('[expo-in-app-purchases stub] setPurchaseListener');
}

module.exports = {
  IAPResponseCode,
  connectAsync,
  disconnectAsync,
  getProductsAsync,
  getPurchaseHistoryAsync,
  purchaseItemAsync,
  finishTransactionAsync,
  setPurchaseListener,
};
