/** Mock IAP for Expo Go and non-iOS — no native StoreKit module required. */

import { IAP_PRODUCTS } from '../config/iap';

export const IAP_RESPONSE_OK = 0;

export async function initIAP() {
  console.log('[IAP Mock] initIAP');
}

export async function loadProducts() {
  return [
    {
      productId: IAP_PRODUCTS.GOLD_MONTHLY,
      price: '$19.99',
      title: 'RazorFin Gold',
      description: 'Monitor your portfolio with real-time SEC filing alerts',
    },
    {
      productId: IAP_PRODUCTS.PLATINUM_MONTHLY,
      price: '$49.99',
      title: 'RazorFin Platinum',
      description: 'Unlimited AI queries and priority filing intelligence',
    },
  ];
}

export async function purchaseProduct(productId: string) {
  console.log('[IAP Mock] purchaseProduct', productId);
}

export function setPurchaseListener(
  _onSuccess: (receipt: string, productId: string) => void,
  _onError: (error: string) => void,
  _onCancel?: () => void
) {
  console.log('[IAP Mock] setPurchaseListener');
}

export async function restorePurchases() {
  console.log('[IAP Mock] restorePurchases');
  return { responseCode: IAP_RESPONSE_OK, results: [] as [] };
}

export async function processPendingPurchases(
  _onSuccess: (receipt: string, productId: string) => Promise<void>
): Promise<number> {
  console.log('[IAP Mock] processPendingPurchases');
  return 0;
}

export async function disconnectIAP() {
  console.log('[IAP Mock] disconnectIAP');
}
