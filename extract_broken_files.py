import re
from pathlib import Path

# --- Настройки ---
INPUT_DIR = Path("extracted_sessions")
OUTPUT_DIR = Path("broken_files_output")

# Имена файлов входных блоков
LATEST_SESSION_1_FILE = INPUT_DIR / "latest_successful_session_receiver_1.log"
LATEST_SESSION_2_FILE = INPUT_DIR / "latest_successful_session_receiver_2.log"

# Имена файлов для вывода
BROKEN_OUTPUT_1_FILE = OUTPUT_DIR / "broken_files_receiver_1.txt"
BROKEN_OUTPUT_2_FILE = OUTPUT_DIR / "broken_files_receiver_2.txt"


def extract_broken_files_from_block_content(content: str):
    """
    Извлекает битые файлы (имя, размер) из содержимого блока (строки).
    Использует логику, аналогичную предыдущему рабочему скрипту.
    """
    file_sizes = {}
    new_errors_conversion = set()
    new_errors_observation = set()

    # Разбиваем контент на строки (если они есть)
    lines = content.splitlines()

    # Проходим по строкам, чтобы сопоставить размеры и имена
    i = 0
    while i < len(lines):
        line = lines[i]

        # Парсим "Подготовка файла: <имя>" или "Файл: <имя> - загружен."
        # Твоя версия искала "Подготовка", но файл загружается позже.
        # Моя версия искала "Размер -> Загружен".
        # Или можно искать "Размер файла:" и "Файл: ... - загружен." в одной итерации.
        # Лучше искать "Размер файла:" и "Файл: <имя> - загружен." рядом.
        # Это ближе к моей оригинальной логике, но без строгого формата строки.

        size_match = re.search(r'Размер файла:\s*(\d+)', line)
        if size_match:
            size = int(size_match.group(1))
            # Проверим следующую строку на "Файл: <имя> - загружен."
            if i + 1 < len(lines):
                next_line = lines[i + 1]
                loaded_match = re.search(r'Файл:\s+([^\s]+)\s+-\s+загружен\.', next_line)
                if loaded_match:
                    filename = loaded_match.group(1)
                    file_sizes[filename] = size
        # Альтернатива: искать "Подготовка файла:" и размер в следующей строке
        prep_match = re.search(r'Подготовка файла:\s+([^\s\(]+)', line)
        if prep_match:
            filename = prep_match.group(1)
            size = 0
            if i + 1 < len(lines):
                size_match_alt = re.search(r'Размер файла:\s*(\d+)', lines[i + 1])
                if size_match_alt:
                    size = int(size_match_alt.group(1))
            file_sizes[filename] = size

        # Ошибки
        conv_error_match = re.search(r'файл:\s+([^\s]+)\s+-\s+Ошибка конвертирования', line)
        if conv_error_match:
            new_errors_conversion.add(conv_error_match.group(1))

        obs_error_match = re.search(r'файл:\s+([^\s]+)\s+-\s+Ошибка периода наблюдений', line)
        if obs_error_match:
            new_errors_observation.add(obs_error_match.group(1))

        i += 1

    # Объединяем ошибки
    all_new_errors = new_errors_conversion | new_errors_observation

    # Собираем результат: (имя, размер) только для битых файлов
    broken_files = []
    for fname in all_new_errors:
        size = file_sizes.get(fname, 0)  # Если размер не найден, ставим 0
        broken_files.append((fname, size))

    return broken_files


def main():
    print("Loading latest session blocks...")
    OUTPUT_DIR.mkdir(exist_ok=True)

    for recv_id in ["1", "2"]:
        input_file = LATEST_SESSION_1_FILE if recv_id == "1" else LATEST_SESSION_2_FILE
        output_file = BROKEN_OUTPUT_1_FILE if recv_id == "1" else BROKEN_OUTPUT_2_FILE

        if not input_file.exists():
            print(f"Input file for Receiver #{recv_id} not found: {input_file}")
            # Создаём пустой файл на всякий случай
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write("")
            print(f"Created empty output file: {output_file}")
            continue

        with open(input_file, 'r', encoding='utf-8') as f:
            block_content = f.read()  # Читаем всё содержимое как одну строку

        print(f"Processing block for Receiver #{recv_id}...")
        broken_files = extract_broken_files_from_block_content(block_content)

        print(f"Found {len(broken_files)} broken files for Receiver #{recv_id}")

        # Записываем результат
        with open(output_file, 'w', encoding='utf-8') as f:
            for name, size in broken_files:
                f.write(f"{name} {size}\n")

        print(f"Broken files list for Receiver #{recv_id} written to {output_file}")

    print("Done extracting broken files.")


if __name__ == "__main__":
    main()
