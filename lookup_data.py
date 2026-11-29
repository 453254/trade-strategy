import pandas as pd

from load_data import read_raw

df = read_raw()

for previous, current in zip(df.index, df.index[1:]):
    difference = current - previous

    if difference != pd.Timedelta(hours=1):
        print(f'{previous} -> {current}: разница {difference}')
