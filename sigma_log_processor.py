import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional

import yaml


class ConfigManager:
    """Класс для загрузки конфигурации."""

    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.config = self.load_config()

    def load_config(self):
        with open(self.config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)


class LogParser:
    """
    Класс для парсинга лог-файла и извлечения последних успешных сессий.
    """
    # --- Регулярные выражения ---
    LOG_LINE_RE = re.compile(r"^(\d{2}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2}) (.*)$")
    CONNECT_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - подключен")
    DISCONNECT_SUCCESS_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - обмен завершен")
    DISCONNECT_ERROR_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - ошибка при обмене")

    def __init__(self, log_file_path: Path):
        self.log_file_path = log_file_path

    @staticmethod
    def parse_datetime(date_str: str) -> datetime:
        """Преобразует строку даты 'DD.MM.YY HH:MM:SS' в datetime."""
        day_month_year, time_part = date_str.split(' ', 1)
        d, m, y = day_month_year.split('.')
        d = d.strip().zfill(2)
        m = m.zfill(2)
        y = y.zfill(2)
        formatted_date = f"{int(y) + 2000}-{m}-{d} {time_part}"
        return datetime.strptime(formatted_date, "%Y-%m-%d %H:%M:%S")

    @staticmethod
    def read_log_with_encoding(file_path: Path) -> List[str]:
        """Читает лог-файл, разбивает на строки по шаблону даты и возвращает список строк."""
        encodings = ['utf-8', 'cp1251']
        for enc in encodings:
            try:
                with open(file_path, 'r', encoding=enc) as f:
                    content = f.read()
                split_pattern = r"(?=\d{2}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})"
                log_lines = re.split(split_pattern, content)
                log_lines = [line.rstrip('\n\r') for line in log_lines if line.strip()]
                return log_lines
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Could not decode file {file_path} with any of the attempted encodings: {encodings}")

    def find_latest_successful_sessions(self) -> Dict[str, Optional[List[str]]]:
        """
        Находит последнюю успешную сессию для каждого приёмника.
        Возвращает словарь: { '1': [строки_сессии] или None, '2': [строки_сессии] или None }
        """
        log_lines = self.read_log_with_encoding(self.log_file_path)
        sessions = {"1": [], "2": []}
        current_session = None

        for i, line in enumerate(log_lines):
            match = self.LOG_LINE_RE.match(line)
            if not match:
                continue
            date_str, text = match.groups()

            connect_match = self.CONNECT_RE.search(text)
            if connect_match:
                recv_id = connect_match.group(1)
                current_session = {"recv_id": recv_id, "start": i, "start_time": self.parse_datetime(date_str)}
                continue

            if current_session:
                success_match = self.DISCONNECT_SUCCESS_RE.search(text)
                if success_match:
                    if success_match.group(1) == current_session["recv_id"]:
                        end_time = self.parse_datetime(date_str)
                        sessions[current_session["recv_id"]].append(
                            (current_session["start"], i, current_session["start_time"], end_time))
                        current_session = None
                        continue

                error_match = self.DISCONNECT_ERROR_RE.search(text)
                if error_match:
                    if error_match.group(1) == current_session["recv_id"]:
                        current_session = None
                        continue

        latest_sessions_content = {"1": None, "2": None}
        for recv_id, sess_list in sessions.items():
            if sess_list:
                latest_sess_data = max(sess_list, key=lambda x: x[2])  # x[2] - start_time
                start_idx, end_idx, _, _ = latest_sess_data
                latest_sessions_content[recv_id] = log_lines[start_idx:end_idx + 1]

        return latest_sessions_content

    def save_session_blocks(self, sessions: Dict[str, Optional[List[str]]], output_dir: Path):
        """Сохраняет блоки сессий в файлы."""
        output_dir.mkdir(exist_ok=True)
        for recv_id in ["1", "2"]:
            session_content = sessions.get(recv_id)
            output_filename = output_dir / f"latest_successful_session_receiver_{recv_id}.log"
            if session_content is None:
                print(f"No successful session found for Receiver #{recv_id}. Creating empty file: {output_filename}")
                with open(output_filename, 'w', encoding='utf-8') as f:
                    f.write("")
            else:
                print(f"Saving session block for Receiver #{recv_id} to {output_filename}")
                with open(output_filename, 'w', encoding='utf-8') as f:
                    for line in session_content:
                        f.write(line + "\n")


class BrokenFilesExtractor:
    """
    Класс для извлечения битых файлов из блоков сессий.
    """

    def extract_from_block_content(self, content: str) -> List[Tuple[str, int]]:
        """
        Извлекает битые файлы (имя, размер) из содержимого блока (строки).
        """
        file_sizes = {}
        new_errors_conversion = set()
        new_errors_observation = set()

        lines = content.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]

            size_match = re.search(r'Размер файла:\s*(\d+)', line)
            if size_match:
                size = int(size_match.group(1))
                if i + 1 < len(lines):
                    next_line = lines[i + 1]
                    loaded_match = re.search(r'Файл:\s+([^\s]+)\s+-\s+загружен\.', next_line)
                    if loaded_match:
                        filename = loaded_match.group(1)
                        file_sizes[filename] = size

            prep_match = re.search(r'Подготовка файла:\s+([^\s\(]+)', line)
            if prep_match:
                filename = prep_match.group(1)
                size = 0
                if i + 1 < len(lines):
                    size_match_alt = re.search(r'Размер файла:\s*(\d+)', lines[i + 1])
                    if size_match_alt:
                        size = int(size_match_alt.group(1))
                file_sizes[filename] = size

            conv_error_match = re.search(r'файл:\s+([^\s]+)\s+-\s+Ошибка конвертирования', line)
            if conv_error_match:
                new_errors_conversion.add(conv_error_match.group(1))

            obs_error_match = re.search(r'файл:\s+([^\s]+)\s+-\s+Ошибка периода наблюдений', line)
            if obs_error_match:
                new_errors_observation.add(obs_error_match.group(1))

            i += 1

        all_new_errors = new_errors_conversion | new_errors_observation
        broken_files = []
        for fname in all_new_errors:
            size = file_sizes.get(fname, 0)
            broken_files.append((fname, size))

        return broken_files

    def save_broken_files(self, broken_files: List[Tuple[str, int]], recv_id: str, output_dir: Path):
        """Сохраняет список битых файлов в файл."""
        output_dir.mkdir(exist_ok=True)
        output_filename = output_dir / f"broken_files_receiver_{recv_id}.txt"
        print(f"Saving {len(broken_files)} broken files for Receiver #{recv_id} to {output_filename}")
        with open(output_filename, 'w', encoding='utf-8') as f:
            for name, size in broken_files:
                f.write(f"{name} {size}\n")


