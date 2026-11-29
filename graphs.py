import argparse
import importlib.util
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from strategy import calculate_strategy, executed_trades, series_of

PRICE_COLUMN = 4
OPEN_COLUMN = 1
OHLC_COLUMNS = {'open': 1, 'high': 2, 'low': 3, 'close': 4}

LINE_COLOR = '#176a83'
SMA_COLORS = ('#e91e63', '#3949ab')
ENTRY_COLOR = '#2e7d32'
EXIT_COLOR = '#c62828'

AUTOSCALE_Y_JS = """
var gd = document.getElementById('{plot_id}');
var traces = gd.data;

function toArray(a) {
  if (a && a.bdata !== undefined) {
    var types = {i1: Int8Array, u1: Uint8Array, i2: Int16Array, u2: Uint16Array,
                 i4: Int32Array, u4: Uint32Array, f4: Float32Array, f8: Float64Array};
    var bin = atob(a.bdata);
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new types[a.dtype](bytes.buffer);
  }
  return a;
}

function toMs(v) {
  return Date.parse(String(v).replace(' ', 'T') + 'Z');
}

var xs = toArray(traces[0].x);
var n = xs.length;
var X = new Float64Array(n);
for (var k = 0; k < n; k++) X[k] = toMs(xs[k]);

var bands = traces.map(function (t) {
  var isCandle = t.type === 'candlestick';
  return {lows: toArray(isCandle ? t.low : t.y), highs: toArray(isCandle ? t.high : t.y)};
});

function lowerBound(t) {
  var lo = 0, hi = n;
  while (lo < hi) {
    var mid = (lo + hi) >> 1;
    if (X[mid] < t) lo = mid + 1; else hi = mid;
  }
  return lo;
}

function upperBound(t) {
  var lo = 0, hi = n;
  while (lo < hi) {
    var mid = (lo + hi) >> 1;
    if (X[mid] <= t) lo = mid + 1; else hi = mid;
  }
  return lo;
}

function fit(t0, t1) {
  var i0 = lowerBound(t0), i1 = upperBound(t1);
  if (i1 <= i0) return;
  var mn = Infinity, mx = -Infinity;
  for (var i = i0; i < i1; i++) {
    for (var b = 0; b < bands.length; b++) {
      var lo = bands[b].lows[i], hi = bands[b].highs[i];
      if (Number.isFinite(lo) && lo < mn) mn = lo;
      if (Number.isFinite(hi) && hi > mx) mx = hi;
    }
  }
  if (mn === Infinity) return;
  if (gd._fullLayout.yaxis.type === 'log') { mn = Math.log10(mn); mx = Math.log10(mx); }
  var pad = (mx - mn) * 0.05 || 0.01;
  Plotly.relayout(gd, {'yaxis.range': [mn - pad, mx + pad]});
}

gd.on('plotly_relayout', function (ev) {
  if (ev['xaxis.autorange']) {
    Plotly.relayout(gd, {'yaxis.autorange': true});
    return;
  }
  var r0, r1;
  if (ev['xaxis.range[0]'] !== undefined && ev['xaxis.range[1]'] !== undefined) {
    r0 = ev['xaxis.range[0]'];
    r1 = ev['xaxis.range[1]'];
  } else if (ev['xaxis.range']) {
    r0 = ev['xaxis.range'][0];
    r1 = ev['xaxis.range'][1];
  } else {
    return;
  }
  fit(toMs(r0), toMs(r1));
});
"""

RANGESLIDER = dict(visible=True, yaxis=dict(rangemode='auto'))

RANGESELECTOR = dict(
    buttons=[
        dict(count=1, label='1m', step='month', stepmode='backward'),
        dict(count=6, label='6m', step='month', stepmode='backward'),
        dict(count=1, label='1y', step='year', stepmode='backward'),
        dict(step='all', label='Всё'),
    ]
)

TRADE_SIDES = (
    (1, 'Вход', ENTRY_COLOR, '^', 'triangle-up'),
    (-1, 'Выход', EXIT_COLOR, 'v', 'triangle-down'),
)


def column_label(column, label):
    if label is not None:
        return label
    if callable(column):
        return column.__name__
    return 'Цена закрытия' if column == PRICE_COLUMN else f'Столбец {column}'


