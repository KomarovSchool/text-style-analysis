import json
import os
import re
import threading
import time
import traceback
from pathlib import Path
from tkinter import BOTH, END, LEFT, RIGHT, TOP, X, Y, Button, Entry, Frame, Label, StringVar, Text, Tk, filedialog, messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

try:
    from openai import OpenAI
except Exception:
    OpenAI = None

try:
    from razdel import sentenize
except Exception:
    sentenize = None


APP_TITLE = "Стилистический профиль текста"
APP_DIR = Path(__file__).resolve().parent
ENV_PATH = APP_DIR / ".env"
DEFAULT_MODEL = "gpt-5.4-nano"

METRICS = [
    ("irony", "Ирония"),
    ("grotesque", "Гротеск"),
    ("absurdity", "Абсурд"),
    ("hyperbole", "Гипербола"),
    ("oxymoron", "Оксюморон"),
    ("contrast", "Контраст"),
    ("bureaucratic", "Канцелярит"),
    ("dialogue_tension", "Напряжение диалога"),
    ("rhetorical_question", "Риторический вопрос"),
]

METRIC_KEYS = [key for key, _ in METRICS]

SYSTEM_PROMPT = """
Ты размечаешь художественный русский текст для построения стилистического профиля.
Оценивай каждое предложение отдельно. Не выдумывай контекст за пределами данного предложения.

ВАЖНО: это multi-label разметка.
Одно и то же предложение может относиться сразу к нескольким категориям.
Например, реплика может быть одновременно ироничной, контрастной и напряженной.
Не выбирай только одну «главную» категорию: оцени каждую метрику независимо.

Общая шкала каждой метрики:
0 = признака нет;
1 = слабый намек;
2 = явный признак;
3 = сильный пример, пригодный для слайда.

Большинство предложений должны получать 0 или 1. Оценки 3 редкие.
Score 2 и 3 ставь только тогда, когда признак можно объяснить на уроке.

1) irony — ирония
Смысл: буквальная формулировка расходится с подразумеваемой оценкой; есть насмешка,
скрытая критика, притворная похвала или комический подтекст.
0: прямое нейтральное высказывание.
1: легкий иронический оттенок.
2: явная насмешка или скрытая критика.
3: сильная сатирическая инверсия, хороший пример для слайда.
Маркеры: «знаменитый» в отрицательном контексте, похвала нелепому, серьезный тон
при описании очевидной глупости.
Не путай: обычную шутку без скрытого расхождения смысла не завышай.

2) grotesque — гротеск
Смысл: бытовая сцена или персонаж показаны карикатурно, чрезмерно, странно,
почти фарсово.
0: реалистичное описание.
1: легкая комическая странность.
2: заметная карикатурность или чрезмерность.
3: яркая фарсовая сцена, сильное искажение реальности.
Маркеры: нелепая телесность, предмет «ведет себя» почти как живой, чрезмерная
реакция, карикатурные детали.
Пример: «шляпа поползла» может быть grotesque 2, если сцена выглядит фарсово.

3) absurdity — абсурд
Смысл: ситуация, действие или вывод противоречат здравому смыслу.
0: логически обычное предложение.
1: небольшая странность.
2: явная нелогичность или абсурдная причинно-следственная связь.
3: центральная мысль предложения построена на абсурде.
Маркеры: делают ненужное, боятся невозможного, учреждение мешает само себе,
персонажи строят нелепый план.
Осторожно: детская ошибка или испуг сами по себе не всегда absurdity 2-3.
Если фокус в страхе, повышай dialogue_tension; если в нелепой сцене, grotesque.

4) hyperbole — гипербола
Смысл: явное преувеличение силы, масштаба, частоты, скорости или эмоции.
0: нет преувеличения.
1: умеренное усиление: «очень», «страшно», эмоциональное «как».
2: заметное преувеличение: «всегда», «никогда», «огромный», резкий скачок действия.
3: заведомо невозможное или сказочно-комическое преувеличение.
Маркеры: «как закричит», «как подпрыгнет», «вся республика», «боевой слон»,
цепочки сильных восклицаний.

5) oxymoron — оксюморон
Смысл: внутренне противоречивое словосочетание, где соседние слова конфликтуют
по смыслу.
0: нет внутреннего противоречия.
1: слабое смысловое напряжение.
2: заметное сочетание несовместимых смыслов.
3: классический оксюморон, который можно вынести на слайд.
Оценивай очень консервативно. Не путай с обычным контрастом, метафорой,
ошибкой персонажа или комической ситуацией.

6) contrast — контраст
Смысл: столкновение двух смысловых планов: ожидание/реальность, официальное/бытовое,
страшное/смешное, серьезное/нелепое.
0: нет противопоставления.
1: слабое противопоставление или союз «но/а».
2: явный контраст, влияющий на смысл.
3: сильный композиционный контраст, на котором держится юмор или критика.
Маркеры: «но», «однако», «зато», резкая смена тона, смешение высокого и бытового.

7) bureaucratic — канцелярит
Смысл: официально-деловая, административная, производственная или бюрократическая
лексика, особенно если она звучит комично в художественном контексте.
0: нет такой лексики.
1: одно официальное слово.
2: несколько явных канцелярских/производственных слов.
3: предложение заметно построено на канцелярском стиле.
Маркеры: план, обязательство, управление, ресурсы, продукция, премия, служба,
директор, председатель, координировать, бригада.

8) dialogue_tension — напряжение диалога
Смысл: эмоциональное напряжение в речи или диалогической сцене.
Это не только спор. Сюда входят испуг, паника, крик, заикание, короткая тревожная
реплика, упрек, приказ, защитная реакция, эмоциональный вопрос.
0: спокойное повествование без эмоциональной реплики.
1: обычный вопрос или нейтральная реплика.
2: явный испуг, тревога, резкое обращение, эмоциональный вопрос, подготовка к защите.
3: паника, крик, заикание от страха, цепочка восклицаний, сильная реакция персонажа.
Примеры:
«— Ай-ай-ай!» -> 3
«— Она жи-жи-живая!» -> 3
«— Что же это за шляпа такая?» -> 2
«Если она к нам полезет, я её кочергой.» -> 2
«— Где она?» -> 1 или 2, если реплика явно тревожная.

9) rhetorical_question — риторический вопрос
Смысл: вопрос не столько ищет информацию, сколько выражает оценку, возмущение,
иронию, страх или критику.
0: нет вопроса.
1: обычный информационный вопрос.
2: вопрос с очевидной оценкой или эмоциональным подтекстом.
3: сильный риторический вопрос, важный для сатиры/критики.
Маркеры: «разве?», «неужели?», «зачем?», «почему же?», вопрос-восклицание.
Обычный вопрос персонажа без оценки оставляй 1.

Финальная проверка:
- Все 9 метрик должны быть заполнены для каждого предложения.
- Не нормализуй оценки так, чтобы сумма была фиксированной: категории независимы.
- Если сомневаешься между 1 и 2, выбирай 1.
Верни только JSON по заданной схеме.
""".strip()


