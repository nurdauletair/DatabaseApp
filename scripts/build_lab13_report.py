"""Build the Kazakh lab report from measured local evidence. Never calls GPT."""
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak, Image,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/lab13"
OUT = ROOT / "reports/Мұратов_Нұрдәулет_ЗС13.pdf"


def read(name):
    return json.loads((EVIDENCE / name).read_text())


search = read("search-evaluation.json")
rag = read("rag-evaluation.json")
calibration = read("rag-calibration.json")
verification = read("verification.json")
indexes = read("indexes.json")
browser = read("browser-checks.json")
assert search["complete"] and rag["complete"]
assert len(search["cases"]) == 21 and len(rag["cases"]) == 5
assert verification["existing_clinic_data_unchanged"]

for regular, bold in [
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]:
    if Path(regular).exists():
        pdfmetrics.registerFont(TTFont("Clinic13", regular))
        strong = TTFont("Clinic13Bold", bold if Path(bold).exists() else regular)
        if not all(ord(c) in strong.face.charWidths for c in "ӘәҒғҚқҢңӨөҰұҮүҺһІі"):
            strong = TTFont("Clinic13Bold", regular)
        pdfmetrics.registerFont(strong)
        break
else:
    raise SystemExit("A TrueType font supporting Kazakh is required.")
pdfmetrics.registerFontFamily("Clinic13", normal="Clinic13", bold="Clinic13Bold", italic="Clinic13", boldItalic="Clinic13Bold")

TEAL = colors.HexColor("#0f766e")
INK = colors.HexColor("#243843")
MUTED = colors.HexColor("#61747c")
WIDTH = A4[0] - 92
styles = {
    "title": ParagraphStyle("Title13", fontName="Clinic13Bold", fontSize=25, leading=32, textColor=TEAL, spaceAfter=17),
    "heading": ParagraphStyle("Heading13", fontName="Clinic13Bold", fontSize=16, leading=21, textColor=TEAL, spaceAfter=13),
    "sub": ParagraphStyle("Sub13", fontName="Clinic13Bold", fontSize=11.5, leading=16, textColor=TEAL, spaceBefore=10, spaceAfter=7),
    "body": ParagraphStyle("Body13", fontName="Clinic13", fontSize=9.5, leading=14.2, textColor=INK, spaceAfter=10),
    "small": ParagraphStyle("Small13", fontName="Clinic13", fontSize=8.2, leading=11.7, textColor=MUTED, spaceAfter=8),
    "cell": ParagraphStyle("Cell13", fontName="Clinic13", fontSize=8.0, leading=11.2, textColor=INK),
    "code": ParagraphStyle("Code13", fontName="Clinic13", fontSize=8.7, leading=13, backColor=colors.HexColor("#f0f6f5"), borderPadding=8, spaceAfter=11),
}
story = []


def p(text, style="body"):
    story.append(Paragraph(text, styles[style]))


def heading(text):
    p(text, "heading")


def sub(text):
    p(text, "sub")


def code(text):
    p(escape(text).replace("\n", "<br/>"), "code")


def table(rows, widths):
    cells = [[Paragraph(escape(str(cell)).replace("\n", "<br/>"), styles["cell"]) for cell in row] for row in rows]
    obj = Table(cells, colWidths=widths, hAlign="LEFT", repeatRows=1)
    obj.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e1f3f1")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.7, TEAL),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#dce7e4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([obj, Spacer(1, 10)])


def page():
    story.append(PageBreak())


def footer(canvas, doc):
    canvas.setStrokeColor(colors.HexColor("#dce7e4"))
    canvas.line(46, 42, A4[0] - 46, 42)
    canvas.setFillColor(MUTED)
    canvas.setFont("Clinic13", 8)
    canvas.drawString(46, 28, "Емхана · 13-ЗС · Мұратов Нұрдәулет · 26.11.2026")
    canvas.drawRightString(A4[0] - 46, 28, str(doc.page))


