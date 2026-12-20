import { expect, Page, test } from '@playwright/test';

import { AS_OWNER, NOUR } from './helpers';

/**
 * A partner in one car (D-136, D-137, P-16): he pays half the car, the showroom
 * manages for 10% of the profit, the car is sold for cash, his share goes to his
 * balance and he is paid.
 */

async function money(page: Page, testId: string, value: string): Promise<void> {
  await page.getByTestId(testId).locator('input').fill(value);
}

test.use({ storageState: AS_OWNER });

test('a partner pays half a car, shares its profit after the management share, and is paid', async ({ page }) => {
  test.setTimeout(180_000);
  const vin = `KMH${Date.now().toString().slice(-14)}`;

  await page.goto(`/t/${NOUR}/vehicles`);
  await page.getByTestId('add-vehicle').locator('button').click();
  await expect(page.getByTestId('vehicle-make')).toBeFocused();
  await page.getByTestId('vehicle-make').fill('Toyota');
  await page.getByTestId('vehicle-model').fill('Corolla');
  await page.getByTestId('vehicle-year').fill('2020');
  await page.getByTestId('vehicle-vin').fill(vin);
  await money(page, 'asking-price', '260000');
  await page.getByTestId('vehicle-save').locator('button').click();
  await page.getByTestId('seller-picker').locator('input').fill('كريم');
  await page.getByRole('option', { name: /كريم محمود/ }).click();
  await money(page, 'purchase-price', '200000');
  await money(page, 'paid-now', '200000');
  await page.getByText('جاهزة للبيع مباشرة').click();
  await page.getByTestId('review').locator('button').click();
  await page.getByTestId('confirm').locator('button').click();
  await expect(page.getByTestId('total-cost')).toContainText('200,000.00');

  // The partner: not a trader, the showroom takes 10% of the profit for managing.
  await page.getByTestId('car-partner-add').locator('button').click();
  await page.locator('#cp-partner').click();
  await page.getByRole('option', { name: 'منى عبد الله' }).click();
  await page.getByTestId('car-partner-pct').fill('10');
  await page.getByTestId('car-partner-save').locator('button').click();
  await expect(page.getByTestId('car-partner-name')).toContainText('منى عبد الله');

  // He pays in half the car.
  await page.getByTestId('car-partner-pay-in').locator('button').click();
  await money(page, 'amount', '100000');
  await page.getByTestId('review').locator('button').click();
  await expect(page.getByTestId('preview-summary')).toContainText('مساهمةً في السيارة');
  await page.getByTestId('confirm').locator('button').click();
  await expect(page.getByTestId('car-partner-capital')).toContainText('100,000.00');
  await expect(page.getByTestId('car-partner-ratio')).toContainText('50');

  // Cash sale at 260,000: profit 60,000, management 6,000, his half of the rest 27,000.
  await page.getByTestId('sell').locator('button').click();
  await page.getByTestId('buyer-picker').locator('input').fill('حسن');
  await page.getByRole('option', { name: /حسن علي/ }).click();
  await money(page, 'payment-amount-0', '260000');
  await expect(page.getByTestId('remaining')).toContainText('0.00');
  await page.getByTestId('post-sale').locator('button').click();
  await expect(page.getByTestId('preview-summary')).toContainText('الشريك منى عبد الله');
  await page.getByTestId('confirm').locator('button').click();
  await expect(page.getByTestId('sale-status')).toContainText('مرحّل');

  await page.getByTestId('sale-vehicle').click();
  await expect(page.getByTestId('car-partner-share')).toContainText('27,000.00');
  await expect(page.getByTestId('car-partner-balance')).toContainText('127,000.00');

  // He takes his money.
  await page.getByTestId('car-partner-pay-out').locator('button').click();
  await page.getByTestId('review').locator('button').click();
  await expect(page.getByTestId('preview-summary')).toContainText('سيتم صرف');
  await page.getByTestId('confirm').locator('button').click();
  await expect(page.getByTestId('car-partner-balance')).toContainText('0.00');
});
