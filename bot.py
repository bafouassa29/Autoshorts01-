import os
import json
import time
import random
import asyncio
import subprocess
import requests
import edge_tts
from google import genai
from google.genai import types
from google.genai import errors

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY")
MAKE_WEBHOOK_URL = os.environ.get("MAKE_WEBHOOK_URL")

for name, value in [
    ("GEMINI_API_KEY", GEMINI_API_KEY),
    ("PIXABAY_API_KEY", PIXABAY_API_KEY),
    ("MAKE_WEBHOOK_URL", MAKE_WEBHOOK_URL),
]:
    if not value:
        raise RuntimeError(f"المتغير {name} غير موجود في الـ Secrets")

client = genai.Client(api_key=GEMINI_API_KEY)

# النموذج الأول هو الأساسي، والثاني احتياطي إذا استمر الفشل
MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

# مواضيع متنوعة عن العقل البشري والطبيعة، يُختار منها موضوع عشوائي في كل تشغيل
TOPICS = [
    "كيف يتعامل الدماغ مع الخوف",
    "لماذا ننسى الأحلام بعد الاستيقاظ",
    "تأثير النوم على الذاكرة",
    "كيف تتكوّن العادات في الدماغ",
    "لماذا نشعر بالملل",
    "الفرق بين الذاكرة قصيرة المدى وطويلة المدى",
    "تأثير الموسيقى على المزاج",
    "لماذا نتثاءب ولماذا ينتقل التثاؤب بالعدوى",
    "كيف يؤثر التوتر على الجسم والعقل",
    "قوة التفكير الإيجابي والتوقعات على الأداء",
    "لماذا نحكم على الناس من الانطباع الأول",
    "كيف يخدعنا الدماغ في الأوهام البصرية",
    "تأثير الألوان على المشاعر",
    "لماذا نشعر بالحنين إلى الماضي",
    "كيف يتعلم الدماغ لغة جديدة",
    "تأثير الابتسام على الحالة النفسية",
    "لماذا يصعب علينا تأجيل المتعة",
    "الدماغ والإبداع: متى تأتي الأفكار الجديدة",
    "كيف تؤثر العزلة على الإنسان",
    "لماذا نتذكر الأحداث الصادمة بوضوح",
    "أسرار الأشجار وكيف تتواصل مع بعضها",
    "كيف تتنقل الطيور المهاجرة آلاف الكيلومترات",
    "ذكاء الأخطبوط وقدراته المذهلة",
    "لماذا يتغير لون أوراق الشجر في الخريف",
    "كيف ينام الدلفين دون أن يغرق",
    "أعماق المحيط وكائناتها الغريبة",
    "كيف تتواصل النحلة مع خلية النحل بالرقص",
    "لماذا السماء زرقاء والغروب أحمر",
    "كيف تتكوّن الأمطار والغيوم",
    "قدرات النمل الجماعية المدهشة",
    "الفطريات وشبكة الاتصال تحت الأرض",
    "كيف تعيش الحيوانات في الصحراء",
    "لماذا ينام بعض الحيوانات شتاءً طويلاً",
    "الحيتان وأغانيها في أعماق البحر",
    "كيف تشعر النباتات بالضوء والجاذبية",
    "الحواس الخارقة عند بعض الحيوانات",
    "كيف تنجو الكائنات في البيئات القاسية",
    "لماذا يتوهج بعض الكائنات في الظلام",
    "العلاقة بين الإنسان والطبيعة وتأثيرها على الصحة النفسية",
    "كيف يؤثر المشي في الطبيعة على الدماغ",
]

# أشكال مختلفة للفيديو حتى لا تتشابه الفيديوهات
FORMATS = [
    "ابدأ بسؤال مشوّق يثير الفضول، ثم اشرح الإجابة تدريجياً، واختم بمعلومة تفاجئ المشاهد.",
    "ابدأ بخرافة شائعة يصدّقها الناس، ثم اكشف الحقيقة العلمية، واختم بنصيحة عملية.",
    "اروِ المعلومة على شكل قصة قصيرة ذات بداية وذروة ونهاية.",
    "قدّم ثلاث حقائق مذهلة متتالية عن الموضوع، واختم بالأغرب منها.",
    "ابدأ بتجربة بسيطة يستطيع المشاهد تخيّلها أو تجربتها، ثم فسّر ما يحدث علمياً.",
    "ابدأ بمقارنة بين أمرين يبدوان متشابهين ثم وضّح الفرق المدهش بينهما.",
]


