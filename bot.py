import os
import json
import time
import asyncio
import subprocess
import urllib.parse
import requests
import edge_tts
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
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
                "image_prompt": "وصف قصير جدا من 8 كلمات بالإنجليزية لصورة سينمائية تعبر عن المشهد"
            }
        ]
    }
    اجعل عدد المشاهد 4 مشاهد فقط.
    """
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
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

def generate_image(prompt, output_file):
    clean_prompt = prompt + ", vertical 9:16, cinematic lighting, 8k, no text"
    encoded_prompt = urllib.parse.quote(clean_prompt)
    base_url = "https://" + "image.pollinations.ai" + "/prompt/"
    # تم حذف nologo=true لتجنب خطأ 402، وسنقص الشعار تلقائياً في FFmpeg
    url = base_url + encoded_prompt + "?width=1080&height=1920&model=flux"
    
    for attempt in range(3):
        response = requests.get(url, timeout=60)
        if response.status_code == 200:
            with open(output_file, "wb") as f:
                f.write(response.content)
            return
        print(f"إعادة محاولة توليد الصورة ({attempt+1}/3)...")
        time.sleep(5)
    response.raise_for_status()

def get_audio_duration(audio_file):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_file
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return float(result.stdout)

def upload_to_catbox(file_path):
    url = "https://" + "catbox.moe" + "/user/api.php"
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
        print(f"2. معالجة المشهد {i+1}...")
        audio_file = f"audio_{i}.mp3"
        image_file = f"image_{i}.jpg"
        clip_file = f"clip_{i}.mp4"
        
        await generate_audio(scene["narration"], audio_file)
        generate_image(scene["image_prompt"], image_file)
        time.sleep(4)  # انتظار بسيط بين الصور لتجنب حظر الخادم
        
        duration = get_audio_duration(audio_file)
        
        # قص 6% من حواف الصورة (crop) لإزالة شعار pollinations أسفل اليمين بالكامل ثم تطبيق حركة التقريب
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_file,
            "-i", audio_file,
            "-vf", f"crop=iw*0.92:ih*0.92,scale=1080:1920,zoompan=z='min(zoom+0.001,1.15)':d={int(duration*25)}:s=1080x1920,fps=25",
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
