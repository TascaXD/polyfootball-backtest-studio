"""Local import of Layback/normalized historical reports; no account authentication."""

import csv
import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zipfile import ZipFile

from openpyxl import load_workbook


def _key(value):
    return ''.join(c.lower() for c in unicodedata.normalize('NFKD', str(value or ''))
                   if c.isalnum() and not unicodedata.combining(c))


def _decimal(value):
    if value is None or str(value).strip() == '':
        return None
    text = str(value).strip()
    if ',' in text and '.' in text:
        if re.fullmatch(r'[+-]?\d{1,3}(?:\.\d{3})+,\d+', text):
            text = text.replace('.', '').replace(',', '.')
        elif re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+\.\d+', text):
            text = text.replace(',', '')
        else:
            return None
    elif ',' in text:
        text = text.replace(',', '.')
    try:
        number = Decimal(text)
        return number if number.is_finite() else None
    except InvalidOperation:
        return None


def _read(payload):
    if payload.startswith(b'PK'):
        with ZipFile(io.BytesIO(payload)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 150_000_000:
                raise ValueError('Planilha descompactada excede o limite de 150 MB')
        workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True, keep_links=False)
        try:
            name = next((sheet for sheet in workbook.sheetnames if _key(sheet) == 'operacoes'), None)
            if not name:
                raise ValueError('A planilha precisa conter a aba Operações')
            return list(workbook[name].values)
        finally:
            workbook.close()
    text = payload.decode('utf-8-sig')
    dialect = csv.Sniffer().sniff(text[:8192], delimiters=',;\t')
    return list(csv.reader(io.StringIO(text), dialect))


def _date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None:
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text).date().isoformat()
    except ValueError:
        for pattern in ('%d/%m/%Y', '%d/%m/%Y %H:%M', '%d/%m/%Y %H:%M:%S'):
            try:
                return datetime.strptime(text, pattern).date().isoformat()
            except ValueError:
                continue
    return None


def import_history(payload: bytes, currency: str = 'UNKNOWN') -> dict:
    if currency not in {'BRL', 'USD', 'USDC', 'UNKNOWN'}:
        raise ValueError('Moeda inválida')
    if not payload or len(payload) > 25_000_000:
        raise ValueError('Arquivo ausente ou acima de 25 MB')
    rows = _read(payload)
    if not rows:
        raise ValueError('Arquivo vazio')
    header = {_key(name): index for index, name in enumerate(rows[0])}
    if not {'netpl', 'stake'} <= header.keys():
        raise ValueError('São necessárias as colunas netPl e stake')

    def value(row, *keys):
        for key in keys:
            i = header.get(key)
            if i is not None and i < len(row) and row[i] is not None:
                return row[i]
        return None

    groups = {}
    totals = {'operations': 0, 'greens': 0, 'reds': 0, 'zeros': 0,
              'profit': Decimal(0), 'stake': Decimal(0), 'commission': Decimal(0)}
    invalid = discrepancy = missing_gross_or_fee = invalid_date = 0
    dates = []
    for row in rows[1:]:
        if not any(v is not None and v != '' for v in row):
            continue
        profit = _decimal(value(row, 'netpl'))
        stake = _decimal(value(row, 'firstbetliability', 'stake'))
        if stake is None or stake <= 0:
            stake = _decimal(value(row, 'stake'))
        fee = _decimal(value(row, 'commission'))
        gross = _decimal(value(row, 'pl'))
        if profit is None or stake is None or stake <= 0:
            invalid += 1
            continue
        if gross is None or fee is None:
            missing_gross_or_fee += 1
        elif abs(gross - fee - profit) > Decimal('0.02'):
            discrepancy += 1
        bot = str(value(row, 'nomedobot', 'bot', 'strategy') or 'Sem nome')
        timestamp = value(row, 'datadaaposta', 'date')
        if timestamp is not None:
            parsed = _date(timestamp)
            if parsed:
                dates.append(parsed)
            else:
                invalid_date += 1
        group = groups.setdefault(bot, {key: type(v)(0) for key, v in totals.items()})
        for target in (totals, group):
            target['operations'] += 1
            target['greens' if profit > 0 else 'reds' if profit < 0 else 'zeros'] += 1
            target['profit'] += profit
            target['stake'] += stake
            target['commission'] += fee or Decimal(0)

    def finish(record):
        return {**{key: float(v) if isinstance(v, Decimal) else v for key, v in record.items()},
                'yield_pct': float(record['profit'] / record['stake'] * 100) if record['stake'] else 0}

    return {'currency': currency, 'summary': finish(totals),
            'bots': [{'name': name, **finish(group)} for name, group in sorted(groups.items())],
            'invalid_rows': invalid, 'reconciliation_differences': discrepancy,
            'missing_gross_or_fee': missing_gross_or_fee,
            'invalid_date_rows': invalid_date,
            'date_range': [min(dates), max(dates)] if dates else [],
            'source': 'Relatório histórico importado; natureza real/simulada não confirmada'}
