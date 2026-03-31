#!/usr/bin/env python3
"""
YouTube Transcript Extractor with Translation and Summarization
Extracts transcripts, translates to Vietnamese, and generates AI summaries.
"""

import os
import re
import sys
import json
import argparse
import unicodedata
from pathlib import Path
from datetime import datetime, timedelta

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    from youtube_transcript_api._errors import CouldNotRetrieveTranscript
except ImportError:
    print("Error: youtube-transcript-api not installed. Run: pip install youtube-transcript-api")
    sys.exit(1)

try:
    from deep_translator import GoogleTranslator as DeepGoogleTranslator
    HAS_DEEP_TRANSLATOR = True
except ImportError:
    HAS_DEEP_TRANSLATOR = False

try:
    import googletrans
    from googletrans import Translator as GooglyTranslator
    HAS_GOOGLETANS = True
except ImportError:
    HAS_GOOGLETANS = False

if not HAS_DEEP_TRANSLATOR and not HAS_GOOGLETANS:
    print("Error: No translation library available. Install one of:")
    print("  pip install deep-translator  (recommended)")
    print("  pip install googletrans>=4.0.0-rc1")
    sys.exit(1)

try:
    from transformers import pipeline
except ImportError:
    print("Error: transformers not installed. Run: pip install transformers torch")
    sys.exit(1)


def slugify(text: str) -> str:
    text = unicodedata.normalize('NFD', text)
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    text = text.strip('-')
    return text