HISTORY_FILE = "history.json"


def load_history():
    """يقرأ قائمة المواضيع المنشورة سابقاً (قائمة فارغة إذا لم يوجد الملف أو كان تالفاً)."""
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def pick_topic(history):
    """يختار موضوعاً لم يُنشر بعد؛ وإذا استُهلكت كل المواضيع تبدأ الدورة من جديد."""
    remaining = [t for t in TOPICS if t not in history]
    if not remaining:
        print("انتهت كل المواضيع، سنبدأ دورة جديدة.")
        history = []
        remaining = list(TOPICS)
    return random.choice(remaining), history


def generate_script(topic):
    prompt = """
    اكتب سكريبت لفيديو قصير (YouTube Short) مدته حوالي 45 ثانية باللغة العربية الفصحى البسيطة والمشوقة، في مجال المعلومات عن العقل البشري والطبيعة.
    موضوع هذا الفيديو: __TOPIC__
    أسلوب العرض: __FORMAT__
    اعتمد على معلومات علمية صحيحة ومعروفة فقط، ولا تختلق أرقاماً أو دراسات أو أسماء علماء.
    يجب أن يكون الرد بصيغة JSON فقط ويحتوي على الحقول التالية:
    {
        "title": "عنوان جذاب مع هاشتاق #Shorts",
        "description": "وصف قصير للفيديو مع هاشتاقات مناسبة",
        "scenes": [
            {
                "narration": "الجملة التي سيقرأها المعلق الصوتي في هذا المشهد (من 15 إلى 20 كلمة تقريباً، جملتان قصيرتان ومباشرتان)",
                "search_query": "كلمة واحدة باللغة الإنجليزية فقط للبحث عن فيديو خلفية مناسب للمشهد (مثل: forest أو brain أو space أو ocean)"
            }
        ]
    }
    اجعل عدد المشاهد 6 مشاهد فقط، وكلمة البحث مختلفة في كل مشهد.
    شروط مهمة جداً لحقل narration (لأنه سيُقرأ بواسطة محرك صوتي):
    - اكتبه مشكولاً بالكامل بالحركات (فتحة وضمة وكسرة وسكون وشدة وتنوين) على كل كلمة، لضمان النطق الصحيح.
    - اكتب الأرقام بالحروف (مثل: "ثَلَاثُونَ") ولا تستخدم الأرقام ولا الرموز ولا الاختصارات.
    - لا تضع هاشتاقات ولا إيموجي ولا علامات اقتباس داخل narration.
    أما title و description فاكتبهما بدون تشكيل.
    """
    video_format = random.choice(FORMATS)
    print(f"الموضوع: {topic}")
    prompt = prompt.replace("__TOPIC__", topic).replace("__FORMAT__", video_format)
    last_error = None
    for model in MODELS:
        for attempt in range(5):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )
                clean_text = (
                    response.text.strip()
                    .removeprefix("```json")
                    .removesuffix("```")
                    .strip()
                )
                data = json.loads(clean_text)
                if isinstance(data, list) and data:
                    data = data[0]
                if not isinstance(data, dict) or not data.get("scenes"):
                    raise ValueError("رد Gemini لا يحتوي على scenes")
                return data
            except (errors.ServerError, errors.ClientError, ValueError, json.JSONDecodeError) as e:
                last_error = e
                # النموذج غير موجود أو غير متاح: لا فائدة من التكرار، ننتقل للنموذج التالي فوراً
                if isinstance(e, errors.ClientError) and getattr(e, "code", None) == 404:
                    print(f"{model}: النموذج غير متاح، سننتقل إلى النموذج التالي.")
                    break
                wait = 15 * (attempt + 1)  # 15، 30، 45، 60، 75 ثانية
                print(f"{model}: خطأ ({e})، إعادة المحاولة بعد {wait} ثانية...")
                time.sleep(wait)
    raise last_error


async def generate_audio(text, output_file):
    voice = "ar-SA-HamedNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+5%")
    await communicate.save(output_file)