def execution_prices(data, column, series):
    if not callable(column) and column == PRICE_COLUMN and OPEN_COLUMN in data:
        return data[OPEN_COLUMN]
    return series


def build_frame(data, n_fast, n_slow, column, candles):
    series = series_of(data, column)
    if not isinstance(series, pd.Series):
        raise ValueError('Формула должна возвращать pandas.Series')
    strategy = calculate_strategy(data, n_fast, n_slow, column)
    observed = data['observed'] if 'observed' in data else pd.Series(True, index=data.index)
    prices = execution_prices(data, column, series)
    trades = executed_trades(strategy['signal'], prices.where(observed))

    frame = pd.DataFrame(
        {
            'value': series,
            'sma_fast': strategy['sma_fast'],
            'sma_slow': strategy['sma_slow'],
            'marker': prices,
            'trade': trades.reindex(data.index).fillna(0).astype(int),
            'observed': observed,
        }
    )

    if candles:
        if any(c not in data for c in OHLC_COLUMNS.values()):
            raise ValueError('Для свечей нужны столбцы 1-4 (open, high, low, close)')
        for name, c in OHLC_COLUMNS.items():
            frame[name] = data[c]
    return frame


def select_period(frame, start, end):
    part = frame.loc[start:end]
    part = part[part['observed']]
    if part.empty:
        raise ValueError('За указанный период нет свечей')

    part = part.copy()
    part.index = part.index.tz_localize(None)
    return part


