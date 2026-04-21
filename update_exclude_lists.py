from pathlib import Path

# --- Настройки ---
BROKEN_FILES_DIR = Path("broken_files_output")
EXCLUDE_LISTS_DIR = Path("exclude_lists")

# Имена файлов битых файлов
BROKEN_FILE_1 = BROKEN_FILES_DIR / "broken_files_receiver_1.txt"
BROKEN_FILE_2 = BROKEN_FILES_DIR / "broken_files_receiver_2.txt"

# Имена файлов списков исключений
EXCLUDE_FILE_1 = EXCLUDE_LISTS_DIR / "source_file_list(Javad SigmaD #1 Rinex).lst"
EXCLUDE_FILE_2 = EXCLUDE_LISTS_DIR / "source_file_list(Javad SigmaD #2 Rinex).lst"


def load_exclude_list(file_path: Path) -> dict:
    """
    Загружает список исключений в виде словаря {имя_файла: размер}.
    Если файл не существует, возвращает пустой словарь.
    """
    if not file_path.exists():
        print(f"Exclude list file not found, creating new one: {file_path}")
        return {}
    exclude_dict = {}
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        name = parts[0]
                        size = int(parts[1])
                        exclude_dict[name] = size
                    except ValueError:
                        # Игнорируем строки с некорректным размером
                        print(f"Warning: Skipping invalid line in {file_path}: '{line}'")
                        continue
    return exclude_dict


def load_broken_files(file_path: Path) -> dict:
    """
    Загружает список битых файлов в виде словаря {имя_файла: размер}.
    """
    broken_dict = {}
    if not file_path.exists():
        print(f"Broken files list not found: {file_path}. Assuming empty list.")
        return broken_dict

    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        name = parts[0]
                        size = int(parts[1])
                        broken_dict[name] = size
                    except ValueError:
                        # Игнорируем строки с некорректным размером
                        print(f"Warning: Skipping invalid line in {file_path}: '{line}'")
                        continue
    return broken_dict


def update_exclude_list(existing_excludes: dict, new_broken: dict):
    """
    Обновляет словарь исключений, добавляя новые битые файлы.
    Если файл уже существует, его размер заменяется на новый.
    existing_excludes модифицируется на месте.
    """
    for name, size in new_broken.items():
        existing_excludes[name] = size  # Если ключ существует, значение заменится


def save_exclude_list(file_path: Path, exclude_dict: dict):
    """
    Сохраняет словарь исключений в файл в формате 'имя размер'.
    """
    with open(file_path, 'w', encoding='utf-8') as f:
        # Сортировка по имени файла для читаемости
        for name in sorted(exclude_dict.keys()):
            size = exclude_dict[name]
            f.write(f"{name} {size}\n")


def main():
    print("Updating exclude lists with broken files...")

    EXCLUDE_LISTS_DIR.mkdir(exist_ok=True)  # Убедимся, что папка существует

    for recv_id in ["1", "2"]:
        exclude_file = EXCLUDE_FILE_1 if recv_id == "1" else EXCLUDE_FILE_2
        broken_file = BROKEN_FILE_1 if recv_id == "1" else BROKEN_FILE_2

        print(f"\nProcessing Receiver #{recv_id}...")

        # Загружаем существующие исключения
        current_excludes = load_exclude_list(exclude_file)
        print(f"Loaded {len(current_excludes)} existing entries from {exclude_file.name}")

        # Загружаем новые битые файлы
        new_broken = load_broken_files(broken_file)
        print(f"Loaded {len(new_broken)} broken files from {broken_file.name}")

        # Обновляем список исключений
        original_count = len(current_excludes)
        update_exclude_list(current_excludes, new_broken)
        new_total_count = len(current_excludes)
        new_added_count = new_total_count - original_count
        # Количество обновлённых (заменённых) можно посчитать так:
        updated_count = len(new_broken) - new_added_count if new_added_count >= 0 else 0

        print(
            f"Updated list: {original_count} -> {new_total_count} entries ({new_added_count} new, {updated_count} updated)")

        # Сохраняем обновлённый список
        save_exclude_list(exclude_file, current_excludes)
        print(f"Saved updated exclude list to {exclude_file.name}")

    print("\nAll exclude lists have been updated successfully.")


if __name__ == "__main__":
    main()