def download_pixabay_video(query, output_file):
    base_url = "https://pixabay.com" + "/api/videos/"
    params = {
        "key": PIXABAY_API_KEY,
        "q": query,
        "per_page": 3
    }
    res = requests.get(base_url, params=params, timeout=30)
    res.raise_for_status()
    hits = res.json().get("hits", [])

    if not hits:
        params["q"] = "nature"
        res = requests.get(base_url, params=params, timeout=30)
        res.raise_for_status()
        hits = res.json().get("hits", [])

    if not hits:
        raise RuntimeError(f"لا توجد نتائج في Pixabay للكلمة: {query}")

    videos = hits[0]["videos"]
    # نختار أصغر حجم مناسب لنحافظ على حجم الملف النهائي صغيراً
    video_url = next(
        (videos[k]["url"] for k in ("small", "medium", "tiny", "large")
         if videos.get(k) and videos[k].get("url")),
        None,
    )
    if not video_url:
        raise RuntimeError(f"لا يوجد رابط فيديو صالح للكلمة: {query}")

    vid_data = requests.get(video_url, timeout=60)
    vid_data.raise_for_status()
    with open(output_file, "wb") as f:
        f.write(vid_data.content)


def get_audio_duration(audio_file):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_file
    ]
    result = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True
    )
    return float(result.stdout.strip())


MAX_UPLOAD_MB = 4.5  # حد Make.com للـ webhook هو 5 ميغابايت، نترك هامش أمان


def shrink_to_limit(video_file, max_mb=MAX_UPLOAD_MB):
    """إذا كان الفيديو أكبر من الحد، يعيد ترميزه بمعدل بت محسوب ليصبح أصغر من الحد."""
    limit = max_mb * 1024 * 1024
    if os.path.getsize(video_file) <= limit:
        return video_file

    duration = get_audio_duration(video_file)
    audio_kbps = 64
    total_kbps = (limit * 8 / duration) / 1000
    video_kbps = int((total_kbps - audio_kbps) * 0.9)
    out_file = "final_small.mp4"

    for attempt in range(4):
        video_kbps = max(video_kbps, 150)
        print(f"الفيديو كبير، إعادة الترميز بمعدل {video_kbps} kbps (محاولة {attempt + 1})...")
        subprocess.run([
            "ffmpeg", "-y", "-i", video_file,
            "-vf", "scale=720:1280",
            "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", f"{video_kbps}k", "-maxrate", f"{int(video_kbps * 1.2)}k",
            "-bufsize", f"{video_kbps * 2}k", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", f"{audio_kbps}k",
            "-movflags", "+faststart", out_file
        ], check=True)
        if os.path.getsize(out_file) <= limit:
            return out_file
        video_kbps = int(video_kbps * 0.75)

    raise RuntimeError("تعذر تصغير الفيديو إلى أقل من الحد المسموح في Make.com")


async def main():
    history = load_history()
    topic, history = pick_topic(history)
    print("1. جاري كتابة السكريبت...")
    data = generate_script(topic)

    scene_clips = []

    for i, scene in enumerate(data["scenes"]):
        print(f"2. معالجة المشهد {i+1}: {scene['search_query']}...")
        audio_file = f"audio_{i}.mp3"
        raw_video = f"raw_{i}.mp4"
        clip_file = f"clip_{i}.mp4"

        await generate_audio(scene["narration"], audio_file)
        download_pixabay_video(scene["search_query"], raw_video)

        duration = get_audio_duration(audio_file)

        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", raw_video,
            "-i", audio_file,
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
            "-c:v", "libx264", "-crf", "28", "-preset", "veryfast",
            "-t", str(duration), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "2",
            "-shortest", clip_file
        ]
        subprocess.run(ffmpeg_cmd, check=True)
        scene_clips.append(clip_file)

    print("3. جاري دمج المشاهد لإنتاج الفيديو النهائي...")
    with open("concat_list.txt", "w") as f:
        for clip in scene_clips:
            f.write(f"file '{clip}'\n")

    final_video = "final_short.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", "concat_list.txt", "-c", "copy", final_video
    ], check=True)

    upload_file = shrink_to_limit(final_video)
    size_mb = os.path.getsize(upload_file) / (1024 * 1024)
    print(f"حجم الفيديو النهائي: {size_mb:.2f} ميغابايت")

    print("4. جاري إرسال الفيديو والبيانات مباشرة إلى Make.com...")
    with open(upload_file, "rb") as video_file:
        files = {
            "video": ("final_short.mp4", video_file, "video/mp4")
        }
        form_data = {
            "title": data["title"],
            "description": data["description"]
        }
        res = requests.post(MAKE_WEBHOOK_URL, data=form_data, files=files, timeout=120)
        res.raise_for_status()
        print(f"تم الإرسال بنجاح تام! كود الاستجابة: {res.status_code}")

    history.append(topic)
    save_history(history)
    print(f"تم حفظ الموضوع في السجل ({len(history)} من {len(TOPICS)}).")


if __name__ == "__main__":
    asyncio.run(main())
