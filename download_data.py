from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

PREFIX = "data/spot/daily/klines/BTCUSDT/1h/"
BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
OUT = Path(__file__).resolve().parent / "data" / "raw"
WORKERS = 8
ATTEMPTS = 5


def fetch(url):
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urlopen(url, timeout=60) as response:
                return response.read()
        except (OSError, IncompleteRead) as error:
            if attempt == ATTEMPTS:
                raise
            delay = 2 ** attempt
            print(f"Повтор {attempt + 1}/{ATTEMPTS} через {delay} с: {url} ({error})", flush=True)
            sleep(delay)


def download(key):
    if not key.endswith(".zip"):
        return True
    name = Path(key).name
    destination = OUT / name.replace(".zip", ".csv")
    if destination.exists() and destination.stat().st_size > 0:
        return True

    print(f"Скачиваю {name}", flush=True)
    try:
        with ZipFile(BytesIO(fetch(f"https://data.binance.vision/{key}"))) as archive:
            content = archive.read(destination.name)
        temporary = destination.with_suffix(".csv.part")
        temporary.write_bytes(content)
        temporary.replace(destination)
        return True
    except (OSError, IncompleteRead, BadZipFile, KeyError) as error:
        print(f"Не удалось скачать {name}: {error}", flush=True)
        return False


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    existing = {path.stem for path in OUT.glob("*.csv") if path.stat().st_size > 0}
    print(f"Найдено готовых CSV: {len(existing)}. Скачиваю только недостающие.", flush=True)
    marker = ""
    failed = 0

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        while True:
            query = urlencode({"prefix": PREFIX, "marker": marker})
            try:
                page = ET.fromstring(fetch(f"{BUCKET}?{query}"))
            except (OSError, IncompleteRead, ET.ParseError) as error:
                print(f"Не удалось получить список файлов: {error}. Запустите скрипт ещё раз.")
                return 1

            keys = [node.text for node in page.findall("{*}Contents/{*}Key")]
            pending = [key for key in keys if key.endswith(".zip") and Path(key).stem not in existing]
            failed += sum(not ok for ok in pool.map(download, pending))

            if page.findtext("{*}IsTruncated") != "true":
                break
            marker = keys[-1]

    print(f"done: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
