import os
import subprocess
import tempfile
from pathlib import Path

import cloudinary
import cloudinary.uploader
import requests

cloudinary.config(
    cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
    api_key=os.environ["CLOUDINARY_API_KEY"],
    api_secret=os.environ["CLOUDINARY_API_SECRET"],
    secure=True
)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "test.mp4"

        subprocess.run([
            "ffmpeg",
            "-y",
            "-f", "lavfi",
            "-i", "color=c=blue:s=720x1280:d=3",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            str(video)
        ], check=True)

        print("Uploading test video...")

        result = cloudinary.uploader.upload(
            str(video),
            resource_type="video",
            folder="trendpulse_test"
        )

        url = result["secure_url"]

        response = requests.get(
            url,
            stream=True,
            timeout=30
        )
        response.raise_for_status()
        response.close()

        print("Cloudinary upload successful!")
        print("Video URL:", url)

        cloudinary.uploader.destroy(
            result["public_id"],
            resource_type="video"
        )

        print("Test video deleted successfully!")

if __name__ == "__main__":
    main()
