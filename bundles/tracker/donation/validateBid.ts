import { BidChild, DonationPostBid, TreeBid } from '@public/apiv2/APITypes';
import { APIError } from '@public/apiv2/reducers/trackerBaseApi';
import * as CurrencyUtils from '@public/util/currency';
import { sum } from '@public/util/reduce';

import { DonationFormEntry } from '@tracker/donation/validateDonation';

export const BidErrors = {
  NO_INCENTIVE: '寄付額投票を選んでください。',
  NO_CHOICE: '投票では選択肢を選んでください。',
  NO_AMOUNT: '投票金額を入力してください。',
  NO_DONATION_AMOUNT: '先に寄付金額を入力してください。',

  AMOUNT_MINIMUM: (min: number, currency: string) =>
    `金額は ${CurrencyUtils.asCurrency(min, { currency })} 以上にしてください。`,
  AMOUNT_MAXIMUM: (max: number, currency: string) =>
    `金額が残りの ${CurrencyUtils.asCurrency(max, { currency })} を超えています。`,

  NO_CUSTOM_CHOICE: '選択肢の内容を入力してください。',
  CUSTOM_CHOICE_LENGTH: (maxLength: number) => `新しい選択肢は ${maxLength} 文字以下にしてください。`,

  INVALID: '寄付額投票が一致しません。不具合として報告してください。',
  INVALID_PARENT: '親の寄付額投票が一致しません。不具合として報告してください。',
};

export default function validateBid(
  currency: string,
  newBid: DonationPostBid,
  incentive: TreeBid | null,
  donation: DonationFormEntry,
  option: BidChild | null,
): APIError | null {
  const preAllocatedTotal = donation.bids.map(b => b.amount).reduce(sum, 0);
  const remainingTotal = (donation.amount ?? 0) - preAllocatedTotal;

  const errors: Record<string, string> = {};

  if (!donation.amount) {
    errors['amount'] = BidErrors.NO_DONATION_AMOUNT;
  } else if (newBid.amount < 1) {
    errors['amount'] = BidErrors.AMOUNT_MINIMUM(1, currency);
  }
  if (donation.amount && newBid.amount > remainingTotal) {
    errors['amount'] = BidErrors.AMOUNT_MAXIMUM(remainingTotal, currency);
  }

  if ('name' in newBid) {
    if (incentive?.id === newBid.parent && incentive.bid_type === 'choice') {
      if (newBid.name.length === 0) {
        errors['new_option'] = BidErrors.NO_CUSTOM_CHOICE;
      } else if (incentive.option_max_length != null && newBid.name.length > incentive.option_max_length) {
        errors['new_option'] = BidErrors.CUSTOM_CHOICE_LENGTH(incentive.option_max_length);
      }
    } else {
      // pathological
      errors['new_option'] = BidErrors.INVALID_PARENT;
    }
  } else if (
    option
      ? option.id !== newBid.id
      : incentive?.id !== newBid.id || (incentive?.id === newBid.id && incentive.bid_type !== 'challenge')
  ) {
    // pathological
    errors['generic'] = BidErrors.INVALID;
  }

  return Object.keys(errors).length > 0
    ? {
        status: 400,
        data: errors,
      }
    : null;
}
