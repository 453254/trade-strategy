import pandas as pd


def series_of(df, column=4):
    return column(df) if callable(column) else df[column]


def calculate_strategy(df, n_fast, n_slow, column=4):
    if not 0 < n_fast < n_slow:
        raise ValueError('Формат: 0 < n_fast < n_slow')

    prices = series_of(df, column)

    sma_fast = prices.rolling(window=n_fast).mean()
    sma_slow = prices.rolling(window=n_slow).mean()

    long_entry = (sma_fast > sma_slow) & (sma_fast.shift(1) <= sma_slow.shift(1))
    long_exit = (sma_fast < sma_slow) & (sma_fast.shift(1) >= sma_slow.shift(1))

    signals = pd.Series(0, index=df.index)
    signals.loc[long_entry] = 1
    signals.loc[long_exit] = -1
    return pd.DataFrame({'sma_fast': sma_fast, 'sma_slow': sma_slow, 'signal': signals})


def generate_signals(df, n_fast, n_slow, column=4) -> pd.Series:
    return calculate_strategy(df, n_fast, n_slow, column)['signal']


def executed_trades(signals, open_prices):
    orders = signals.shift(1, fill_value=0)
    orders = orders[(orders != 0) & open_prices.notna()]
    return orders[orders != orders.shift(1, fill_value=-1)]