class YouTubeTranscriptExtractor:
    def __init__(self, output_dir: str = "~/youtube-transcripts"):
        self.output_dir = Path(output_dir).expanduser()
        self.summarizer = None

    def extract_video_id(self, url: str) -> str:
        patterns = [
            r'(?:youtube\.com\/(?:[^\/]+\/.+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=)|youtu\.be\/)([^"&?\/\s]{11})',
            r'^([a-zA-Z0-9_-]{11})$'
        ]
        for pattern in patterns:
            match = re.match(pattern, url)
            if match:
                return match.group(1)
        raise ValueError(f"Invalid YouTube URL: {url}")

    def format_timestamp(self, seconds: float) -> str:
        td = timedelta(seconds=int(seconds))
        hours, remainder = divmod(td.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def get_timestamp_folder(self) -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def get_transcript(self, video_id: str) -> list[dict]:
        try:
            api = YouTubeTranscriptApi()
            transcript = api.fetch(video_id).to_raw_data()
            return transcript
        except CouldNotRetrieveTranscript as e:
            raise ValueError(f"Could not retrieve transcript: {str(e)}")
        except Exception as e:
            raise ValueError(f"Failed to get transcript: {str(e)}")

    def format_transcript_text(self, transcript: list[dict]) -> str:
        lines = []
        current_time = None
        for entry in transcript:
            start = entry['start']
            text = entry['text'].replace('\n', ' ').strip()

            if start - (current_time or 0) >= 30 or current_time is None:
                timestamp = self.format_timestamp(start)
                lines.append(f"\n[{timestamp}]\n")
                current_time = start

            lines.append(f"{text}")

        return '\n'.join(lines).strip()

    def translate_to_vietnamese(self, text: str, chunk_size: int = 4500) -> str:
        chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
        translated_chunks = []

        print(f"Translating {len(chunks)} chunks to Vietnamese...")
        for i, chunk in enumerate(chunks, 1):
            translated = None
            error_msg = None

            if HAS_DEEP_TRANSLATOR:
                try:
                    translator = DeepGoogleTranslator(source='en', target='vi')
                    translated = translator.translate(chunk)
                    print(f"  Chunk {i}/{len(chunks)} done (deep-translator)")
                except Exception as e:
                    error_msg = str(e)
                    print(f"  Warning: deep-translator failed for chunk {i}: {e}")

            if translated is None and HAS_GOOGLETANS:
                try:
                    translator = GooglyTranslator()
                    result = translator.translate(chunk, src='en', dest='vi')
                    translated = result.text
                    print(f"  Chunk {i}/{len(chunks)} done (googletrans fallback)")
                except Exception as e:
                    print(f"  Warning: googletrans fallback also failed for chunk {i}: {e}")

            if translated:
                translated_chunks.append(translated)
            else:
                translated_chunks.append(f"[Translation failed for this chunk: {error_msg}]")

        return '\n'.join(translated_chunks)

    def get_summarizer(self):
        if self.summarizer is None:
            print("Loading summarization model (facebook/bart-large-cnn)...")
            self.summarizer = pipeline(
                "summarization",
                model="facebook/bart-large-cnn",
                device=-1
            )
        return self.summarizer

    def extract_clean_text(self, transcript_text: str) -> str:
        text_lines = []
        for line in transcript_text.split('\n'):
            if re.match(r'\[\d{2}:\d{2}\]', line):
                text_part = re.sub(r'^\[\d{2}:\d{2}\]\s*', '', line)
                if text_part:
                    text_lines.append(text_part)
            elif line.strip():
                text_lines.append(line)
        return ' '.join(text_lines)

    def generate_summary_content(self, transcript_text: str, metadata: dict) -> str:
        clean_text = self.extract_clean_text(transcript_text)
        word_count = len(clean_text.split())

        sentences = re.split(r'[.!?]+', clean_text)
        important_keywords = [
            'important', 'key', 'main', 'first', 'second', 'finally',
            'step', 'how to', 'what is', 'why', 'tip', 'trick',
            'learn', 'understand', 'remember', 'note', 'because',
            'best', 'worst', 'better', 'vs', 'compare', 'example'
        ]

        key_points = []
        seen = set()
        for s in sentences:
            s = s.strip()
            if len(s) > 50 and any(kw in s.lower() for kw in important_keywords):
                if s.lower()[:50] not in seen:
                    seen.add(s.lower()[:50])
                    key_points.append(s)
        key_points = key_points[:10]

        insights = []
        if 'step' in clean_text.lower() or 'how to' in clean_text.lower():
            insights.append("- Video có hướng dẫn từng bước")
        if '?' in clean_text:
            insights.append("- Video trả lời các câu hỏi quan trọng")
        if word_count > 2000:
            insights.append("- Video dài, chứa nhiều thông tin chi tiết")
        else:
            insights.append("- Video ngắn gọn, tập trung vào điểm chính")
        insights.append(f"- Tổng số từ: ~{word_count} từ")

        overview = clean_text[:300] + '...' if len(clean_text) > 300 else clean_text

        title = metadata.get('title') or 'Unknown Title'
        channel = metadata.get('channel') or 'Unknown Channel'
        url = metadata.get('url') or ''

        summary_content = f"""# {title} - Tóm tắt

**Tiêu đề gốc:** {title}
**Kênh:** {channel}
**Link:** {url}
**Độ dài:** ~{word_count} từ
**Ngày tạo:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

---

## Tổng quan

{overview}

## Các điểm chính

"""

        for i, point in enumerate(key_points, 1):
            summary_content += f"{i}. {point.strip()}\n\n"

        summary_content += """## Insights

"""
        for insight in insights:
            summary_content += f"{insight}\n"

        summary_content += """

## Hành động tiếp theo

- Đọc lại transcript gốc để hiểu sâu hơn
- Thực hành các concepts được đề cập
- Lưu vào folder knowledge base phù hợp
- Chia sẻ với người khác nếu thấy hữu ích

---

*Tự động tạo bởi YouTube Transcript Skill*
"""

        return summary_content

    def extract_video_info(self, video_id: str) -> dict:
        try:
            import urllib.request
            import json

            url = f"https://noembed.com/embed?url=https://www.youtube.com/watch?v={video_id}"
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.loads(response.read().decode())
                return {
                    'title': data.get('title', ''),
                    'channel': data.get('author_name', ''),
                    'url': f"https://www.youtube.com/watch?v={video_id}"
                }
        except Exception:
            pass
        return {'title': '', 'channel': '', 'url': f"https://www.youtube.com/watch?v={video_id}"}

    def get_output_folder(self, title: str, video_id: str) -> Path:
        timestamp = self.get_timestamp_folder()
        if title:
            slug = slugify(title)
            folder_name = f"{slug}_{timestamp}"
        else:
            folder_name = f"{video_id}_{timestamp}"
        return self.output_dir / folder_name

    def save_metadata_json(self, output_folder: Path, video_id: str, info: dict) -> Path:
        output_path = output_folder / "00_metadata.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        metadata = {
            'video_id': video_id,
            'title': info.get('title', ''),
            'channel': info.get('channel', ''),
            'url': info.get('url', f"https://www.youtube.com/watch?v={video_id}"),
            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        print(f"Saved: {output_path}")
        return output_path

    def save_text_file(self, output_folder: Path, content: str, filename: str) -> Path:
        output_path = output_folder / filename
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f"Saved: {output_path}")
        return output_path

    def process(self, youtube_url: str, translate: bool = True, summarize: bool = True):
        print(f"\nProcessing: {youtube_url}\n")

        video_id = self.extract_video_id(youtube_url)
        print(f"Video ID: {video_id}")

        video_info = self.extract_video_info(video_id)
        if video_info['title']:
            print(f"Title: {video_info['title']}")

        output_folder = self.get_output_folder(video_info['title'], video_id)
        print(f"Output folder: {output_folder}")

        print("\nFetching transcript...")
        transcript = self.get_transcript(video_id)
        original_text = self.format_transcript_text(transcript)
        print(f"Transcript length: {len(original_text)} characters")

        self.save_metadata_json(output_folder, video_id, video_info)
        self.save_text_file(output_folder, original_text, "01_original.txt")

        if summarize:
            print("\nTranslating to Vietnamese...")
            vietnamese_text = self.translate_to_vietnamese(original_text)
            self.save_text_file(output_folder, vietnamese_text, "02_translation.txt")

            print("\nGenerating summary...")
            summary_content = self.generate_summary_content(vietnamese_text, video_info)
            self.save_text_file(output_folder, summary_content, "03_summary.md")

        print(f"\nDone! Files saved to: {output_folder}")
        return str(output_folder)


def main():
    parser = argparse.ArgumentParser(
        description="YouTube Transcript Extractor with Translation and Summarization"
    )
    parser.add_argument(
        "url",
        help="YouTube video URL or video ID"
    )
    parser.add_argument(
        "--output", "-o",
        default="~/youtube-transcripts",
        help="Output directory (default: ~/youtube-transcripts)"
    )
    parser.add_argument(
        "--no-summarize",
        action="store_true",
        help="Skip AI summarization (only fetch transcript)"
    )

    args = parser.parse_args()

    extractor = YouTubeTranscriptExtractor(output_dir=args.output)

    try:
        output_path = extractor.process(
            args.url,
            summarize=not args.no_summarize
        )
        print(f"\nOutput directory: {output_path}")
    except ValueError as e:
        print(f"\nError: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user.")
        sys.exit(130)


if __name__ == "__main__":
    main()