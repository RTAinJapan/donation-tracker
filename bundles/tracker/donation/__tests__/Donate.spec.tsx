import React from 'react';
import MockAdapter from 'axios-mock-adapter';
import { Provider } from 'react-redux';
import { Route, Routes } from 'react-router-dom';
import { StaticRouter } from 'react-router-dom/server';
import { act, fireEvent, render, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import Constants, { DefaultConstants } from '@common/Constants';
import { DonationPost } from '@public/apiv2/APITypes';
import Endpoints from '@public/apiv2/Endpoints';
import HTTPUtils from '@public/apiv2/HTTPUtils';
import { setRoot } from '@public/apiv2/reducers/apiRoot';
import { trackerApi } from '@public/apiv2/reducers/trackerApi';
import { store } from '@public/apiv2/Store';

import { getFixtureMixedBidsTree } from '@spec/fixtures/bid';
import { getFixturePagedEvent } from '@spec/fixtures/event';
import { waitForSpinner } from '@spec/helpers/rtl';

import Donate from '../components/Donate';

const eventId = 2;

const renderDonate = async () => {
  const rendered = render(
    <Constants.Provider value={{ ...DefaultConstants, PAYPAL_MAXIMUM_AMOUNT: 1000 }}>
      <Provider store={store}>
        <StaticRouter location={`/donate/${eventId}`}>
          <Routes>
            <Route path="/donate/:eventId" element={<Donate />} />
          </Routes>
        </StaticRouter>
      </Provider>
    </Constants.Provider>,
  );
  const getAddIncentivesButton = () => rendered.getByTestId('addincentives-button') as HTMLButtonElement;
  const getSubmitButton = () => rendered.getByTestId('donation-submit') as HTMLButtonElement;
  const getSubmitBidButton = () => rendered.getByTestId('incentiveBidForm-submitBid') as HTMLButtonElement;

  const submitForm = async (mock: MockAdapter, payload: Partial<DonationPost>) => {
    // TODO: filling in the bid amount doesn't seem to be getting picked up by ReactNumeric even with userEvent
    expect(getSubmitButton().disabled).toBe(false);

    expect(HTMLFormElement.prototype.submit).not.toHaveBeenCalled();

    await act(() => fireEvent.click(getSubmitButton()));

    expect(mock.history.post.length).toBe(1);
    const post = mock.history.post[0];
    expect(post?.url).toEqual('/' + Endpoints.DONATE);
    expect(JSON.parse(post?.data)).toEqual(jasmine.objectContaining({ event: eventId, ...payload }));
    expect(HTMLFormElement.prototype.submit).toHaveBeenCalled();
  };

  const fillField = async (fieldLabel: string | RegExp, value: string) => {
    const input = rendered.getByLabelText(fieldLabel);
    await act(() => userEvent.type(input, value));
  };

  const addIncentive = async () => {
    await act(() => fireEvent.click(getAddIncentivesButton()));
  };

  const fillBid = async (
    incentiveId: string | number | undefined,
    bid: { choiceId?: string; amount?: number; custom?: string },
  ) => {
    expect(incentiveId).toBeDefined();
    await act(() => fireEvent.click(rendered.getByTestId(`incentiveform-incentive-${incentiveId}`)));
    if (bid.amount != null) {
      await fillField('寄付額投票に加える金額', bid.amount.toString());
    }

    if (bid.custom != null) {
      await act(() => fireEvent.click(rendered.getByTestId('incentiveBidNewOption')));
      await act(() =>
        fireEvent.change(rendered.getByTestId('incentiveBidCustomOption'), { target: { value: bid.custom } }),
      );
    }
  };

  const submitBid = async () => {
    const button = getSubmitBidButton();
    await act(() => fireEvent.click(button));
  };

  const removeBid = async (incentiveId: string) => {
    const button = rendered.getByTestId(`donationbid-remove-${incentiveId}`);
    await act(() => fireEvent.click(button));
  };

  await waitForSpinner(rendered);

  await waitFor(() => expect(rendered.findByLabelText('メールアドレス')).not.toBeNull());

  await waitForSpinner(rendered);

  return {
    ...rendered,
    getSubmitButton,
    getSubmitBidButton,
    submitForm,
    getAddIncentivesButton,
    fillField,
    addIncentive,
    fillBid,
    submitBid,
    removeBid,
  };
};

describe('Donate', () => {
  let mock: MockAdapter;
  let bids: ReturnType<typeof getFixtureMixedBidsTree>;
  let confirm_url: string;

  beforeAll(() => {
    mock = new MockAdapter(HTTPUtils.getInstance(), { onNoMatch: 'throwException' });
    confirm_url = `//${window.location.host}/paypal_confirm`;
  });

  beforeEach(() => {
    bids = getFixtureMixedBidsTree();
    store.dispatch(setRoot({ root: '//testserver/', limit: 500, csrfToken: 'deadbeef' }));
    store.dispatch(trackerApi.util.resetApiState());
    mock.reset();
    mock.onGet('//testserver/' + Endpoints.EVENTS).reply(() => [200, getFixturePagedEvent({ id: eventId })]);
    mock.onGet('//testserver/' + Endpoints.BIDS({ eventId: 2, feed: 'open', tree: true })).reply(() => [200, bids]);
    mock.onPost('//testserver/' + Endpoints.DONATE).reply(() => [200, { confirm_url }]);
    spyOn(HTMLFormElement.prototype, 'submit');
  });

  afterAll(() => {
    mock.restore();
  });

  it('is not submittable by default', async () => {
    const { getSubmitButton } = await renderDonate();

    expect(getSubmitButton().disabled).toBe(true);
  });

  it('is submittable with just an amount set', async () => {
    const { submitForm, fillField, container } = await renderDonate();
    await fillField('金額', '10');
    await submitForm(mock, { amount: 10, requested_email: '', comment: '', requested_alias: '' });
    expect(container.querySelector('form')?.action).toMatch(confirm_url);
  });

  it('is submittable with no alias set', async () => {
    const { submitForm, fillField } = await renderDonate();
    await fillField('メールアドレス', 'someone@example.com');
    await fillField('金額', '10');
    await submitForm(mock, {
      amount: 10,
      requested_email: 'someone@example.com',
      comment: '',
      requested_alias: '',
    });
  });

  it('is submittable with all donation fields filled out', async () => {
    const { submitForm, fillField } = await renderDonate();
    await fillField('ニックネームなど', 'my name');
    await fillField('メールアドレス', 'someone@example.com');
    await fillField('金額', '10');
    await fillField('寄付にコメントを残しますか？', 'got a comment here');
    await submitForm(mock, {
      amount: 10,
      requested_email: 'someone@example.com',
      comment: 'got a comment here',
      requested_alias: 'my name',
    });
  });

  describe('adding incentives', () => {
    it('shows the incentive list before an amount is set', async () => {
      const { getByTestId, queryByTestId } = await renderDonate();
      expect(queryByTestId('addincentives-button')).toBeNull();
      bids.results.forEach(b => expect(getByTestId(`incentiveform-incentive-${b.id}`)).not.toBeNull());
    });

    it('cannot add a bid until an amount is set', async () => {
      const { fillField, fillBid, getSubmitBidButton, submitBid, submitForm } = await renderDonate();
      const challengeId = bids.results.find(b => b.bid_type === 'challenge')?.id;

      await fillBid(challengeId, {});
      expect(getSubmitBidButton().disabled).toBe(true);

      await fillField('金額', '10');
      expect(getSubmitBidButton().disabled).toBe(false);
      await submitBid();

      await submitForm(mock, { bids: [{ id: challengeId!, amount: 10 }] });
    });

    it('closes the list after adding a bid', async () => {
      const { fillField, fillBid, getAddIncentivesButton, submitBid, removeBid, addIncentive, getByTestId } =
        await renderDonate();
      const challengeId = bids.results.find(b => b.bid_type === 'challenge')?.id;

      await fillField('金額', '10');
      await fillBid(challengeId, {});
      await submitBid();
      expect(getAddIncentivesButton().disabled).toBe(true);

      await removeBid(`${challengeId}`);
      expect(getAddIncentivesButton().disabled).toBe(false);
      await addIncentive();
      expect(getByTestId(`incentiveform-incentive-${challengeId}`)).not.toBeNull();
    });

    it('does not affect form submittability', async () => {
      const { getSubmitButton, fillField } = await renderDonate();
      await fillField('金額', '10');

      expect(getSubmitButton().disabled).toBe(false);
    });

    it('works with a valid bid', async () => {
      const { fillField, fillBid, submitBid, submitForm } = await renderDonate();
      await fillField('金額', '10');

      const challengeId = bids.results.find(b => b.bid_type === 'challenge')?.id;

      await fillBid(challengeId, { amount: 4.2 });
      await submitBid();

      // FIXME: amount change not getting picked up by ReactNumeric in test environment
      await submitForm(mock, { bids: [{ id: challengeId!, amount: 10 }] });
    });

    it('works with a custom bid option', async () => {
      const { fillField, fillBid, submitBid, submitForm } = await renderDonate();
      await fillField('金額', '10');

      const choiceId = bids.results.find(b => b.bid_type === 'choice')?.id;

      await fillBid(choiceId, { choiceId: '3', amount: 3.7, custom: 'idk' });
      await submitBid();

      // FIXME: amount change not getting picked up by ReactNumeric in test environment
      await submitForm(mock, { bids: [{ parent: choiceId!, amount: 10, name: 'idk' }] });
    });

    it('can remove added bids', async () => {
      const { fillField, fillBid, getSubmitButton, submitBid, removeBid } = await renderDonate();
      await fillField('金額', '10');

      await fillBid('122', { choiceId: '3', amount: 3.7, custom: 'idk' });
      await submitBid();

      await removeBid('122-custom');

      expect(getSubmitButton().disabled).toBe(false);
    });
  });
});
