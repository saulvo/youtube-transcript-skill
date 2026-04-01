---
name: youtube-transcript
description: Download YouTube video transcripts with automatic translation to Vietnamese and AI summarization. Perfect for learning English from YouTube, managing knowledge base, and extracting insights from video content. Triggers when user wants to extract, translate, or summarize YouTube video content.
license: MIT
metadata:
  author: opencode
  version: "3.0.0"
---

# YouTube Transcript Skill

Extract YouTube video transcripts with automatic translation to Vietnamese and AI summarization.

## When to Use

Use this skill when the user:
- Provides a YouTube URL and wants transcript extraction
- Asks to translate YouTube video content to Vietnamese
- Wants to summarize YouTube video content
- Needs to learn English from YouTube videos with transcript support
- Wants to build a knowledge base from YouTube content

## Workflow

### Step 1: Validate YouTube URL
Extract video ID from URL using regex pattern:
```python
video_id_pattern = r'(?:youtube\.com\/(?:[^\/]+\/.+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=)|youtu\.be\/)([^"&?\/\s]{11})'
```

### Step 2: Fetch Transcript
Use `youtube-transcript-api` to retrieve transcript:
```python
from youtube_transcript_api import YouTubeTranscriptApi
api = YouTubeTranscriptApi()
transcript = api.fetch(video_id).to_raw_data()
```

### Step 3: Get Video Info
Fetch title, channel, and URL for metadata:
```python
def extract_video_info(video_id: str) -> dict:
    url = f"https://noembed.com/embed?url=https://www.youtube.com/watch?v={video_id}"
    # Returns {'title': ..., 'channel': ..., 'url': ...}
```

### Step 4: Translate to Vietnamese
Use `deep-translator` with Google Translate (fallback to `googletrans`):
```python
from deep_translator import GoogleTranslator
translator = GoogleTranslator(source='en', target='vi')
vietnamese_text = translator.translate(english_text)
# Fallback: import googletrans; Translator().translate(text, src='en', dest='vi')
```

### Step 5: Generate Summary (Agent Task)
After translation, the agent should generate a structured summary in Vietnamese.
Read the Vietnamese transcript (`02_translation.txt`) and create a summary following
the template in `summary.md`. Save the result as `03_summary.md` in the same folder.

The agent should:
- Read `02_translation.txt` to understand the video content
- Extract key topics, main points, and insights
- Format output following the `summary.md` template
- Write final summary to `03_summary.md`

### Step 6: Save Output Files
Save to `~/youtube-transcripts/{video-title-slug}_{timestamp}/`:
- `00_metadata.json` - Video info (title, channel, URL, timestamp)
- `01_original.txt` - Original English transcript (plain text)
- `02_translation.txt` - Vietnamese translation (plain text)
- `03_summary.md` - Summary + analysis in Vietnamese (markdown)

## Output Folder Naming

```
{slugified-title}_{YYYYMMDD_HHMMSS}
```

Example: `ai-scuffed-programming_20260331_143052`

## Output Structure

```
~/youtube-transcripts/{video-title-slug}_{timestamp}/
├── 00_metadata.json     # Video metadata
├── 01_original.txt     # Original English transcript
├── 02_translation.txt  # Vietnamese translation
└── 03_summary.md       # Summary + analysis
```

## 00_metadata.json Format

```json
{
  "video_id": "dQw4w9WgXcQ",
  "title": "Video Title",
  "channel": "Channel Name",
  "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
  "timestamp": "2026-03-31 14:30:52"
}
```

## 03_summary.md Format

```markdown
# {title} - Tóm tắt

**Tiêu đề gốc:** {title}
**Kênh:** {channel}
**Link:** {url}
**Độ dài:** ~{word_count} từ
**Ngày tạo:** {datetime}

---

## Tổng quan

{overview - first 300 characters}

## Các điểm chính

1. {key_point_1}
2. {key_point_2}
...

## Insights

- {insight_1}
- {insight_2}
...

## Hành động tiếp theo

- Đọc lại transcript gốc để hiểu sâu hơn
- Thực hành các concepts được đề cập
- Lưu vào folder knowledge base phù hợp
- Chia sẻ với người khác nếu thấy hữu ích

---

*Tự động tạo bởi YouTube Transcript Skill*
```

## Summary Generation Logic (Agent Task)

When creating the summary, the agent should:

1. **Read the Vietnamese transcript**: Extract clean text by removing timestamps
2. **Analyze content**:
   - Identify main topics and themes
   - Find key sentences using these indicators:
     - Keywords: `important`, `key`, `main`, `first`, `second`, `finally`, `step`, `how to`, `what is`, `why`, `tip`, `trick`, `learn`, `understand`, `remember`, `note`, `because`, `best`, `worst`, `better`, `vs`, `compare`, `example`
     - Sentences longer than 50 characters
     - Avoid duplicates (check first 50 chars)
3. **Generate structure**:
   - **Tổng quan**: First ~300 characters as overview
   - **Các điểm chính**: Top 10 key points
   - **Insights**: Auto-detect content type (tutorial, Q&A, etc.) and video length
   - **Hành động tiếp theo**: Standard action items

4. **Output**: Follow the `summary.md` template format

## Translation Libraries

### Primary: deep-translator (recommended)
```bash
pip install deep-translator>=1.11.0
```

### Fallback: googletrans
```bash
pip install googletrans>=4.0.0-rc1
```

The script will try `deep-translator` first, then fall back to `googletrans` if it fails.

## Dependencies

Install required packages:
```bash
pip install youtube-transcript-api deep-translator
```

For fallback translation capability:
```bash
pip install googletrans>=4.0.0-rc1
```

## Command Line Usage

```bash
python youtube_transcript.py <youtube_url>
python youtube_transcript.py <youtube_url> -o /path/to/output
```

## Error Handling

- **No transcript available:** Inform user and suggest manual caption download
- **Translation fails:** Save original transcript, skip translation
- **Invalid URL:** Show usage instructions

## File Structure

```
skills/youtube-transcript/
├── SKILL.md           # This file - workflow overview
├── AGENTS.md          # Detailed implementation guide
├── youtube_transcript.py  # Main script
└── README.md          # User documentation
```

## Tips

1. Check if transcript already exists before re-fetching
2. Use chunking for long transcripts (split by paragraphs)
3. Rate limit API calls to avoid throttling
4. Provide progress feedback for long videos
5. Handle videos without available transcripts gracefully
6. Use timestamp in folder name to avoid overwriting existing data
7. Install both translation libraries for resilience against API changes