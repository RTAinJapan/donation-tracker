# fork: 寄付完了ページと日本語訳のテスト
import os
import random
import unittest

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

import tracker

from . import randgen

JA_MO = os.path.join(
    os.path.dirname(tracker.__file__), 'locale', 'ja', 'LC_MESSAGES', 'django.mo'
)


class TestPayPalReturn(TestCase):
    def setUp(self):
        super().setUp()
        self.event = randgen.generate_event(random.Random(None))
        self.event.save()

    def test_without_event_redirects_to_donation(self):
        response = self.client.get(reverse('tracker:paypal_return'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'fetch(view)')

    def test_event_without_notice(self):
        response = self.client.get(
            reverse('tracker:paypal_return_event', args=(self.event.id,))
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'fetch(view)')

    def test_event_with_notice(self):
        self.event.donation_complete_notice = (
            '領収書の依頼はこちら https://example.com/receipt'
        )
        self.event.save()
        response = self.client.get(
            reverse('tracker:paypal_return_event', args=(self.event.id,))
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '領収書の依頼はこちら')
        self.assertContains(response, '<a href="https://example.com/receipt"')
        # お知らせを読めるよう、自動で移動しない
        self.assertNotContains(response, 'fetch(view)')

    def test_unknown_event(self):
        response = self.client.get(
            reverse('tracker:paypal_return_event', args=(999999,))
        )
        self.assertEqual(response.status_code, 200)

    @unittest.skipUnless(os.path.exists(JA_MO), 'ja の翻訳がコンパイルされていない')
    @override_settings(LANGUAGE_CODE='ja')
    def test_japanese(self):
        with translation.override('ja'):
            response = self.client.get(
                reverse('tracker:paypal_return'), HTTP_ACCEPT_LANGUAGE='ja'
            )
        self.assertContains(response, 'ご協力ありがとうございました')