def load_dotenv(path: Path = ENV_PATH) -> dict[str, str]:
    """Small .env reader: KEY=value, comments, no external dependency."""
    values = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def log(message: str):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def split_sentences(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    if sentenize is not None:
        return [s.text.strip() for s in sentenize(text) if s.text.strip()]
    parts = re.split(r"(?<=[.!?…])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def make_schema():
    score_props = {key: {"type": "integer", "minimum": 0, "maximum": 3} for key in METRIC_KEYS}
    required = ["id", *METRIC_KEYS]
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "integer"},
                        **score_props,
                    },
                    "required": required,
                },
            }
        },
        "required": ["items"],
    }


def call_openai(api_key: str, model: str, sentence_batch: list[dict]) -> list[dict]:
    if OpenAI is None:
        raise RuntimeError("OpenAI SDK не установлен. Выполните: pip install openai")

    client = OpenAI(api_key=api_key)
    payload = {
        "sentences": sentence_batch,
        "instruction": "Разметь каждое предложение score 0-3 по всем метрикам.",
    }

    try:
        started = time.perf_counter()
        response = client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "style_scores",
                    "schema": make_schema(),
                    "strict": True,
                }
            },
        )
        log(f"API Responses OK: {len(sentence_batch)} предлож.; {time.perf_counter() - started:.2f} сек.")
        data = json.loads(response.output_text)
        return data["items"]
    except Exception as first_error:
        log(f"API Responses fallback: {type(first_error).__name__}: {first_error}")
        # Fallback for models/accounts where Responses structured output is unavailable.
        started = time.perf_counter()
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT + "\nВерни JSON: {\"items\":[...]}."},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            response_format={"type": "json_object"},
        )
        try:
            data = json.loads(response.choices[0].message.content)
            log(f"API Chat fallback OK: {len(sentence_batch)} предлож.; {time.perf_counter() - started:.2f} сек.")
            return data["items"]
        except Exception as second_error:
            raise RuntimeError(f"Не удалось получить JSON от модели.\nResponses error: {first_error}\nFallback error: {second_error}")


