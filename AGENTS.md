# YouTube Transcript Agent Implementation Guide

Detailed implementation reference for AI agents handling YouTube transcript extraction.

---

## Complete Python Implementation

```python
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
    from deep_translator import GoogleTranslator
except ImportError:
    print("Error: deep-translator not installed. Run: pip install deep-translator")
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
        self.translator = GoogleTranslator(source='en', target='vi')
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
            duration = entry['duration']
            text = entry['text'].replace('\n', ' ').strip()

            if start - (current_time or 0) >= 30 or current_time is None:
                timestamp = self.format_timestamp(start)
                lines.append(f"\n## [{timestamp}]\n")
                current_time = start

            lines.append(f" {text}")

        return ''.join(lines).strip()

    def translate_to_vietnamese(self, text: str, chunk_size: int = 4500) -> str:
        chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
        translated_chunks = []

        print(f"Translating {len(chunks)} chunks to Vietnamese...")
        for i, chunk in enumerate(chunks, 1):
            try:
                translated = self.translator.translate(chunk)
                translated_chunks.append(translated)
                print(f"  Chunk {i}/{len(chunks)} done")
            except Exception as e:
                print(f"  Warning: Failed to translate chunk {i}: {e}")
                translated_chunks.append(f"[Translation failed for this chunk]")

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

    def summarize_text(self, text: str, max_chunk: int = 1000) -> str:
        try:
            summarizer = self.get_summarizer()
            chunks = [text[i:i+max_chunk] for i in range(0, min(len(text), 3000), max_chunk)]

            if not chunks:
                return "Text too short to summarize."

            print(f"Summarizing {len(chunks)} chunks...")
            summaries = []

            for i, chunk in enumerate(chunks[:3], 1):
                result = summarizer(
                    chunk,
                    max_length=200,
                    min_length=80,
                    do_sample=False
                )
                summaries.append(result[0]['summary_text'])
                print(f"  Chunk {i}/{min(len(chunks), 3)} done")

            full_summary = ' '.join(summaries)

            if len(full_summary) > 500:
                result = summarizer(
                    full_summary,
                    max_length=200,
                    min_length=80,
                    do_sample=False
                )
                return result[0]['summary_text']

            return full_summary

        except Exception as e:
            print(f"Warning: Summarization failed: {e}")
            return "[Summarization failed - see full transcript below]"

    def extract_video_title(self, video_id: str) -> str:
        try:
            import urllib.request
            import json

            url = f"https://noembed.com/embed?url=https://www.youtube.com/watch?v={video_id}"
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.loads(response.read().decode())
                if 'title' in data:
                    return data['title']
        except Exception:
            pass
        return ""

    def get_output_folder(self, title: str, video_id: str) -> Path:
        timestamp = self.get_timestamp_folder()
        if title:
            slug = slugify(title)
            folder_name = f"{slug}_{timestamp}"
        else:
            folder_name = f"{video_id}_{timestamp}"
        return self.output_dir / folder_name

    def create_markdown_file(self, output_folder: Path, content: str, filename: str, title: str = "", video_id: str = ""):
        output_path = output_folder / filename
        output_path.parent.mkdir(parents=True, exist_ok=True)

        header = f"# {title or 'Untitled'}\n\n"
        header += f"**Video ID:** {video_id}\n"
        header += f"**URL:** https://www.youtube.com/watch?v={video_id}\n\n"
        header += "---\n\n"

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        footer = f"\n\n---\n*Generated by YouTube Transcript Skill - {timestamp}*"

        full_content = header + content + footer

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(full_content)

        print(f"Saved: {output_path}")
        return output_path

    def process(self, youtube_url: str, translate: bool = True, summarize: bool = True):
        print(f"\nProcessing: {youtube_url}\n")

        video_id = self.extract_video_id(youtube_url)
        print(f"Video ID: {video_id}")

        title = self.extract_video_title(video_id)
        if title:
            print(f"Title: {title}")

        output_folder = self.get_output_folder(title, video_id)
        print(f"Output folder: {output_folder}")

        print("\nFetching transcript...")
        transcript = self.get_transcript(video_id)
        original_text = self.format_transcript_text(transcript)
        print(f"Transcript length: {len(original_text)} characters")

        self.create_markdown_file(
            output_folder,
            f"## Original Transcript\n\n{original_text}",
            "original.md",
            title or f"Original Transcript",
            video_id
        )

        if summarize:
            print("\nTranslating to Vietnamese...")
            vietnamese_text = self.translate_to_vietnamese(original_text)

            print("\nGenerating summary...")
            summary = self.summarize_text(vietnamese_text)

            summary_content = "## Tom tat\n\n" + summary + "\n\n"
            summary_content += "## Phan tich\n"
            summary_content += "- [Diem chinh, y quan trong, insights tu video]\n\n"
            summary_content += "## Cac buoc/Chuong trinh chinh\n"
            summary_content += "- [List cac buoc hoac concepts duoc cover]\n"

            self.create_markdown_file(
                output_folder,
                summary_content,
                "summary.md",
                title or f"Summary",
                video_id
            )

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
```

