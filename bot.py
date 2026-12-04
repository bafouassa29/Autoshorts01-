import os
import json
import asyncio
import subprocess
import urllib.parse
import requests
import edge_tts
from google import genai
from google.genai import types

# 1. إعداد المفاتيح والروابط
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
MAKE_WEBHOOK_URL = os.environ.get("MAKE_WEBHOOK_URL")

client = genai.Client(api_key=GEMINI_API_KEY)

# 2. تحميل خط عربي لضمان عمل الترجمة في FFmpeg
FONT_PATH = "Cairo-Bold.ttf"
if not os.path.exists(FONT_PATH):
    font_url = "https://github.com"
    r = requests.get(font_url)
    with open(FONT_PATH, "wb") as f:
        f.write(r.content)

# 3. توليد السكريبت والبيانات الوصفية عبر Gemini 2.5 Flash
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
                "image_prompt": "وصف دقيق باللغة الإنجليزية لتوليد صورة عمودية سينمائية تعبر عن المشهد، بدون أي نصوص مكتوبة داخل الصورة"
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

# 4. توليد الصوت لكل مشهد
async def generate_audio(text, output_file):
    # صوت عربي رجالي احترافي (يمكن تغييره إلى ar-SA-ZariyahNeural لصوت نسائي)
    voice = "ar-SA-HamedNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+5%")
    await communicate.save(output_file)

# 5. توليد الصورة عبر Pollinations.ai
def generate_image(prompt, output_file):
    encoded_prompt = urllib.parse.quote(prompt + ", vertical 9:16, cinematic lighting, 8k resolution, photorealistic, no text")
    url = f"https://pollinations.ai{encoded_prompt}?width=1080&height=1920&nologo=true"
    response = requests.get(url, timeout=60)
    with open(output_file, "wb") as f:
        f.write(response.content)

# 6. الحصول على مدة الصوت بدقة
def get_audio_duration(audio_file):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_file
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return float(result.stdout)

# 7. رفع الفيديو النهائي إلى Catbox.moe للحصول على رابط مباشر
def upload_to_catbox(file_path):
    url = "https://catbox.moe"
    with open(file_path, "rb") as f:
        response = requests.post(
            url,
            data={"reqtype": "fileupload"},
            files={"fileToUpload": f},
            timeout=120
        )
    return response.text.strip()

async def main():
    print("1. جاري كتابة السكريبت...")
    data = generate_script()
    
    scene_clips = []
    
    for i, scene in enumerate(data["scenes"]):
        print(f"2. معالجة المشهد {i+1}...")
        audio_file = f"audio_{i}.mp3"
        image_file = f"image_{i}.jpg"
        clip_file = f"clip_{i}.mp4"
        
        await generate_audio(scene["narration"], audio_file)
        generate_image(scene["image_prompt"], image_file)
        
        duration = get_audio_duration(audio_file)
        
        # إنشاء فيديو للمشهد مع حركة تقريب بطيئة (Zoom) ودمج الصوت
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_file,
            "-i", audio_file,
            "-vf", f"scale=1080:1920,zoompan=z='min(zoom+0.001,1.15)':d={int(duration*25)}:s=1080x1920,fps=25",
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