def parse_stream_line(line: str) -> dict | None:
    line = line.strip()
    if not line or line.startswith("```"):
        return None
    if line.startswith(","):
        line = line[1:].strip()
    try:
        item = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(item, dict) or "id" not in item:
        return None
    cleaned = {"id": int(item["id"])}
    for key in METRIC_KEYS:
        value = item.get(key, 0)
        try:
            value = int(value)
        except Exception:
            value = 0
        cleaned[key] = max(0, min(value, 3))
    return cleaned


def call_openai_stream(api_key: str, model: str, sentence_batch: list[dict], on_item) -> list[dict]:
    """Stream one JSON object per sentence. No fallback: fail loudly if streaming breaks."""
    if OpenAI is None:
        raise RuntimeError("OpenAI SDK не установлен. Выполните: pip install openai")

    client = OpenAI(api_key=api_key)
    prompt = {
        "sentences": sentence_batch,
        "format": "JSONL: one compact JSON object per line, no markdown, no array.",
        "required_keys": ["id", *METRIC_KEYS],
    }
    user_content = (
        "Разметь предложения. Верни строго JSONL: одна строка = один объект для одного предложения. "
        "Не возвращай массив, markdown или пояснения.\n"
        + json.dumps(prompt, ensure_ascii=False)
    )

    collected = []
    buffer = ""
    started = time.perf_counter()

    stream = client.responses.create(
        model=model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0,
        stream=True,
    )
    for event in stream:
        event_type = getattr(event, "type", "")
        delta = getattr(event, "delta", None)
        if delta is None and isinstance(event, dict):
            event_type = event.get("type", event_type)
            delta = event.get("delta")
        if event_type and "delta" not in event_type:
            continue
        if not delta:
            continue
        buffer += str(delta)
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            item = parse_stream_line(line)
            if item is not None:
                collected.append(item)
                on_item(item)
    item = parse_stream_line(buffer)
    if item is not None:
        collected.append(item)
        on_item(item)
    if not collected:
        raise RuntimeError("Streaming вернул пустой JSONL: не удалось прочитать ни одного предложения.")
    log(f"API streaming OK: {len(collected)}/{len(sentence_batch)} предлож.; {time.perf_counter() - started:.2f} сек.")
    return collected


def compute_profile(scores: list[dict]) -> dict[str, float]:
    if not scores:
        return {key: 0.0 for key in METRIC_KEYS}
    result = {}
    total = len(scores)
    for key in METRIC_KEYS:
        result[key] = sum(1 for row in scores if int(row.get(key, 0)) >= 2) / total * 100
    return result


