import validator from 'validator';

import { DonationPost } from '@public/apiv2/APITypes';
import { Event } from '@public/apiv2/Models';
import { APIError } from '@public/apiv2/reducers/trackerBaseApi';
import * as CurrencyUtils from '@public/util/currency';
import { sum } from '@public/util/reduce';

export const DonationErrors = {
  NO_AMOUNT: '寄付額が設定されていません。',

  AMOUNT_MINIMUM: (min: number, currency: string) =>
    `寄付額は最低金額の ${CurrencyUtils.asCurrency(min, { currency })} 以上にしてください。`,
  AMOUNT_MAXIMUM: (max: number, currency: string) =>
    `寄付額は最高金額の ${CurrencyUtils.asCurrency(max, { currency })} 以下にしてください。`,

  BID_SUM_EXCEEDS_TOTAL: 'インセンティブへの金額の合計が寄付額を超えています。',

  INVALID_EMAIL: 'メールアドレスが正しくありません。',

  DUPLICATE_BID_ASSIGNMENT: '同じインセンティブには 1 回しか加えられません。',
};

function sortBid(a: DonationFormEntry['bids'][0], b: DonationFormEntry['bids'][0]) {
  if ('parent' in a && !('parent' in b)) {
    return -1;
  } else if (!('parent' in a) && 'parent' in b) {
    return 1;
  } else if ('parent' in a && 'parent' in b) {
    const c = a.parent - b.parent;
    if (c !== 0) return c;
    return a.name.localeCompare(b.name);
  } else if ('id' in a && 'id' in b) {
    return a.id - b.id;
  } else {
    throw new Error('not sure how we got here');
  }
}

export type DonationFormEntry = Omit<DonationPost, 'amount' | 'event'> & { amount?: number };

export default function validateDonation(event: Event, donation: DonationFormEntry, maximum: number): APIError | null {
  const sumOfBids = donation.bids.map(b => b.amount).reduce(sum, 0);
  const errors: Record<string, string> = {};

  const bids = donation.bids.toSorted(sortBid);

  bids.forEach((b, i) => {
    if (i > 0) {
      const a = bids[i - 1];
      if (
        ('id' in a && 'id' in b && a.id === b.id) ||
        ('parent' in a && 'parent' in b && a.parent === b.parent && a.name === b.name)
      ) {
        errors['bids'] = DonationErrors.DUPLICATE_BID_ASSIGNMENT;
      }
    }
  });

  if (donation.amount == null) {
    errors['amount'] = DonationErrors.NO_AMOUNT;
  } else if (donation.amount < event.minimumdonation) {
    errors['amount'] = DonationErrors.AMOUNT_MINIMUM(event.minimumdonation, event.paypalcurrency);
  } else if (donation.amount > maximum) {
    errors['amount'] = DonationErrors.AMOUNT_MAXIMUM(maximum, event.paypalcurrency);
  }

  if (donation.amount != null && sumOfBids > donation.amount) {
    errors['bids'] = DonationErrors.BID_SUM_EXCEEDS_TOTAL;
  }

  if (donation.requested_email !== '' && !validator.isEmail(donation.requested_email)) {
    errors['email'] = DonationErrors.INVALID_EMAIL;
  }

  return Object.keys(errors).length
    ? {
        status: 400,
        data: errors,
      }
    : null;
}
