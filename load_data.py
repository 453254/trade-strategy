from pathlib import Path
import pandas as pd

file = Path('data/raw_data.csv')

# data[0] == begin time (datetime, UTC)
# data[1] == open price
# data[2] == max price
# data[3] == low price
# data[4] == close price
# data[5] == volume (btc)
# ------------------------
# data[6] == end time (datetime, UTC)
# data[7] == volume (usdt)
# data[8] == amount
# data[9] == Объём покупок по рыночным ордерам в BTC
# data[10] == Объём покупок по рыночным ордерам в USDT
# data[11] == 0 (служебный)

PRICE_COLUMNS = [1, 2, 3, 4, 5]


def read_raw(path=file):
    column_types = {
        i: 'int64' if i in (0, 6, 8, 11) else 'float64'
        for i in range(12)
    }

    df = pd.read_csv(path, header=None, dtype=column_types, encoding='utf-8')

    for column in (0, 6):
        timestamps = df[column]
        microseconds = timestamps.where(timestamps >= 10**15, timestamps * 1000)
        df[column] = pd.to_datetime(microseconds, unit='us', utc=True)
    # часть данных у бинанса в милисеках, часть - в микро, по историческим причинам,
    # все приведено в микросекунды

    df = df.set_index(0).sort_index(kind='stable')
    df = df[~df.index.duplicated(keep='first')]
    df.index.name = 'timestamp'
    return df


def fill_gaps(df):
    filled = df.asfreq('h', method='ffill')
    filled['observed'] = filled.index.isin(df.index)
    return filled


def print_gap_report(df, filled):
    missing_hours = len(filled.index.difference(df.index))
    gaps = (df.index[1:] - df.index[:-1] > pd.Timedelta(hours=1)).sum()
    print(f'Исходно данных (строк): {len(df)}, после fill-forward: {len(filled)}')
    print(f'{df.index.min():%Y-%m-%d %H:%M} — {df.index.max():%Y-%m-%d %H:%M}')
    print(f'Пропущено часов: {missing_hours}, разрывов: {gaps}')


def load_data(flag: bool = False):
    df = read_raw()[PRICE_COLUMNS]
    filled = fill_gaps(df)

    if flag:
        print_gap_report(df, filled)

    return filled


if __name__ == "__main__":
    load_data(True)