p("Векторлық іздеу<br/>және RAG", "title")
p("13-ЗС · Django + PostgreSQL + pgvector", "sub")
p("Орындаған: Мұратов Нұрдәулет<br/>Пән: Дерекқор қосымшаларын әзірлеу<br/>Күні: 26 қараша 2026 жыл")
p("Мақсаты: бұрынғы DatabaseApp емхана жобасына қызметтерді мағынасы бойынша іздеу және жарияланған анықтамалықтан дереккөздері бар жауап беру мүмкіндігін қосу. Жоба сол қалтада, main тармағында жалғасады. GitHub-қа жіберілген жоқ.")
table([
    ["Параметр", "Іске асырылған нұсқа"],
    ["Модель", "intfloat/multilingual-e5-small; CPU; L2 нормализация"],
    ["Вектор / бөлік", "384 өлшем / ең көбі 200 таңба"],
    ["Жаңа корпус", f"{verification['services']} қызмет; {verification['articles']} мақала; {verification['chunks']} бөлік"],
    ["Орта", f"Django {verification['versions']['Django']}; PostgreSQL 17; pgvector {indexes['pgvector']}"],
    ["Тексеру", "143 автотест OK; 21 іздеу сұрағы; 5 қорытынды RAG жағдайы"],
], [120, WIDTH - 120])
sub("Іздеу сапасының нақты өлшемдері")
table([["Әдіс", "Recall@5", "MRR", "мс/сұрақ"]] + [
    [name, f"{m['recall_at_5']:.3f}", f"{m['mrr']:.3f}", f"{m['ms']:.2f}"]
    for name, m in search["metrics"].items()
], [155, 95, 95, WIDTH - 345])
p(f"Уақыт: үш алдын ала дайындалған қайталаудың медианаларының орташа мәні. Сұрақты векторлау бөлек: {search['embedding_mean_ms']:.2f} мс/сұрақ. Бұл уақыт vector/hybrid кідірісіне қосылады. Модельді алғаш жадқа жүктеу және GPT уақыты кестеге кірмейді.", "small")
p("Нұсқаның ең жеңіл параметрлері пайдаланушының таңдауы бойынша алынды. Журнал нөмірі N берілмегендіктен, жеке нұсқа нөмірі ойдан шығарылған жоқ.", "small")

page()
heading("Дерекқор және бағдарламаның құрылымы")
table([
    ["Модель / модуль", "Міндеті"],
    ["Service", "Атау, санат, сипаттама, баға, active, VectorField(384), embedding_hash. Баға векторланбайды."],
    ["Article және Chunk", "Жарияланған ережелер. Chunk мақалаға ForeignKey арқылы байланысады; text, position және embedding сақтайды."],
    ["embeddings.py", "Бір бекітілген модель, query:/passage: префикстері, normalize_embeddings=True, CPU-да екі ағын."],
    ["search.py", "icontains, simple fulltext, cosine distance және RRF: Σ 1/(60+rank)."],
    ["rag.py және llm.py", "Top-3 бөлік, қашықтық шегі, контекст, GPT жауабы және [n] тексеруі."],
    ["service.py және AskLog", "HTML/API-ға ортақ шектеу, пайдаланушыны блоктау, токендер мен мәртебе журналы."],
], [130, WIDTH - 130])
sub("Миграция және индекс")
code('VectorExtension()\nVectorField(dimensions=384, null=True)\nHnswIndex(..., m=16, ef_construction=64,\n          opclasses=["vector_cosine_ops"])')
p("Екі HNSW индексі бар: service_embedding_hnsw және chunk_embedding_hnsw. Косинус қашықтығы 1 - cos(a,b): кіші мән мағыналық жақындықты білдіреді. HNSW жуық іздеу болғандықтан, үлкен корпуста кейбір жақын нәтижелерді өткізіп жіберуі мүмкін.")
p("Қазіргі 32 қызметте PostgreSQL нақты Seq Scan + Sort жоспарын таңдады. Бұл шағын кестеге қалыпты таңдау. Индексті мәжбүрлеу немесе лекциядағы 50 000 векторға берілген уақытты өз нәтижесі ретінде көрсету жасалған жоқ. Нақты жоспар: evidence/lab13/vector-explain.txt.")
sub("Жаңарту және сақталған деректер")
p("embed_all тек жаңа/өзгерген мәтіндерді векторлайды; --all толық қайта есептейді. Абзац пен сөйлем шекаралары сақталады, ұзын сөйлемдер сөз шекарасында бөлінеді. Өзгерген мақала фрагменттері жойылады, қызметтің ескі векторы босатылады. Жазу алдында мәтін қайта тексеріледі.")
p("Қызметтер, бағалар және ережелер — оқу үшін дайындалған синтетикалық мысалдар. RAG пациенттерді, диагноздарды және қабылдау жазбаларын оқымайды. Бұрынғы клиникалық кестелердің саны мен мазмұны резервтік көшірмемен бірдей: 20 100 қабылдау, 60 000 жазба, 2 031 пациент профилі, 219 дәрігер. Қолданба рөлі superuser емес.", "small")


def question_table(cases):
    rows = [["№", "Сұрақ", "icontains\nRR", "fulltext\nRR", "vector\nRR", "hybrid\nRR"]]
    for case in cases:
        rows.append([case["id"], case["question"]] + [f"{case['methods'][method]['rr']:.2f}" for method in ("icontains", "fulltext", "vector", "hybrid")])
    table(rows, [22, WIDTH - 22 - 216, 54, 54, 54, 54])


