import re
from datetime import datetime
from pathlib import Path

# --- Настройки ---
LOG_FILE_INPUT = Path("logs/20260403102645_sigma_tool_logfile.txt")
OUTPUT_DIR = Path("extracted_sessions")

# --- Регулярные выражения ---
# Для извлечения даты из строки лога
LOG_LINE_RE = re.compile(r"^(\d{2}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2}) (.*)$")
# Для начала сессии
CONNECT_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - подключен")
# Для успешного завершения сессии
DISCONNECT_SUCCESS_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - обмен завершен")
# Для ошибки при обмене (эти сессии игнорируются)
DISCONNECT_ERROR_RE = re.compile(r"Javad SigmaD #(1|2) Rinex - ошибка при обмене")


def parse_datetime(date_str: str) -> datetime:
    """Преобразует строку даты 'DD.MM.YY HH:MM:SS' в datetime."""
    # Убираем лишние пробелы и приводим к формату D.M.YY HH:MM:SS
    day_month_year, time_part = date_str.split(' ', 1)
    d, m, y = day_month_year.split('.')
    # Убираем ведущие пробелы у дня и месяца (хотя месяц вряд ли с пробелом, но на всякий случай)
    d = d.strip().zfill(2)
    m = m.zfill(2)
    y = y.zfill(2)
    # Формируем строку в формате YYYY-MM-DD HH:MM:SS
    formatted_date = f"{int(y) + 2000}-{m}-{d} {time_part}"
    # Используем формат, соответствующий ISO году-месяцу-дню
    return datetime.strptime(formatted_date, "%Y-%m-%d %H:%M:%S")


def read_log_with_encoding(file_path: Path):
    """Читает лог-файл, разбивает на строки по шаблону даты и возвращает список строк."""
    encodings = ['utf-8', 'cp1251']
    for enc in encodings:
        try:
            with open(file_path, 'r', encoding=enc) as f:
                content = f.read()
            # Разбиваем по шаблону даты
            # (?=...) — lookahead, чтобы не терять дату
            split_pattern = r"(?=\d{2}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})"
            log_lines = re.split(split_pattern, content)
            log_lines = [line.rstrip('\n\r') for line in log_lines if line.strip()]
            return log_lines
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode file {file_path} with any of the attempted encodings: {encodings}")


def find_successful_sessions(log_lines):
    """
    Находит все успешные (завершённые) сессии для каждого приёмника.
    Возвращает словарь: { '1': [(start_idx, end_idx, start_time)], '2': [...] }
    """
    sessions = {"1": [], "2": []}
    current_session = None

    for i, line in enumerate(log_lines):
        match = LOG_LINE_RE.match(line)
        if not match:
            continue
        date_str, text = match.groups()

        connect_match = CONNECT_RE.search(text)
        if connect_match:
            recv_id = connect_match.group(1)
            # Если предыдущая сессия не была завершена или была с ошибкой, игнорируем её
            # и начинаем новую
            current_session = {"recv_id": recv_id, "start": i, "start_time": parse_datetime(date_str)}
            continue

        if current_session:
            success_match = DISCONNECT_SUCCESS_RE.search(text)
            if success_match:
                if success_match.group(1) == current_session["recv_id"]:
                    # Нашли успешное завершение сессии
                    end_time = parse_datetime(date_str)
                    sessions[current_session["recv_id"]].append(
                        (current_session["start"], i, current_session["start_time"], end_time))
                    current_session = None
                    continue  # Переходим к следующей строке

            error_match = DISCONNECT_ERROR_RE.search(text)
            if error_match:
                if error_match.group(1) == current_session["recv_id"]:
                    # Сессия оборвана с ошибкой, игнорируем её
                    current_session = None
                    continue  # Переходим к следующей строке

    return sessions


def main():
    print("Reading log file...")
    log_lines = read_log_with_encoding(LOG_FILE_INPUT)

    print("Finding successful sessions per receiver...")
    all_sessions_by_receiver = find_successful_sessions(log_lines)

    OUTPUT_DIR.mkdir(exist_ok=True)

    for recv_id in ["1", "2"]:
        sessions = all_sessions_by_receiver.get(recv_id, [])
        if not sessions:
            print(f"No successful sessions found for Receiver #{recv_id}")
            output_filename = OUTPUT_DIR / f"latest_successful_session_receiver_{recv_id}.log"
            with open(output_filename, 'w', encoding='utf-8') as f:
                f.write("")
            print(f"Empty file created: {output_filename}")
            continue

        # Сортируем сессии по времени начала (start_time) и берём последнюю
        latest_session_data = max(sessions, key=lambda x: x[2])  # x[2] - start_time
        start_idx, end_idx, start_time, end_time = latest_session_data

        print(
            f"Latest successful session for Receiver #{recv_id} from line {start_idx} to {end_idx} (Start: {start_time}, End: {end_time})")

        # Извлекаем блок
        extracted_block = log_lines[start_idx:end_idx + 1]

        output_filename = OUTPUT_DIR / f"latest_successful_session_receiver_{recv_id}.log"
        with open(output_filename, 'w', encoding='utf-8') as f:
            for line in extracted_block:
                f.write(line + "\n")
        print(f"Extracted block written to {output_filename}")

    print("Done.")


if __name__ == "__main__":
    main()
