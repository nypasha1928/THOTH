"""Read-only volatility measurements using completed five-minute candles."""

from math import isfinite, sqrt
from statistics import median

STEP = 300
ATR_PERIOD = 14
BASELINE = 288


def measure(rows, now):
    closed = [row for row in rows if row['time'] + STEP <= now][-BASELINE - ATR_PERIOD - 3:]
    if (len(closed) < BASELINE + ATR_PERIOD + 2
            or now - (closed[-1]['time'] + STEP) >= 2 * STEP
            or any(b['time'] - a['time'] != STEP for a, b in zip(closed, closed[1:]))):
        return {'status': 'unavailable', 'as_of': closed[-1]['time'] + STEP if closed else None}
    if any(not all(isfinite(r[key]) and r[key] > 0 for key in ('high', 'low', 'close'))
           or not r['low'] <= r['close'] <= r['high'] for r in closed):
        return {'status': 'unavailable', 'as_of': closed[-1]['time'] + STEP}

    ranges = [max(b['high'] - b['low'], abs(b['high'] - a['close']), abs(b['low'] - a['close']))
              for a, b in zip(closed, closed[1:])]
    atr = sum(ranges[:ATR_PERIOD]) / ATR_PERIOD
    readings = [(atr, 100 * atr / closed[ATR_PERIOD]['close'])]
    for index in range(ATR_PERIOD, len(ranges)):
        atr = (atr * (ATR_PERIOD - 1) + ranges[index]) / ATR_PERIOD
        readings.append((atr, 100 * atr / closed[index + 1]['close']))

    def classify(index):
        value = readings[index][1]
        baseline = median(row[1] for row in readings[max(0, index - BASELINE):index])
        if not baseline:
            return 'unavailable'
        return 'high' if value >= 1.5 * baseline else 'low' if value <= .75 * baseline else 'normal'

    return {'status': classify(len(readings) - 1), 'previous_status': classify(len(readings) - 2),
            'atr': atr, 'atr_pct': readings[-1][1], 'as_of': closed[-1]['time'] + STEP,
            'close': closed[-1]['close']}


def event_windows(rows, release, now):
    by_time = {row['time']: row for row in rows}
    windows = []
    for name, start, end in [('pre60', release - 3600, release),
                             ('post15', release, release + 900),
                             ('post60', release, release + 3600)]:
        window = dict(name=name, status='pending')
        if now >= start + STEP:
            stamps = range(start, min(end, int(now) // STEP * STEP), STEP)
            candles = [by_time.get(stamp) for stamp in stamps]
            if any(row is None for row in candles):
                window['status'] = 'unavailable'
            elif candles:
                first = candles[0]['open']
                values = [first] + [row['close'] for row in candles]
                if all(isfinite(price) and price > 0 for price in values):
                    window.update(status='complete' if now >= end else 'in_progress',
                                  range_pct=100 * (max(r['high'] for r in candles) -
                                                   min(r['low'] for r in candles)) / first,
                                  change_pct=100 * (values[-1] / first - 1),
                                  realized_pct=100 * sqrt(sum((b / a - 1) ** 2 for a, b in zip(values, values[1:]))))
                else:
                    window['status'] = 'unavailable'
        windows.append(window)
    return windows
