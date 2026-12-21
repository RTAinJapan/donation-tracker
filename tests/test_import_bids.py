import os
import tempfile
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase

from tracker import models

from .util import today_noon

HEADER = (
    'ゲーム - カテゴリ\t寄付額投票案（複数OK）\t採用要否\t達成額目安？\t'
    '選択肢（改行区切り）\t選択肢説明（改行区切り）\tName\tDescription\tShort description\n'
)


class TestImportBids(TestCase):
    def setUp(self):
        self.event = models.Event.objects.create(short='test', datetime=today_noon)
        self.other_event = models.Event.objects.create(
            short='other', datetime=today_noon
        )
        self.zelda = self.make_run(self.event, 'ゼルダの伝説 スカイウォードソード', 1)
        self.civ = self.make_run(self.event, 'Civilization VII', 2)
        self.forklift = self.make_run(self.event, 'Do You even Forklift?', 3)
        self.other_run = self.make_run(self.other_event, 'Other', 1)

    def make_run(self, event, name, order):
        return models.SpeedRun.objects.create(
            event=event,
            name=name,
            category='Any%',
            run_time='1:00:00',
            setup_time='0:05:00',
            order=order,
        )

    def write(self, body, suffix='.tsv'):
        fd, path = tempfile.mkstemp(suffix=suffix)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(body)
        self.addCleanup(os.unlink, path)
        return path

    def run_command(self, path, *args):
        out, err = StringIO(), StringIO()
        call_command('import_bids', path, *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def sample(self):
        # スプレッドシートからコピーした形式に合わせたサンプル
        return self.write(
            HEADER
            + f'ゼルダの伝説 スカイウォードソード - Any% - {self.zelda.id}\t"・ファイル名の自由入力\n1～8文字"\t自由入力\t\t\t\t'
            'ファイル名の選択\t"主人公名になる、ファイル名を何にしますか？\n（1～8文字）"\t"ファイル名を何にしますか？"\n'
            + f'Civilization VII - Vanilla,ScienceVictory,AntiquityStart,Deity - {self.civ.id}\t案\t選択肢\t\t'
            '"孔子\n卑弥呼\nイブン・バットゥータ\nパチャクテク"\t"中国の思想家\n邪馬台国の女王\n14世紀の旅行家\nインカ帝国の創始者"\t'
            '使用する指導者\t指導者をどれにしますか？\t指導者をどれにしますか？\n'
            + f'Do You even Forklift? - Any% - {self.forklift.id}\t案\t目標額\t\t\t\t'
            'All Levels に変更\t目標額達成で変更します。\t目標額達成で変更します。\n'
            + f'Do You even Forklift? - Any% - {self.forklift.id}\t不採用の案\t\t\t\t\t\t\t\n'
        )

    def test_sample_sheet(self):
        out, _ = self.run_command(self.sample())
        self.assertIn('作成 3 件', out)
        self.assertIn('対象外 1 件', out)

        free = models.Bid.objects.get(name='ファイル名の選択')
        self.assertEqual(free.speedrun, self.zelda)
        self.assertEqual(free.event, self.event)
        self.assertTrue(free.allowuseroptions)
        self.assertFalse(free.istarget)
        self.assertEqual(free.state, 'HIDDEN')
        self.assertEqual(
            free.description, '主人公名になる、ファイル名を何にしますか？\n（1～8文字）'
        )
        self.assertEqual(free.shortdescription, 'ファイル名を何にしますか？')
        self.assertFalse(free.get_children().exists())

        choice = models.Bid.objects.get(name='使用する指導者')
        self.assertEqual(choice.speedrun, self.civ)
        self.assertFalse(choice.istarget)
        self.assertFalse(choice.allowuseroptions)
        self.assertEqual(
            sorted(
                (c.name, c.description, c.istarget, c.state)
                for c in choice.get_children()
            ),
            sorted(
                [
                    ('孔子', '中国の思想家', True, 'HIDDEN'),
                    ('卑弥呼', '邪馬台国の女王', True, 'HIDDEN'),
                    ('イブン・バットゥータ', '14世紀の旅行家', True, 'HIDDEN'),
                    ('パチャクテク', 'インカ帝国の創始者', True, 'HIDDEN'),
                ]
            ),
        )

        goal = models.Bid.objects.get(name='All Levels に変更')
        self.assertEqual(goal.speedrun, self.forklift)
        self.assertTrue(goal.istarget)
        self.assertIsNone(goal.goal)
        self.assertIsNone(goal.parent)

    def test_dry_run_writes_nothing(self):
        out, _ = self.run_command(self.sample(), '--dry-run')
        self.assertIn('dry-run', out)
        self.assertIn('作成 3 件', out)
        self.assertFalse(models.Bid.objects.exists())

    def test_rerun_skips_existing(self):
        path = self.sample()
        self.run_command(path)
        count = models.Bid.objects.count()
        out, _ = self.run_command(path)
        self.assertIn('作成 0 件', out)
        self.assertIn('既存のためスキップ 3 件', out)
        self.assertEqual(models.Bid.objects.count(), count)

    def test_any_error_rolls_back_everything(self):
        path = self.write(
            HEADER
            + f'X - Any% - {self.forklift.id}\t\t目標額\t\t\t\tok\t\t\n'
            + 'なにか - 99999\t\t目標額\t\t\t\t存在しない\t\t\n'
            + f'X - Any% - {self.civ.id}\t\t選択肢\t\t"a\nb"\t"説明"\tx\t\t\n'
            + f'X - Any% - {self.civ.id}\t\t選択肢\t\t\t\ty\t\t\n'
            + 'IDなし\t\t目標額\t\t\t\tz\t\t\n'
        )
        err = StringIO()
        with self.assertRaises(CommandError):
            call_command('import_bids', path, stdout=StringIO(), stderr=err)
        err = err.getvalue()
        self.assertIn('3 行目', err)
        self.assertIn('99999', err)
        self.assertIn('4 行目', err)  # 選択肢と説明の数が違う
        self.assertIn('6 行目', err)  # 選択肢が空
        self.assertIn('7 行目', err)  # ID が読めない
        self.assertNotIn('2 行目', err)
        self.assertFalse(models.Bid.objects.exists())

    def test_event_mismatch(self):
        path = self.write(
            HEADER + f'X - Any% - {self.other_run.id}\t\t目標額\t\t\t\tx\t\t\n'
        )
        with self.assertRaises(CommandError):
            call_command(
                'import_bids',
                path,
                '--event',
                'test',
                stdout=StringIO(),
                stderr=StringIO(),
            )
        self.assertFalse(models.Bid.objects.exists())

    def test_state_option(self):
        self.run_command(self.sample(), '--state', 'OPENED')
        self.assertEqual(
            set(models.Bid.objects.values_list('state', flat=True)), {'OPENED'}
        )

    def test_csv_and_custom_columns(self):
        path = self.write(
            'type,game,Name\n' f'目標額,X - Any% - {self.forklift.id},目隠し\n',
            suffix='.csv',
        )
        self.run_command(path, '--type-column', 'type', '--run-column', 'game')
        self.assertEqual(models.Bid.objects.get().name, '目隠し')

    def test_missing_column(self):
        path = self.write('Name\nx\n')
        with self.assertRaises(CommandError):
            self.run_command(path)

    def test_stdin(self):
        with open(self.sample(), encoding='utf-8') as f:
            text = f.read()
        with mock.patch('sys.stdin', StringIO(text)):
            out, _ = self.run_command('-')
        self.assertIn('作成 3 件', out)