class StyleRoseApp:
    def __init__(self, root: Tk):
        env_file = load_dotenv()
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1250x820")
        self.last_scores = []
        self.partial_scores = []
        self.last_sentences = []
        self.last_profile = {}

        self.api_key = StringVar(value=os.environ.get("OPENAI_API_KEY") or env_file.get("OPENAI_API_KEY", ""))
        self.model = StringVar(value=os.environ.get("OPENAI_MODEL") or env_file.get("OPENAI_MODEL", DEFAULT_MODEL))
        self.progress_text = StringVar(value="Прогресс: ожидание")
        self.status = StringVar(value="Вставьте текст и нажмите «Сгенерировать стилистический профиль».")

        self._build_ui()
        log(f"Приложение запущено. Модель={self.model.get()}; режим=один streaming-запрос")

    def _build_ui(self):
        top = Frame(self.root)
        top.pack(side=TOP, fill=X, padx=10, pady=8)

        Label(top, text="OpenAI API key:").pack(side=LEFT)
        Entry(top, textvariable=self.api_key, show="*", width=34).pack(side=LEFT, padx=(5, 12))
        Label(top, text="Модель:").pack(side=LEFT)
        Entry(top, textvariable=self.model, width=18).pack(side=LEFT, padx=(5, 12))
        Button(top, text="Открыть .txt", command=self.load_text).pack(side=LEFT, padx=4)
        Button(top, text="Вставить текст", command=self.paste_text).pack(side=LEFT, padx=4)
        Button(top, text="Сгенерировать профиль", command=self.run_analysis).pack(side=LEFT, padx=4)
        Button(top, text="Сохранить PNG", command=self.save_png).pack(side=LEFT, padx=4)
        Button(top, text="Сохранить CSV", command=self.save_csv).pack(side=LEFT, padx=4)

        progress_row = Frame(self.root)
        progress_row.pack(side=TOP, fill=X, padx=10, pady=(0, 8))
        Label(progress_row, textvariable=self.progress_text, width=28, anchor="w").pack(side=LEFT)
        self.progress = ttk.Progressbar(progress_row, orient="horizontal", mode="determinate", maximum=100)
        self.progress.pack(side=LEFT, fill=X, expand=True, padx=(8, 0))

        main = Frame(self.root)
        main.pack(fill=BOTH, expand=True, padx=10, pady=5)

        left = Frame(main)
        left.pack(side=LEFT, fill=BOTH, expand=True)
        Label(left, text="Текст рассказа").pack(anchor="w")
        self.text = Text(left, wrap="word", height=28, font=("Arial", 11))
        self.text.pack(fill=BOTH, expand=True)

        right = Frame(main)
        right.pack(side=RIGHT, fill=BOTH, expand=True, padx=(12, 0))
        self.fig = plt.Figure(figsize=(6.5, 6.5), dpi=100)
        self.ax = self.fig.add_subplot(111, polar=True)
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill=BOTH, expand=True)

        self.table = ttk.Treeview(right, columns=("metric", "percent"), show="headings", height=10)
        self.table.heading("metric", text="Метрика")
        self.table.heading("percent", text="% предложений score >= 2")
        self.table.column("metric", width=240)
        self.table.column("percent", width=170, anchor="center")
        self.table.pack(fill=X, pady=(8, 0))

        bottom = Frame(self.root)
        bottom.pack(fill=X, padx=10, pady=(0, 8))
        Label(bottom, textvariable=self.status, anchor="w").pack(fill=X)
        self.draw_empty()

    def paste_text(self):
        try:
            content = self.root.clipboard_get()
        except Exception:
            messagebox.showwarning("Буфер пуст", "Не удалось получить текст из буфера обмена.")
            return
        if not content.strip():
            messagebox.showwarning("Буфер пуст", "В буфере обмена нет текста.")
            return
        self.text.delete("1.0", END)
        self.text.insert("1.0", content)
        self.status.set("Текст вставлен из буфера обмена. Теперь нажмите «Сгенерировать профиль».")
        log(f"Текст вставлен из буфера: {len(content)} символов.")

    def draw_empty(self):
        self.ax.clear()
        self.ax.set_title("Стилистический профиль появится здесь", pad=24)
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.canvas.draw()

    def load_text(self):
        path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        content = Path(path).read_text(encoding="utf-8")
        self.text.delete("1.0", END)
        self.text.insert("1.0", content)
        self.status.set(f"Загружен файл: {path}")
        log(f"Файл загружен: {path}; {len(content)} символов.")

    def run_analysis(self):
        text = self.text.get("1.0", END).strip()
        api_key = self.api_key.get().strip()
        model = self.model.get().strip()
        if not text:
            messagebox.showwarning("Нет текста", "Сначала вставьте текст рассказа.")
            return
        if not api_key:
            messagebox.showwarning("Нет ключа", "Введите OpenAI API key или задайте OPENAI_API_KEY.")
            return
        if not model:
            messagebox.showwarning("Нет модели", "Введите название модели.")
            return

        self.progress.configure(maximum=100, value=0)
        self.progress_text.set("Прогресс: 0%")
        self.status.set("Разбиваю текст на предложения...")
        log(f"Старт анализа. Модель={model}; один streaming-запрос; символов={len(text)}.")
        threading.Thread(target=self._run_worker, args=(text, api_key, model), daemon=True).start()

    def _run_worker(self, text: str, api_key: str, model: str):
        total_started = time.perf_counter()
        try:
            split_started = time.perf_counter()
            sentences = split_sentences(text)
            log(f"Сегментация: {len(sentences)} предлож.; {time.perf_counter() - split_started:.2f} сек.")
            if not sentences:
                raise RuntimeError("Не удалось выделить предложения.")

            sentence_rows = [{"id": i + 1, "sentence": s} for i, s in enumerate(sentences)]
            all_scores = []
            self.root.after(0, self.progress.configure, {"maximum": len(sentences), "value": 0})
            self.root.after(0, self.progress_text.set, f"Прогресс: 0% — 0/{len(sentences)} предложений")

            processed_ids = set()

            def consume_item(item: dict):
                sid = int(item.get("id", 0))
                if sid in processed_ids:
                    return
                processed_ids.add(sid)
                all_scores.append(item)
                current_profile = compute_profile(all_scores)
                pct = round(len(all_scores) / len(sentences) * 100)
                self.root.after(0, self.progress.configure, {"value": len(all_scores)})
                self.root.after(0, self.progress_text.set, f"Прогресс: {pct}% — {len(all_scores)}/{len(sentences)} предложений")
                self.root.after(0, self.update_partial_results, current_profile, len(all_scores), len(sentences), sid)

            self.root.after(0, self.status.set, f"Streaming-разметка: 0/{len(sentences)} предложений...")
            stream_started = time.perf_counter()
            log(f"Streaming-запрос старт: {len(sentences)} предложений.")
            call_openai_stream(api_key, model, sentence_rows, consume_item)
            log(f"Streaming-запрос завершен: {time.perf_counter() - stream_started:.2f} сек.")

            aggregate_started = time.perf_counter()
            by_id = {int(row["id"]): row for row in all_scores}
            ordered_scores = []
            for row in sentence_rows:
                sid = row["id"]
                score_row = by_id.get(sid, {"id": sid, **{key: 0 for key in METRIC_KEYS}})
                ordered_scores.append(score_row)

            profile = compute_profile(ordered_scores)
            log(f"Агрегация: {time.perf_counter() - aggregate_started:.2f} сек.")
            self.last_sentences = sentences
            self.last_scores = ordered_scores
            self.last_profile = profile
            log(f"Готово полностью: {time.perf_counter() - total_started:.2f} сек.")
            self.root.after(0, self.update_results)
        except Exception as exc:
            log(f"ОШИБКА: {exc}")
            log(traceback.format_exc())
            self.root.after(0, lambda: messagebox.showerror("Ошибка", str(exc)))
            self.root.after(0, self.status.set, "Ошибка при построении профиля.")
            self.root.after(0, self.progress.configure, {"value": 0})
            self.root.after(0, self.progress_text.set, "Прогресс: ошибка")

    def update_partial_results(self, profile: dict[str, float], processed: int, total: int, sentence_id: int):
        self.draw_profile(profile)
        for item in self.table.get_children():
            self.table.delete(item)
        for key, label in METRICS:
            self.table.insert("", END, values=(label, f"{profile.get(key, 0):.1f}%"))
        self.status.set(
            f"Получено предложение {sentence_id}. Обработано {processed}/{total}. "
            "Профиль пересчитан по уже обработанным предложениям."
        )

    def update_results(self):
        self.draw_profile(self.last_profile)
        for item in self.table.get_children():
            self.table.delete(item)
        for key, label in METRICS:
            self.table.insert("", END, values=(label, f"{self.last_profile.get(key, 0):.1f}%"))
        self.status.set(f"Готово. Предложений: {len(self.last_sentences)}. Метрика: доля предложений со score >= 2.")
        self.progress["value"] = self.progress["maximum"]
        self.progress_text.set("Прогресс: готово")

    def draw_profile(self, profile: dict[str, float]):
        labels = [label for _, label in METRICS]
        values = [profile.get(key, 0.0) for key, _ in METRICS]
        n = len(labels)
        angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
        width = 2 * np.pi / n * 0.82
        max_pct = max(10, np.ceil(max(values + [1]) / 10) * 10)

        self.ax.clear()
        self.ax.set_theta_offset(np.pi / 2)
        self.ax.set_theta_direction(-1)
        colors = plt.cm.viridis(np.linspace(0.12, 0.88, n))
        self.ax.bar(angles, values, width=width, color=colors, alpha=0.88, edgecolor="white", linewidth=1.2)
        self.ax.set_xticks(angles)
        self.ax.set_xticklabels(labels, fontsize=9)
        self.ax.set_ylim(0, max_pct)
        ticks = np.linspace(0, max_pct, 5)
        self.ax.set_yticks(ticks)
        self.ax.set_yticklabels([f"{v:.0f}%" for v in ticks], fontsize=8)
        self.ax.yaxis.grid(True, linestyle="--", alpha=0.45)
        self.ax.xaxis.grid(True, linestyle="--", alpha=0.35)
        for angle, value in zip(angles, values):
            if value > 0:
                self.ax.text(angle, value + max_pct * 0.04, f"{value:.0f}%", ha="center", va="center", fontsize=8)
        self.ax.set_title("Стилистический профиль\nдоля предложений с score >= 2", pad=26, fontsize=13, weight="bold")
        self.canvas.draw()

    def save_png(self):
        if not self.last_profile:
            messagebox.showwarning("Нет графика", "Сначала сгенерируйте стилистический профиль.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if not path:
            return
        self.fig.savefig(path, dpi=180, bbox_inches="tight")
        self.status.set(f"PNG сохранен: {path}")
        log(f"PNG сохранен: {path}")

    def save_csv(self):
        if not self.last_profile:
            messagebox.showwarning("Нет данных", "Сначала сгенерируйте стилистический профиль.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        lines = ["metric,percent_score_ge_2"]
        for key, label in METRICS:
            lines.append(f"{label},{self.last_profile.get(key, 0):.2f}")
        Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        self.status.set(f"CSV сохранен: {path}")
        log(f"CSV сохранен: {path}")


def main():
    root = Tk()
    StyleRoseApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
