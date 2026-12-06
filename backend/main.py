"""
KEIBA AI - FastAPI サーバー
"""
import sys
import os
import threading
import time

# プロジェクトルートをパスに追加
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager


def _keep_alive_worker():
    """Renderのスリープ防止: 10分ごとに自分自身にリクエスト"""
    import urllib.request
    url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if not url:
        return  # ローカル環境では動かさない
    health_url = f"{url}/api/health"
    while True:
        time.sleep(600)  # 10分
        try:
            urllib.request.urlopen(health_url, timeout=10)
        except Exception:
            pass


def _odds_update_worker():
    """5分ごとにオッズ・天気を自動更新（Render上で直接実行）"""
    # 起動直後は少し待つ
    time.sleep(30)
    n = 0
    while True:
        try:
            from scheduler_v2 import (get_all_races, update_odds, update_weather, update_horse_weights,
                                      update_track_official, _now_jst)
            from datetime import datetime
            now = _now_jst()
            today = now.date()
            for race in get_all_races():
                race_date_str = race.get("date", "")
                try:
                    if race_date_str and datetime.strptime(race_date_str, "%Y-%m-%d").date() < today:
                        continue
                except ValueError:
                    pass
                update_odds(race)
                # 天気予報は30分ごと（6日前から）。当日は発表された馬場状態（良/稍重/重/不良）を優先
                if n % 6 == 0:
                    try:
                        update_weather(race)
                    except Exception:
                        pass
                if race_date_str == today.isoformat() and now.hour >= 8:
                    try:
                        update_track_official(race)
                    except Exception:
                        pass
                # 当日は馬体重も取得（発表は発走の約70分前。11時以降に確認）
                if race_date_str == today.isoformat() and now.hour >= 11:
                    try:
                        update_horse_weights(race)
                    except Exception:
                        pass
        except Exception:
            pass
        n += 1
        time.sleep(300)  # 5分


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup: keep-aliveスレッド起動
    t = threading.Thread(target=_keep_alive_worker, daemon=True)
    t.start()
    # startup: オッズ自動更新スレッド起動
    u = threading.Thread(target=_odds_update_worker, daemon=True)
    u.start()
    yield
    # shutdown

from backend.api.predictions import router as predictions_router
from backend.api.simulation import router as simulation_router
from backend.api.betting import router as betting_router
from backend.api.data_status import router as status_router
from backend.api.races import router as races_router
from backend.api.win5 import router as win5_router
from backend.api.records import router as records_router

app = FastAPI(title="KEIBA AI", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(predictions_router, prefix="/api")
app.include_router(simulation_router, prefix="/api")
app.include_router(betting_router, prefix="/api")
app.include_router(status_router, prefix="/api")
app.include_router(races_router, prefix="/api")
app.include_router(win5_router, prefix="/api")
app.include_router(records_router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# 本番環境: ビルド済みフロントエンドを配信
FRONTEND_DIR = os.path.join(ROOT, "frontend", "dist")
if os.path.isdir(FRONTEND_DIR):
    from fastapi.responses import FileResponse

    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIR, "assets")), name="assets")

    # index.html は毎回最新を取りに行かせる（古い画面がキャッシュで残るのを防ぐ）。
    # assets/ 配下はファイル名にハッシュが付くので長期キャッシュで問題ない。
    NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = os.path.join(FRONTEND_DIR, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"), headers=NO_CACHE)
