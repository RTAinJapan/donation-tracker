import csv
import io
import re
import sys
import urllib.request

from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.db import transaction

import tracker.commandutil as commandutil
from tracker import models

# 形式名 -> 取り込み方
#   choice:   親の投票 + 選択肢の子
#   freeform: 親の投票（寄付者が選択肢を自由入力できる）+ 選択肢があれば子
#   goal:     目標額形式の投票 1 件（目標額は tracker 上で設定する）
# これ以外の形式名（空欄や不採用など）の行は取り込まずにスキップする
TYPE_CHOICE = 'choice'
TYPE_FREEFORM = 'freeform'
TYPE_GOAL = 'goal'
TYPES = {
    '選択肢': TYPE_CHOICE,
    '自由入力': TYPE_FREEFORM,
    '目標額': TYPE_GOAL,
}

RUN_ID_PATTERN = re.compile(r'(?:^|\s)-\s*(\d+)\s*$')


class DryRunRollback(Exception):
    pass


class RowError(Exception):
    pass


def split_lines(value):
    return [line.strip() for line in (value or '').splitlines() if line.strip()]


def parse_run_id(value):
    match = RUN_ID_PATTERN.search(value or '')
    if not match:
        raise RowError(f'ラン ID が読み取れません: {value!r}')
    return int(match.group(1))


def format_validation_error(e):
    if hasattr(e, 'message_dict'):
        return '; '.join(
            f'{field}: {" ".join(messages)}'
            for field, messages in e.message_dict.items()
        )
    return ' '.join(e.messages)


