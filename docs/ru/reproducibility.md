# Воспроизводимость

## Окружение

Кодек и основные тесты:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

Для экспериментов версии закреплены (Python 3.13 или 3.14):

```bash
pip install -r requirements-bench.txt
cargo build --release --locked --manifest-path rust/Cargo.toml
for c in tczp ts1 speed levels; do cargo build --release --locked --manifest-path experiments/$c/rust/Cargo.toml; done
```

`requirements-virtual.txt` — отдельное окружение для библиотеки Virtual. N1 и N2 получают путь к его интерпретатору через `--vp`.

## Тесты

```bash
python -m unittest tests.test_tcz tests.test_rust tests.test_round_zero tests.test_telemetry_bench
python -m unittest discover -s tests/experiments -t . -p "test_*.py"
```

Тесты, которым нужна программа на Rust, пропускаются, если она не собрана.

## Проверка размеров примерно за минуту

Скачайте файлы из `docs/results/n1/candidates.json` в папку под именами `<ID>.dat`. Достаточно маленьких:

```bash
mkdir -p inputs
curl -L -o inputs/uci360.dat https://archive.ics.uci.edu/static/public/360/air+quality.zip
curl -L -o inputs/uci551.dat "https://archive.ics.uci.edu/static/public/551/gas+turbine+co+and+nox+emission+data+set.zip"
python -m experiments.ablation.check_sizes inputs --only uci360 uci551 white walk
```

Команда проверяет SHA-256 входов, кодирует тестовые строки, раскодирует их, сверяет каждый бит и печатает размер рядом с записанным. С `--study n2` она делает то же для входов N2.

Повторный запуск 23 декабря 2026 года на macOS arm64, Python 3.13 и закреплённых версиях: все двенадцать входов N1, а также `gpuz`, `elder799` и `mhealth` из N2, блоки 256 и 4096. Все 30 размеров совпали с записанными на Linux x86-64 для снимка `fb32cc50c311`.

## Таблицы и графики из сырых данных

Скачивать ничего не нужно:

```bash
python -m experiments.n1.summarize docs/results/n1 out/n1
python -m experiments.ablation.report docs/results/ablation/search-modes
python -m experiments.n2.report docs/results/n2/main
python -m experiments.n2.post docs/results/n2/main docs/results/n2/train-classes
pip install matplotlib==3.11.2 && python -m scripts.plots
```

`ablation.report` и `n2.report` пишут результат в ту же папку, из которой читают.

## Полные серии

| Серия | Команда | Объём |
|---|---|---|
| N1 | `python -B -m experiments.n1.run INPUTS OUT --vp PYTHON_VIRTUAL` | 858 запусков, около 450 МБ загрузок |
| Абляция | `python -B -m experiments.ablation.run INPUTS OUT --workers 6` | 432 запуска |
| N2 | `python -B -m experiments.n2.run INPUTS2 OUT --vp PYTHON_VIRTUAL --workers 8` | 1221 запуск, около 2,3 ГБ загрузок, 1,6 ГБ памяти на процесс |
| N2, нативная скорость | `python -B -m experiments.n2.native INPUTS2 OUT --tcz BIN --tczp BIN` | Нужна свободная машина |

Целиком эти серии для репозитория заново не запускались. Остальные исследования перечислены в [Experiments](../../experiments/README.md).

## Чего ожидать

- С закреплёнными версиями размеры TCZ2 повторяются, кроме редких ничьих в Pcodec 1.1.0 ([ограничения](limitations.md)). Другая версия Pcodec или Zstandard может изменить байты, но не результат чтения.
- Контроль `white` в некоторых ранних запусках отличался между платформами на несколько байт.
- Время зависит от машины.

## Снимки исходников

`python -m experiments.source_id` печатает идентификатор исходников кодека, `866dea9e4a34…`. Он охватывает файлы кодека на Python и Rust и `requirements.txt`, поэтому любая правка в них, даже в комментарии, его меняет. Стенды записывают его в `lock.json`. По этой же причине файлы кодека оставлены точно такими, какими измерялись: в `src/tcz_discover.py` одна строка документации ещё называет прежнее место сравнения решателей, теперь это `docs/results/gram-plans`.

Файлы `lock.json` в `docs/results` созданы в исходном дереве измерений. Идентификаторы кодека в них сопоставимы с текущими. Идентификаторы стендов относятся к скриптам с другими путями и прежними формулировками: логика сохранена, хеши не пересчитывались.
