import os
import json
import base64
from typing import Optional, List
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google import genai
from google.genai import types

app = FastAPI(title="OmniSound AI 2.0 API")

# 允許前端進行跨域請求 (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化 Gemini Client (自動讀取環境變數 GEMINI_API_KEY)
client = genai.Client()

class Sliders(BaseModel):
    energy: int = 50   # 0(平靜) ~ 100(亢奮)
    mood: int = 50     # 0(憂鬱) ~ 100(明亮)
    era: int = 50      # 0(復古) ~ 100(現代)

class PromptRequest(BaseModel):
    prompt: str = ""
    image_base64: Optional[str] = None
    sliders: Optional[Sliders] = None
    exclude_songs: Optional[List[str]] = []

@app.get("/")
async def root():
    return {"status": "ok", "service": "OmniSound AI 2.0 API"}

@app.get("/health")
async def health_check():
    """供前端預熱 (Pre-warming) 與外部保活服務呼叫"""
    return {"status": "ok"}

@app.post("/api/recommend")
async def recommend_music(req: PromptRequest):
    if not req.prompt.strip() and not req.image_base64:
        raise HTTPException(status_code=400, detail="請提供文字描述或上傳一張圖片")

    try:
        system_instruction = """
        你是一個專業的 AI 音樂推薦、DJ 導聆與解析引擎。
        請分析使用者的提示詞、圖片（若有）與情境滑桿數值，並嚴格以 JSON 格式回傳以下結構：
        {
          "artist_reference": "對標的藝人或樂團風格",
          "mood_vibe": "情緒與情境描述",
          "melody_structure": "旋律與結構特徵",
          "tempo_bpm": "節拍與速度 (例如 75 BPM)",
          "instrumentation": "演出樂器清單",
          "color_palette": {
            "primary": "#2997ff",
            "glow": "rgba(41, 151, 255, 0.35)"
          },
          "tracks": [
            {
              "title": "真實存在的歌曲名稱",
              "artist": "真實演唱/演奏者名稱",
              "artist_style": "風格來源標籤",
              "match_score": "98%",
              "tags": ["標籤1", "標籤2"],
              "dj_note": "簡短的 AI 音樂導聆（30字內，說明這首歌為什麼符合當下情境或樂器亮點）",
              "search_query": "最適合拿去 iTunes/YouTube 搜尋的英文或原文歌名+歌手"
            }
          ]
        }
        規則：
        1. 請務必推薦「真實存在」且熱門程度適中（容易找到音檔）的 3 首曲目。
        2. color_palette 的 primary 請根據音樂情緒挑選有質感的 HEX 色碼，glow 為對應透明度的 rgba。
        3. 若使用者有提供排除清單（exclude_songs），請絕對不要重複推薦裡面的歌曲。
        4. 請確保回傳內容為嚴格合法的 JSON 格式，切勿包含任何 markdown 標記（如 ```json）。
        """

        contents = []

        if req.image_base64:
            header_removed = req.image_base64.split(",")[-1]
            img_bytes = base64.b64decode(header_removed)
            contents.append(
                types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg")
            )
            contents.append("請分析這張圖片的色調、光影、場景與情緒，並為它挑選最契合的配樂。")

        text_parts = []
        if req.prompt.strip():
            text_parts.append(f"使用者描述：{req.prompt.strip()}")
        if req.sliders:
            text_parts.append(
                f"情境滑桿設定（0~100）：能量感={req.sliders.energy}（低平靜/高亢奮）、"
                f"情緒色調={req.sliders.mood}（低憂鬱/高明亮）、年代感={req.sliders.era}（低復古/高現代）。"
            )
        if req.exclude_songs:
            text_parts.append(f"請避開以下已推薦過的歌曲：{', '.join(req.exclude_songs)}")

        if text_parts:
            contents.append("\n".join(text_parts))

        response = client.models.generate_content(
            model='gemini-3.5-flash-lite',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.7,
                response_mime_type="application/json"
            ),
        )

        raw_text = (response.text or "").strip()
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        elif raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]

        result_data = json.loads(raw_text.strip())
        return result_data

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
