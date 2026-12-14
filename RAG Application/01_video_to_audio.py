# Convert MP4 videos to MP3 audio.
import os
import subprocess

# Videos folder
videos = os.listdir("vedios")

# Audio folder
os.makedirs("audios", exist_ok=True)

# MP4 to MP3 conversion
for video in videos:

    if video.endswith(".mp4"):

        name = os.path.splitext(video)[0]

        if os.path.isfile(f"audios/{name}.mp3"):
            continue

        subprocess.run([
            "ffmpeg",
            "-i", f"vedios/{video}",
            f"audios/{name}.mp3"
        ], check=True)

        print(f"{name} Converted Successfully")
