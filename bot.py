import os
import json
import asyncio
import subprocess
import requests
import edge_tts
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY")
MAKE_WEBHOOK_URL = os.environ.get("MAKE_WEBHOOK_URL")

client = genai.Client(api_key=GEMINI_API_KEY)

def generate_script():
    prompt = """
    اكتب سكريبت لفيديو قصير (YouTube Short) مدته حوالي 30-40 ثانية باللغة العربية الفصحى البسيطة والمشوقة عن معلومة نفسية أو حقيقة علمية مذهلة.
    يجب أن يكون الرد بصيغة JSON فقط ويحتوي على الحقول التالية:
    {
        "title": "عنوان جذاب مع هاشتاق #Shorts",
        "description": "وصف قصير للفيديو مع هاشتاقات مناسبة",
        "scenes": [
            {
                "narration": "الجملة التي سيقرأها المعلق الصوتي في هذا المشهد (قصيرة ومباشرة)",
                "search_query": "كلمة أو كلمتان باللغة الإنجليزية فقط للبحث عن فيديو خلفية مناسب للمشهد (مثل: forest أو brain أو space أو ocean)"
            }
        ]
    }
    اجعل عدد المشاهد 4 مشاهد فقط.
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    return json.loads(response.text)

async def generate_audio(text, output_file):
    voice = "ar-SA-HamedNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+5%")
    await communicate.save(output_file)

def download_pixabay_video(query, output_file):
    base_url = "https://pixabay.com"
    params = {
        "key": PIXABAY_API_KEY,
        "q": query,
        "per_page": 3
    }
    res = requests.get(base_url, params=params, timeout=30)
    res.raise_for_status()
    hits = res.json().get("hits", [])
    
    # إذا لم يجد نتائج للكلمة المحددة، يبحث عن خلفية عامة جذابة
    if not hits:
        params["q"] = "nature abstract"
        res = requests.get(base_url, params=params, timeout=30)
        res.raise_for_status()
        hits = res.json().get("hits", [])

    videos = hits[0]["videos"]
    # اختيار جودة HD متوسطة أو كبيرة لضمان سرعة التحميل ونقاء الصورة
    video_info = videos.get("medium") or videos.get("large") or videos.get("small")
    video_url = video_info["url"]
    
    vid_data = requests.get(video_url, timeout=60)
    vid_data.raise_for_status()
    with open(output_file, "wb") as f:
        f.write(vid_data.content)

def get_audio_duration(audio_file):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_file
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return float(result.stdout)

def upload_to_catbox(file_path):
    url = "https://catbox.moe"
    with open(file_path, "rb") as f:
        response = requests.post(
            url,
            data={"reqtype": "fileupload"},
            files={"fileToUpload": f},
            timeout=120
        )
    response.raise_for_status()
    return response.text.strip()

async def main():
    print("1. جاري كتابة السكريبت...")
    data = generate_script()
    
    scene_clips = []
    
    for i, scene in enumerate(data["scenes"]):
        print(f"2. معالجة المشهد {i+1}: {scene['search_query']}...")
        audio_file = f"audio_{i}.mp3"
        raw_video = f"raw_{i}.mp4"
        clip_file = f"clip_{i}.mp4"
        
        await generate_audio(scene["narration"], audio_file)
        download_pixabay_video(scene["search_query"], raw_video)
        
        duration = get_audio_duration(audio_file)
        
        # قص وتوحيد مقاس الفيديو ليتطابق مع مدة الصوت ومقاس الشورتس 1080x1920
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", raw_video,
            "-i", audio_file,
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
            "-c:v", "libx264", "-t", str(duration), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", clip_file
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

    print("4. جاري رفع الفيديو إلى Catbox...")
    video_url = upload_to_catbox(final_video)
    print(f"رابط الفيديو المباشر: {video_url}")

    print("5. جاري إرسال البيانات إلى Make.com...")
    payload = {
        "video_url": video_url,
        "title": data["title"],
        "description": data["description"]
    }
    res = requests.post(MAKE_WEBHOOK_URL, json=payload)
    print(f"تم الإرسال بنجاح! كود الاستجابة: {res.status_code}")

if __name__ == "__main__":
    asyncio.run(main())