class Command(commandutil.TrackerCommand):
    help = (
        'スプレッドシートから書き出した TSV/CSV を読み込んで投票（Bid）を作成する。'
        ' 1 行が 1 つの投票で、形式「選択肢」は親の投票と選択肢、'
        '「自由入力」は自由入力を許す親の投票、「目標額」は目標額形式の投票になる。'
        ' 目標額は取り込まないので、tracker の管理画面で設定する。'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            'path',
            help='TSV/CSV ファイルのパス、- で標準入力、または http(s) の URL'
            '（Google スプレッドシートの export?format=tsv など）',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='検証と表示だけ行い、データベースには書き込まない',
        )
        parser.add_argument(
            '--event',
            help='ランがこのイベント（short または id）に属することを確認する',
        )
        parser.add_argument(
            '--state',
            choices=models.Bid.TOP_LEVEL_STATES,
            default='HIDDEN',
            help='作成する投票の状態（既定: HIDDEN）',
        )
        parser.add_argument(
            '--delimiter',
            help='区切り文字。省略時は拡張子 .csv ならカンマ、それ以外はタブ',
        )
        parser.add_argument('--type-column', default='採用要否')
        parser.add_argument('--run-column', default='ゲーム - カテゴリ')
        parser.add_argument('--options-column', default='選択肢（改行区切り）')
        parser.add_argument(
            '--option-descriptions-column', default='選択肢説明（改行区切り）'
        )
        parser.add_argument('--name-column', default='Name')
        parser.add_argument('--description-column', default='Description')
        parser.add_argument('--short-description-column', default='Short description')

    def handle(self, *args, **options):
        super().handle(*args, **options)
        self.options = options

        event = None
        if options['event']:
            event = (
                models.Event.objects.filter(short=options['event']).first()
                if not options['event'].isdigit()
                else models.Event.objects.filter(pk=int(options['event'])).first()
            )
            if event is None:
                raise CommandError(f'イベントが見つかりません: {options["event"]}')
        self.event = event

        rows = self.read_rows(options['path'], options['delimiter'])

        errors = []
        self.created = 0
        self.skipped = 0
        self.not_adopted = 0
        try:
            with transaction.atomic():
                for line_no, row in rows:
                    try:
                        with transaction.atomic():
                            self.import_row(row)
                    except RowError as e:
                        errors.append(f'{line_no} 行目: {e}')
                    except ValidationError as e:
                        errors.append(f'{line_no} 行目: {format_validation_error(e)}')
                if errors or options['dry_run']:
                    raise DryRunRollback
        except DryRunRollback:
            pass

        for error in errors:
            self.stderr.write(error)
        summary = (
            f'作成 {self.created} 件, 既存のためスキップ {self.skipped} 件, '
            f'対象外 {self.not_adopted} 件'
        )
        if errors:
            raise CommandError(
                f'{len(errors)} 行でエラーがあったため何も書き込んでいません ({summary})'
            )
        if options['dry_run']:
            self.stdout.write(f'dry-run のため書き込んでいません ({summary})')
        else:
            self.stdout.write(f'取り込み完了 ({summary})')

    def read_rows(self, path, delimiter):
        if delimiter is None:
            delimiter = (
                ',' if path.lower().endswith('.csv') or 'format=csv' in path else '\t'
            )
        if path == '-':
            text = sys.stdin.read()
        elif re.match(r'https?://', path):
            with urllib.request.urlopen(path) as response:
                text = response.read().decode('utf-8-sig')
        else:
            with open(path, newline='', encoding='utf-8-sig') as f:
                text = f.read()
        text = text.lstrip('\ufeff')
        reader = csv.DictReader(io.StringIO(text, newline=''), delimiter=delimiter)
        headers = [h.strip() for h in reader.fieldnames or []]
        reader.fieldnames = headers
        required = [
            self.options['type_column'],
            self.options['run_column'],
            self.options['name_column'],
        ]
        missing = [c for c in required if c not in headers]
        if missing:
            raise CommandError(
                f'列が見つかりません: {", ".join(missing)} (見出し: {", ".join(headers)})'
            )
        # line_num は改行を含むセルで進むので、行の開始位置を記録する
        rows = []
        start = 2
        for row in reader:
            rows.append((start, row))
            start = reader.line_num + 1
        return rows

    def cell(self, row, column_option):
        return (row.get(self.options[column_option]) or '').strip()

    def import_row(self, row):
        name = self.cell(row, 'name_column')
        type_name = self.cell(row, 'type_column')
        kind = TYPES.get(type_name)
        if kind is None:
            if any((v or '').strip() for v in row.values() if isinstance(v, str)):
                self.not_adopted += 1
                self.message(
                    f'取り込み対象外（{self.options["type_column"]}: {type_name or "空欄"}）: '
                    f'{self.cell(row, "run_column")} / {name}',
                    1,
                )
            return
        if not name:
            raise RowError('Name が空です')

        run_id = parse_run_id(self.cell(row, 'run_column'))
        run = models.SpeedRun.objects.filter(pk=run_id).select_related('event').first()
        if run is None:
            raise RowError(f'ラン ID {run_id} が見つかりません')
        if self.event and run.event_id != self.event.id:
            raise RowError(
                f'ラン ID {run_id} ({run.name}) はイベント {self.event.short} のランではありません'
            )

        if models.Bid.objects.filter(
            speedrun=run, parent=None, name__iexact=name
        ).exists():
            self.skipped += 1
            self.message(f'スキップ（既にあります）: {run.name} / {name}', 1)
            return

        bid = models.Bid(
            speedrun=run,
            event=run.event,
            name=name,
            description=self.cell(row, 'description_column'),
            shortdescription=self.cell(row, 'short_description_column'),
            state=self.options['state'],
        )

        if kind == TYPE_GOAL:
            bid.istarget = True
            bid.full_clean()
            bid.save()
            self.created += 1
            self.message(f'目標額: {run.name} / {name}', 1)
            return

        option_names = split_lines(self.cell(row, 'options_column'))
        option_descriptions = split_lines(self.cell(row, 'option_descriptions_column'))
        if kind == TYPE_CHOICE and not option_names:
            raise RowError('選択肢が空です')
        if option_descriptions and len(option_descriptions) != len(option_names):
            raise RowError(
                f'選択肢 ({len(option_names)} 個) と選択肢説明 ({len(option_descriptions)} 個) の数が合いません'
            )
        bid.istarget = False
        bid.allowuseroptions = kind == TYPE_FREEFORM
        bid.full_clean()
        bid.save()
        for i, option_name in enumerate(option_names):
            option = models.Bid(
                parent=bid,
                speedrun=run,
                event=run.event,
                name=option_name,
                description=option_descriptions[i] if option_descriptions else '',
                state=bid.state,
                istarget=True,
            )
            option.full_clean()
            option.save()
        self.created += 1
        self.message(
            f'{"自由入力" if kind == TYPE_FREEFORM else "選択肢"}: {run.name} / {name}'
            + (f' ({", ".join(option_names)})' if option_names else ''),
            1,
        )