def save_png(part, path, *, title, label, n_fast, n_slow, log):
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(part.index, part['value'], color=LINE_COLOR, linewidth=0.9, label=label)
    ax.plot(part.index, part['sma_fast'], color=SMA_COLORS[0], linewidth=1.2, label=f'SMA {n_fast}')
    ax.plot(part.index, part['sma_slow'], color=SMA_COLORS[1], linewidth=1.2, label=f'SMA {n_slow}')

    size = max(3, min(36, 5000 // max(int((part['trade'] != 0).sum()), 1)))
    for side, name, color, marker, _ in TRADE_SIDES:
        trades = part[part['trade'] == side]
        ax.scatter(
            trades.index, trades['marker'], marker=marker, color=color,
            label=name, zorder=3, s=size,
        )

    if log:
        ax.set_yscale('log')
    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    if len(part) > 1:
        ax.set_xlim(part.index[0], part.index[-1])
    ax.set_title(title, loc='left', fontweight='bold')
    ax.set_xlabel('Дата, UTC')
    ax.set_ylabel(label)
    ax.grid(True, which='both', linestyle='--', alpha=0.4)
    ax.legend()

    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def save_html(part, path, *, title, label, n_fast, n_slow, candles, log):
    x = part.index.strftime('%Y-%m-%d %H:%M:%S')

    if candles:
        main_trace = go.Candlestick(
            x=x, open=part['open'], high=part['high'], low=part['low'],
            close=part['close'], name=label,
        )
    else:
        main_trace = go.Scatter(
            x=x, y=part['value'], mode='lines', name=label,
            line=dict(color=LINE_COLOR, width=1.2),
        )
    fig = go.Figure(main_trace)

    for column, period, color in (
        ('sma_fast', n_fast, SMA_COLORS[0]),
        ('sma_slow', n_slow, SMA_COLORS[1]),
    ):
        fig.add_trace(
            go.Scatter(
                x=x, y=part[column], mode='lines', name=f'SMA {period}',
                line=dict(color=color, width=1.5),
            )
        )

    size = max(4, min(9, 1500 // max(int((part['trade'] != 0).sum()), 1)))
    for side, name, color, _, symbol in TRADE_SIDES:
        fig.add_trace(
            go.Scatter(
                x=x, y=part['marker'].where(part['trade'] == side), mode='markers',
                name=name, marker=dict(symbol=symbol, color=color, size=size),
            )
        )

    fig.update_layout(title=title, xaxis_title='Дата, UTC', yaxis_title=label, showlegend=True)
    fig.update_xaxes(type='date', rangeslider=RANGESLIDER, rangeselector=RANGESELECTOR)
    fig.update_yaxes(autorange=True)
    if log:
        fig.update_yaxes(type='log')
    fig.write_html(path, include_plotlyjs='cdn', post_script=AUTOSCALE_Y_JS)


def graph(data, start=None, end=None, n_fast=20, n_slow=50, column=4, path='graph.html',
          candles=False, log=False, label=None, title=None):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in ('.html', '.png'):
        raise ValueError('path должен заканчиваться на .html или .png')
    if candles and suffix == '.png':
        raise ValueError('Свечи доступны только в HTML')
    if candles and (callable(column) or column != PRICE_COLUMN):
        raise ValueError('Свечи строятся только по цене (column=4)')

    label = column_label(column, label)
    frame = build_frame(data, n_fast, n_slow, column, candles)
    part = select_period(frame, start, end)

    if title is None:
        title = f'BTC/USDT · {label} ({part.index[0]:%Y-%m-%d} — {part.index[-1]:%Y-%m-%d})'

    path.parent.mkdir(parents=True, exist_ok=True)
    if suffix == '.png':
        save_png(part, path, title=title, label=label, n_fast=n_fast, n_slow=n_slow, log=log)
    else:
        save_html(part, path, title=title, label=label, n_fast=n_fast, n_slow=n_slow,
                  candles=candles, log=log)
    return path


def formula_from_expression(expression):
    def formula(d):
        return eval(expression, {'pd': pd, 'np': np, 'd': d})

    formula.__name__ = expression
    return formula


def formula_from_file(spec):
    path, _, name = spec.rpartition(':')
    if not path or not name:
        raise SystemExit('Формат: --function путь/к/файлу.py:имя_функции')
    if not Path(path).is_file():
        raise SystemExit(f'Файл {path} не найден')

    module_spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    if not hasattr(module, name):
        raise SystemExit(f'В файле {path} нет функции {name}')
    return getattr(module, name)


def main():
    from load_data import file, load_data

    parser = argparse.ArgumentParser(
        description='График BTC/USDT со стратегией SMA: линия или свечи, две скользящие средние, '
                    'стрелки входа и выхода.',
        epilog=(
            'примеры:\n'
            '  python graphs.py --start 2026-01-01 --end 2026-06-01 --path a.png\n'
            '  python graphs.py --formula "d[4] * d[5]" --label "Цена x объём"\n'
            '  python graphs.py --function features.py:price_volume --path b.html'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('--start', help='начало периода, например 2026-01-01 (по умолчанию с начала данных)')
    parser.add_argument('--end', help='конец периода включительно (по умолчанию до конца данных)')
    parser.add_argument('--fast', type=int, default=20, help='период быстрой SMA (по умолчанию 20)')
    parser.add_argument('--slow', type=int, default=50, help='период медленной SMA (по умолчанию 50)')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--column', type=int,
                        help='номер столбца, по которому строить (по умолчанию 4, цена закрытия)')
    source.add_argument('--formula',
                        help='формула от таблицы d, например "d[4] * d[5]" (доступны d, pd, np)')
    source.add_argument('--function',
                        help='функция из файла в формате путь/к/файлу.py:имя_функции')
    parser.add_argument('--label', help='подпись ряда на графике')
    parser.add_argument('--path', default='graph.html',
                        help='куда сохранить, расширение .png или .html задаёт формат (по умолчанию graph.html)')
    parser.add_argument('--candles', action='store_true',
                        help='японские свечи вместо линии (только HTML и только цена)')
    parser.add_argument('--log', action='store_true', help='логарифмическая шкала по вертикали')
    args = parser.parse_args()

    if args.formula is not None:
        column = formula_from_expression(args.formula)
    elif args.function is not None:
        column = formula_from_file(args.function)
    else:
        column = PRICE_COLUMN if args.column is None else args.column

    if not file.exists():
        raise SystemExit(f'Файл {file} не найден. Сначала запустите download_data.py и combine_data.py')

    print(graph(
        load_data(True), args.start, args.end, args.fast, args.slow,
        column=column, path=args.path, candles=args.candles, log=args.log, label=args.label,
    ))


if __name__ == '__main__':
    main()