class ExcludeListUpdater:
    """
    Класс для обновления списков исключений битыми файлами.
    """

    def __init__(self, exclude_lists_dir: Path):
        self.exclude_lists_dir = exclude_lists_dir
        self.EXCLUDE_FILE_1 = self.exclude_lists_dir / "source_file_list(Javad SigmaD #1 Rinex).lst"
        self.EXCLUDE_FILE_2 = self.exclude_lists_dir / "source_file_list(Javad SigmaD #2 Rinex).lst"

    def load_exclude_list(self, file_path: Path) -> Dict[str, int]:
        """Загружает список исключений в виде словаря {имя_файла: размер}."""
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
                            print(f"Warning: Skipping invalid line in {file_path}: '{line}'")
                            continue
        return exclude_dict

    def update_and_save_list(self, exclude_file_path: Path, new_broken_files: List[Tuple[str, int]]):
        """Загружает существующий список, обновляет его и сохраняет."""
        current_excludes = self.load_exclude_list(exclude_file_path)
        original_count = len(current_excludes)

        # Обновляем список
        for name, size in new_broken_files:
            current_excludes[name] = size

        new_total_count = len(current_excludes)
        new_added_count = new_total_count - original_count
        updated_count = len(new_broken_files) - new_added_count if new_added_count >= 0 else 0

        # Сохраняем
        with open(exclude_file_path, 'w', encoding='utf-8') as f:
            for name in sorted(current_excludes.keys()):
                size = current_excludes[name]
                f.write(f"{name} {size}\n")

        print(
            f"Updated list: {original_count} -> {new_total_count} entries ({new_added_count} new, {updated_count} updated)")
        print(f"Saved updated exclude list to {exclude_file_path.name}")


class MainProcessor:
    """
    Главный класс, управляющий процессом обработки лога.
    """

    def __init__(self, config_path: Path):
        self.config_manager = ConfigManager(config_path)
        config = self.config_manager.config['paths']

        self.log_file_path = Path(config['log_file'])
        self.exclude_lists_dir = Path(config['exclude_lists_dir'])
        self.extracted_sessions_dir = Path(config['extracted_sessions_dir'])
        self.broken_files_output_dir = Path(config['broken_files_output_dir'])

        self.log_parser = LogParser(self.log_file_path)
        self.broken_extractor = BrokenFilesExtractor()
        self.exclude_updater = ExcludeListUpdater(self.exclude_lists_dir)

    def run(self):
        print("=== Starting Sigma Log Processing ===")

        # Шаг 1: Найти последние успешные сессии
        print("\nStep 1: Finding latest successful sessions...")
        latest_sessions = self.log_parser.find_latest_successful_sessions()

        # Шаг 1.5: Сохранить сессии в файлы
        print("\nStep 1.5: Saving session blocks to files...")
        self.log_parser.save_session_blocks(latest_sessions, self.extracted_sessions_dir)

        broken_files_by_receiver = {}
        for recv_id in ["1", "2"]:
            session_content = latest_sessions.get(recv_id)
            if session_content is None:
                print(f"No successful session found for Receiver #{recv_id}. Skipping broken file extraction.")
                broken_files_by_receiver[recv_id] = []
                continue

            print(f"Processing block for Receiver #{recv_id}...")
            content_str = "\n".join(session_content)
            broken_files = self.broken_extractor.extract_from_block_content(content_str)
            broken_files_by_receiver[recv_id] = broken_files
            print(f"Found {len(broken_files)} broken files for Receiver #{recv_id}")

            # Шаг 2.5: Сохранить битые файлы в файлы
            print(f"Saving broken files for Receiver #{recv_id}...")
            self.broken_extractor.save_broken_files(broken_files, recv_id, self.broken_files_output_dir)

        # Шаг 2: Обновить списки исключений
        print("\nStep 2: Updating exclude lists...")
        for recv_id in ["1", "2"]:
            exclude_file = self.exclude_updater.EXCLUDE_FILE_1 if recv_id == "1" else self.exclude_updater.EXCLUDE_FILE_2
            new_broken = broken_files_by_receiver[recv_id]

            print(f"\nProcessing Receiver #{recv_id}...")
            print(
                f"Loaded {len(self.exclude_updater.load_exclude_list(exclude_file))} existing entries from {exclude_file.name}")
            print(f"Loaded {len(new_broken)} broken files from session.")

            self.exclude_updater.update_and_save_list(exclude_file, new_broken)

        print("\n=== All tasks completed successfully! ===")


# --- Точка входа ---
if __name__ == "__main__":
    CONFIG_FILE_PATH = Path("config.yaml")

    processor = MainProcessor(CONFIG_FILE_PATH)
    processor.run()