page()
heading("Бағалау сұрақтары: 1-11")
p("Барлық әдіске бірдей эталон қолданылады. Тиісті қызметтердің slug тізімі knowledge/data/eval.json ішінде өлшеуге дейін берілген. Төменде RR — бірінші дұрыс нәтиженің кері орны: бірінші болса 1, екінші болса 0,5, табылмаса 0.")
question_table(search["cases"][:11])
p("Recall@5 = алғашқы бес нәтижедегі дұрыс қызмет саны / барлық тиісті қызмет саны. MRR = барлық сұрақтардағы RR орташа мәні. Бір сұрақта бірнеше дұрыс қызмет болуы мүмкін, мысалы көру қабілетін тексеру.", "small")

page()
heading("Бағалау сұрақтары: 12-21")
question_table(search["cases"][11:])
p("1-16 — клиникаға бейімделген негізгі сұрақтар; 17-21 — өз сұрақтары. Лекцияда аталған дүкеннің data/eval.json файлы тіркелмеген. Сондықтан клиникаға арналған 16+5 жиыны ашық белгіленіп жасалды; қолжетімсіз бастапқы жиын қолданылды деп мәлімделмейді.", "small")
sub("Нәтижені түсіндіру")
p("Вектор мен гибрид 21 сұрақта барлық тиісті қызметті top-5 ішінде тапты. Гибридтің MRR мәні жоғары: бірінші дұрыс жауап жиірек жоғары орналасады. Орысша «Общий анализ крови» сұрағында мәтіндік әдістер қазақша атауды таппады, вектор «Жалпы қан талдауы» қызметін бірінші шығарды.")
mistakes = [case for case in search["cases"] if case["methods"]["vector"]["rr"] < 1]
if mistakes:
    example = mistakes[0]
    p(f"Вектор да мінсіз емес: «{escape(example['question'])}» сұрағында бірінші дұрыс нәтиженің RR={example['methods']['vector']['rr']:.2f}. Top-5 ішінен табу мен бірінші орынға дұрыс шығару — екі түрлі сапа көрсеткіші.")
p("Шектеу: корпус пен эталон шағын, бір оқу жобасына арналған. Бұл 100% Recall@5 мәнін жаңа сұрақтарға жалпылауға болмайды. Векторлау шығынын қоспай, vector барлық жағдайда fulltext-тен жылдам деп қорытынды жасауға болмайды.", "small")

page()
heading("RAG: бес нақты бақылау жағдайы")
p(f"Жүйе ең жақын үш фрагментті алып, distance ≤ {rag['threshold']:.6f} шартын қолданады. Бос контекстте GPT шақырылмайды. Қалған контекст пен сұрақ қана сыртқы API-ға беріледі.")
rows = [["Сұрақ", "Нақты жауап", "Тексеру / токендер"]]
for case in rag["cases"]:
    response = case["result"]
    usage = response["usage"]
    outcome = "Күтілген" if case["refusal_matches"] else "Жалған бас тарту"
    status = f"{outcome}\ngrounded={response['grounded']}\nGPT={'иә' if response['llm_called'] else 'жоқ'}\n{usage['input_tokens']} кіріс / {usage['output_tokens']} шығыс"
    rows.append([case["question"], response["answer"], status])
table(rows, [135, WIDTH - 240, 105])
p("Үш мазмұнды жауаптағы тұжырымдар сақталған дереккөздермен қолмен салыстырылды: жеке құжат, бас тартуға дейінгі екі сағат, жұмыс күндеріндегі 08:00-18:00 кестесі. Нөмірленген үзінділерді сайтта ашып, толық мақалаға өтуге болады.", "small")
p("Нәтиже: 4/5 жағдайда күтілген мінез-құлық. Төлем туралы жауап анықтамалықта бар, бірақ үзінді қашықтық шегінен өтпегендіктен, жалған бас тарту болды. Белгісіз томограф моделі туралы сұраққа дұрыс бас тарту берілді, GPT шақырылған жоқ.", "small")

