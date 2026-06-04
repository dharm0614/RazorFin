import * as InAppPurchases from 'expo-in-app-purchases';

import { IAP_PRODUCT_IDS } from '../config/iap';

export async function initIAP() {
  try {
    await InAppPurchases.connectAsync();
  } catch {
    console.log('IAP already connected');
  }
}

export async function loadProducts() {
  const { responseCode, results } = await InAppPurchases.getProductsAsync(IAP_PRODUCT_IDS);
  if (responseCode === InAppPurchases.IAPResponseCode.OK) {
    return results ?? [];
  }
  return [];
}

export async function purchaseProduct(productId: string) {
  await InAppPurchases.purchaseItemAsync(productId);
}

export async function restorePurchases() {
  return InAppPurchases.getPurchaseHistoryAsync();
}

export function setPurchaseListener(
  onSuccess: (receipt: string, productId: string) => void,
  onError: (error: string) => void,
  onCancel?: () => void
) {
  InAppPurchases.setPurchaseListener(async ({ responseCode, results, errorCode }) => {
    if (responseCode === InAppPurchases.IAPResponseCode.OK && results) {
      for (const purchase of results) {
        if (!purchase.acknowledged) {
          const receipt = purchase.transactionReceipt;
          const productId = purchase.productId;
          if (receipt && productId) {
            onSuccess(receipt, productId);
            await InAppPurchases.finishTransactionAsync(purchase, true);
          }
        }
      }
    } else if (responseCode === InAppPurchases.IAPResponseCode.USER_CANCELED) {
      console.log('User cancelled purchase');
      onCancel?.();
    } else {
      onError(`Purchase failed with code ${errorCode ?? responseCode}`);
    }
  });
}

export async function processPendingPurchases(
  onSuccess: (receipt: string, productId: string) => Promise<void>
): Promise<number> {
  const { responseCode, results } = await InAppPurchases.getPurchaseHistoryAsync();
  if (responseCode !== InAppPurchases.IAPResponseCode.OK || !results?.length) {
    return 0;
  }

  let processed = 0;
  for (const purchase of results) {
    if (purchase.acknowledged) {
      continue;
    }
    const receipt = purchase.transactionReceipt;
    const productId = purchase.productId;
    if (!receipt || !productId) {
      continue;
    }
    await onSuccess(receipt, productId);
    await InAppPurchases.finishTransactionAsync(purchase, true);
    processed += 1;
  }
  return processed;
}

export async function disconnectIAP() {
  await InAppPurchases.disconnectAsync();
}