---

## Key Functions

### slugify(text)
Converts video title to folder-friendly name:
- Removes accents/diacritics
- Lowercase
- Replaces spaces/special chars with hyphens

```python
def slugify(text: str) -> str:
    text = unicodedata.normalize('NFD', text)
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    text = text.strip('-')
    return text

# Example: "AI Scuffed Programming" -> "ai-scuffed-programming"
```

### get_output_folder(title, video_id)
Creates folder name with timestamp to avoid duplicates:
```
{slug}_{timestamp}
# Example: "ai-scuffed-programming_20260331_143052"
```

---

## Output Structure

```
~/youtube-transcripts/{video-title-slug}_{timestamp}/
├── original.md      # Original English transcript
└── summary.md       # Summary + analysis in Vietnamese
```

---

## Installation Instructions

### Quick Install
```bash
pip install youtube-transcript-api deep-translator transformers torch
```

### Alternative for Faster Installation (CPU-only)
```bash
pip install youtube-transcript-api deep-translator transformers torch --index-url https://download.pytorch.org/whl/cpu
```

### Verify Installation
```bash
python -c "from youtube_transcript_api import YouTubeTranscriptApi; print('OK')"
python -c "from deep_translator import GoogleTranslator; print('OK')"
python -c "from transformers import pipeline; print('OK')"
```

---

## Usage Examples

### Basic Usage
```bash
python youtube_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

### With Video ID Only
```bash
python youtube_transcript.py "dQw4w9WgXcQ"
```

### Transcript Only (No Summary)
```bash
python youtube_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --no-summarize
```

### Custom Output Directory
```bash
python youtube_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" -o "/path/to/output"
```

---

## Output Files

After running, the following files are created in `~/youtube-transcripts/{video-title-slug}_{timestamp}/`:

| File | Description |
|------|-------------|
| `original.md` | Original English transcript with timestamps |
| `summary.md` | Summary + analysis in Vietnamese |

---

## Summary.md Format

```markdown
# {Video Title}

**Video ID:** {video_id}
**URL:** https://www.youtube.com/watch?v={video_id}

---

## Tom tat
{Nội dung tóm tắt bằng tiếng Việt - max 200 words}

## Phan tich
- [Điểm chính, ý quan trọng, insights từ video]

## Cac buoc/Chuong trinh chinh
- [List các bước hoặc concepts được cover]

---

*Generated by YouTube Transcript Skill - {timestamp}*
```

---

## Error Handling Guide

### Common Errors and Solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `CouldNotRetrieveTranscript` | Video has captions disabled or unavailable | Inform user, suggest manual caption download |
| Translation fails | Network issues | Check internet connection, retry |
| Summarization fails | Model load error | Check transformers installation |

### Recovery Strategies

```python
# Retry with manual captions
transcript = YouTubeTranscriptApi.get_transcript(
    video_id,
    languages=['en', 'vi', 'es']
)

# Fetch available transcripts list first
transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
for transcript in transcript_list:
    print(f"  {transcript.language_code}: {transcript.language}")
```

---

## Performance Notes

- **Short videos (<10 min):** Full pipeline runs in 2-3 minutes
- **Medium videos (10-30 min):** Full pipeline runs in 5-10 minutes
- **Long videos (>30 min):** May take 15+ minutes, use `--no-summarize` for long videos

### Optimization Tips

1. **First run:** Model download takes 2-5 minutes, subsequent runs are faster
2. **Batch processing:** Run multiple videos sequentially to avoid rate limits
3. **Memory:** Close other applications for better performance on long videos
