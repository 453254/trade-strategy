from pathlib import Path

folder = Path('data/raw')
output_file = Path('data/raw_data.csv')

csv_files = sorted(
    f for f in folder.glob('*.csv') if f.is_file() and f != output_file
)

print(len(csv_files))

with output_file.open('w', encoding='utf-8') as out:
  for file in csv_files:
    print(file.name)
    with file.open('r', encoding='utf-8') as src:
      for line in src:
        out.write(line)