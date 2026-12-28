# Golf Intelligence Engine — Roadmap & AI Coach Upgrade Plan

---

## 1. AI Assistant Upgrade Roadmap (Hugging Face Open-Source Models)

Right now [engine/llm.py](engine/llm.py) already connects to Hugging Face's OpenAI-compatible router (`https://router.huggingface.co/hf-inference/v1`) and falls back to a deterministic offline coach whenever `HF_TOKEN` is missing or a call fails.

### Phase 1: Turn On Live Open-Source LLM (10 minutes, Free Tier)
1. Create a free read-only token at https://huggingface.co/settings/tokens (`Inference Providers` permission).
2. Add to **Render Environment Variables** (and local `.env`):
   ```env
   HF_TOKEN=hf_xxxxxxxxxxxxxxxx
   HF_MODEL_ID=Qwen/Qwen2.5-72B-Instruct
   ```
3. **Recommended Open-Source Models on Hugging Face (Ranked for Golf Coaching):**
   | Model | Strength | Speed / Cost |
   | --- | --- | --- |
   | **`Qwen/Qwen2.5-72B-Instruct`** *(default)* | Best JSON schema reliability & math reasoning for Strokes Gained | Fast via HF Router, low cost |
   | **`meta-llama/Llama-3.3-70B-Instruct`** | Most natural, tour-caddie conversational tone in Coach chat | Fast via HF Router |
   | **`deepseek-ai/DeepSeek-V3`** / **`R1`** | Deepest root-cause strategic analysis on tough rounds | Slightly slower |
   | **`Qwen/Qwen2.5-7B-Instruct`** | Ultra-fast, lowest cost fallback for simple prompts | Fastest |
4. **Automatic Fallback Chain:** Try primary model → fallback to `Qwen/Qwen2.5-7B-Instruct` → fallback to offline deterministic coach so users never see an error screen.

### Phase 2: Real Golf Domain Intelligence (Strokes Gained + Club Strategy)
1. **Computed Strokes Gained approximations** in `engine/nodes/` (`SG: Off-the-Tee`, `SG: Approach`, `SG: Putting`) benchmarked against the player's **real `handicap_index`** from `players`.
2. **Pass hole-by-hole miss patterns & tee yardages** directly to the coach prompt so advice cites exact holes (e.g., *"Hole 14 Par 4, 415 yds: water penalty + double bogey"*).
3. **Smart Retry + JSON Repair** around structured Pydantic outputs so open-source models never break the 4-card debrief deck.
4. **Streaming Coach Chat** (`Server-Sent Events`) so answers appear word-by-word on mobile instead of waiting for the full paragraph.

### Phase 3: Persistent Coach Memory & Cross-Round Intelligence
1. **Cross-round memory table (`player_trends` or summary query):** Pull the golfer's **last 5–10 rounds** into Coach Chat so it can answer *"Am I improving my 3-putts this month?"* or *"What's my worst hole at Chandigarh Golf Club?"*.
2. **Persist Coach Chat history** in Postgres (`round_chat_messages`) so conversations survive app restarts and device switches.
3. **Postgres LangGraph Checkpointer:** Swap `langgraph-checkpoint-sqlite` for `langgraph-checkpoint-postgres` (pointing at Supabase) for stateless horizontal scaling.

### Phase 4: Observability, Safety & Evals
1. Enable **LangSmith** tracing (`LANGCHAIN_TRACING_V2=true`) to monitor latency, token cost, and prompt quality.
2. Add an offline eval suite of 10–15 real scorecard edge cases (Par-3-heavy 9H, high-penalty blow-up round, zero-3-putt scratch round) to verify coach advice never hallucinates hole numbers or clichés.
3. Per-user rate limiting on `/analyze` and `/chat` to protect Hugging Face quota.

---

## 2. Product & Platform Features (Deferred)

- **Custom Profile Avatars on Supabase Storage:** Public `avatars` bucket with client-side 256×256 WebP resize + CDN URL stored in `players.avatar_url`.
- **Native iOS / Android App (Capacitor):** Wrap `frontend/` with Capacitor for App Store & Play Store builds.
- **Sign in with Apple:** Required alongside Google Sign-In when shipping on the Apple App Store.
- **Scorecard Photo Scanner (OCR):** Snap a paper scorecard photo to pre-fill hole scores.
- **Offline Sync Queue (IndexedDB + Service Worker):** Full on-course dead-zone resilience with background sync indicator.
- **Weather & Course Handicap Integration:** Optional auto-fill using course slope/rating and live wind data.