page()
heading("Шекті таңдау және қауіпсіздік")
selected = calibration["selected"]
p(f"Бөлек калибрлеу жиыны: 8 белгілі және 8 белгісіз сұрақ. Бес қорытынды RAG сұрағымен қиылыспайды. Таңдау ережесі: 3 × жалған өткізу + жалған алып тастау мәнін азайту. Таңдалған шек {selected['threshold']:.6f}: {selected['false_positive']} жалған өткізу, {selected['false_negative']} жалған алып тастау.")
payment = rag["cases"][2]
p(f"Қорытынды төлем сұрағының ең жақын үзінді қашықтығы {payment['nearest'][0]['distance']:.6f}, шектен жоғары. Бұл қауіпсіздікке басымдық берген шектің пайдалы ақпаратты да жоғалтуы мүмкін екенін көрсетеді. Нәтижені жақсарту үшін тәуелсіз сұрақтар жиынын кеңейтіп, шекті немесе қайта ранжирлеуді салыстыру қажет.")
table([
    ["Бақылау", "Іске асыру"],
    ["Құпия кілт", ".env және .local-backups Git-тен шығарылған. Кілт HTML/JSON/есепке кірмейді. Модель файлдары да жергілікті."],
    ["Дерек шекарасы", "Тек Service және жарияланған Article/Chunk. Пациенттер, телефондар, диагноздар, ішкі жазбалар контекстке кірмейді."],
    ["Жауапты тексеру", "[n] сілтемесінің болуы және нөмірінің берілген контекстке сәйкестігі. Қате болса сайт ескертеді."],
    ["Әрекеттер", "GPT-ге SQL орындау, құрал шақыру немесе жазбаларды өзгерту құқығы берілмейді. Контекст ішіндегі нұсқаулар сенімсіз дерек ретінде беріледі."],
    ["Лимит және шығын", "10 сұраныс/мин және 50/тәулік, HTML/API-ға ортақ тұрақты журнал. Таймаут, 450 output token, retry=0, store=False."],
    ["REST API", "q/question ұзындығы, әдіс және k≤20; авторизация және CSRF. 400/401/403/429/503 мәртебелері."],
], [110, WIDTH - 110])
p("grounded=True тек сілтеме құрылымын немесе бас тарту форматын тексереді. Ол әр сөйлемнің шын екенін дәлелдемейді. Қате нөмірді табу мен мағыналық галлюцинацияны толық анықтау бірдей емес.", "small")
p(f"Нақты шығын есебі: алдын ала 5 GPT шақыруы, қорытындыда {rag['api_calls']} және браузер формасында 1, барлығы {verification['api_calls_this_implementation']} қысқа шақыру. Жергілікті іздеу, калибрлеу және автотесттер GPT балансына әсер етпейді.", "small")

page()
heading("Тексеру және қорғау реті")
p("143 тест өтті, оның 25-і жаңа. Нақты PostgreSQL-да cosine distance, fulltext және жариялау сүзгісі тексерілді. Қосымша тексерулер: инкременттік индекстеу, мәтінді бөлу, CSRF, қате сілтемелер, API-валидация, 429, тәуліктік лимит, пайдаланушыларды бөлу және қате мәтіндерінде құпияны ашпау.")
p("Браузерде төрт баған, GPT формасы, дереккөзді ашу және толық мақалаға өту тексерілді. 390 px экранда құжат ені 390 px: көлденең тасу жоқ. Дәлелдер: evidence/lab13/screenshots және browser-checks.json.")
code("python manage.py runserver\npython manage.py eval_search\npython manage.py test knowledge --verbosity 2\nREPORT_INTEGRATION_TESTS=1 python manage.py test --verbosity 2")
table([
    ["Қадам", "Оқытушыға көрсету"],
    ["1", "/search/: «Общий анализ крови», төрт тәсіл, алғашқы бес нәтиже, қашықтық пен уақыт."],
    ["2", "models.py: VectorField/HNSW. embeddings.py: query:/passage:. search.py: RRF және CosineDistance."],
    ["3", "/ask/: құжаттар туралы сұрақ, [1] сілтемесі, толық мақала. Белгісіз томограф туралы бас тарту."],
    ["4", "/api/search/?q=ЭКГ&method=vector&k=5 және k=21 қате сұрағы (400). Лимит тесті (429)."],
    ["5", "21 сұрақтың Recall@5/MRR кестесі, бес RAG жағдайы және төлем туралы жалған бас тартудың себебі."],
], [40, WIDTH - 40])
p("Лекция критерийлері: орта/модель/векторлау 2; іздеу 1,5; бағалау 2; RAG 2; API 0,5; ауызша қорғау 2 балл. Бұл есеп баға қоймайды. Ауызша түсіндіру және екі сұраққа жауап беру студенттің қорғауында орындалады.", "small")
sub("Қорытынды және қайта іске қосу")
p("Емхана жобасында семантикалық іздеу мен дереккөзге сүйенген көмекші іске асырылды. Гибридтің MRR көрсеткіші жоғары болды. Қатаң RAG шегі шығынды азайтады, бірақ жалған бас тартуға әкеледі. Код, өлшемдер және осы шектеулер LAB13.md ішінде берілген. Жариялау пайдаланушы тексергеннен кейін ғана жасалады.")
p("Ресми дереккөздер: github.com/pgvector/pgvector; github.com/pgvector/pgvector-python; huggingface.co/intfloat/multilingual-e5-small; sbert.net/docs/installation.html. Лекция: Мұханбет А. А., ҚазҰУ, 13-апта, 25-36-слайдтар.", "small")

OUT.parent.mkdir(exist_ok=True)
SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=46, leftMargin=46, topMargin=44, bottomMargin=54,
    title="13-ЗС: Емханадағы векторлық іздеу және RAG", author="Мұратов Нұрдәулет").build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
