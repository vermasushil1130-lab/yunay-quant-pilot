# YUNAY Crypto Algo + QUANT PILOT (Merged Repo + GitHub APK Builder)

Is repository mein dono projects cleanly merged hain:
1. **`frontend/` + `backend/`** — YUNAY CRYPTO FREE ALGO (React 19 + Vite 8 + Capacitor 8 + FastAPI)
2. **`quant-pilot-frontend/` + `backend/quant_pilot/`** — QUANT PILOT 7-Agent Liquidity Sweep Desk (React 18 + Three.js + FastAPI mounted at `/qp`)

## GitHub par APK kaise build karein
1. Is repo ko GitHub par push karein (`main` branch par).
2. GitHub repo mein **Actions** tab kholein → **Build Android APK (Yunay + Quant Pilot)** automatically run hoga (ya aap **Run workflow** button daba sakte hain).
3. Build complete hone ke baad **Artifacts** section se **`YUNAY-QuantPilot-Debug-APK`** download karke phone mein install kar lein.

## Backend chalane ke liye
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8080
```
- Yunay Algo API: `/api/...`
- Quant Pilot API & WebSocket: `/qp/api/...` aur `/qp/ws`

## Frontend local run
```bash
cd quant-pilot-frontend && npm install && npm run build
cp -r dist/* ../frontend/public/quant-pilot/
cd ../frontend && npm install && npm run dev
```
