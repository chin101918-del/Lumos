import asyncio
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from tplinkcloud import TPLinkDeviceManager

EMAIL = os.environ["TPLINK_EMAIL"]
PASSWORD = os.environ["TPLINK_PASSWORD"]
SECRET = os.environ.get("API_SECRET", "")
BKK_TZ = timezone(timedelta(hours=7))

manager = None
synced_device_id = ""
synced_automations = []


async def get_target_device(device_id: str = ""):
    if device_id:
        dev = await manager.find_device_by_id(device_id)
        if dev:
            return dev
    devs = await manager.get_devices()
    return devs[0] if devs else None


async def execute_bulb_action(device_id: str, params: dict):
    dev = await get_target_device(device_id)
    if not dev:
        raise RuntimeError("ไม่พบอุปกรณ์ Tapo ในบัญชีนี้")
    return await dev.passthrough({"method": "set_device_info", "params": params})


async def automation_loop():
    while True:
        try:
            now_bkk = datetime.now(BKK_TZ)
            hhmm = now_bkk.strftime("%H:%M")
            today_key = f"{now_bkk.strftime('%Y-%m-%d')}_{hhmm}"
            now_ms = int(time.time() * 1000)

            for au in synced_automations:
                if not au.get("enabled"):
                    continue

                if au.get("triggerType") == "time" and au.get("time") == hhmm:
                    if au.get("_last_fired") != today_key:
                        au["_last_fired"] = today_key
                        await execute_bulb_action(synced_device_id, au["payload"])
                        print(f"[AUTO FIRED] {au.get('name')} @ {hhmm}")

                elif au.get("triggerType") == "countdown" and au.get("targetEpoch"):
                    if now_ms >= int(au["targetEpoch"]):
                        au["enabled"] = False
                        await execute_bulb_action(synced_device_id, au["payload"])
                        print(f"[TIMER FIRED] {au.get('name')}")
        except Exception as e:
            print(f"[AUTO ERROR] {e}")

        await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global manager
    manager = TPLinkDeviceManager(EMAIL, PASSWORD, include_tapo=True)
    await manager.get_devices()
    task = asyncio.create_task(automation_loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_secret(x_api_secret: str):
    if SECRET and x_api_secret != SECRET:
        raise HTTPException(status_code=401, detail="Invalid Secret")


@app.get("/")
async def root():
    if Path("index.html").exists():
        return FileResponse("index.html")
    return {"status": "ok", "service": "Tapo L530 Cloud Bridge"}


@app.get("/api/devices")
async def list_devices(x_api_secret: str = Header(default="")):
    verify_secret(x_api_secret)
    devs = await manager.get_devices()
    return {"devices": [{"device_id": d.device_id, "alias": d.get_alias()} for d in devs]}


@app.post("/api/l530/set")
async def set_l530(body: dict, x_api_secret: str = Header(default="")):
    verify_secret(x_api_secret)
    try:
        res = await execute_bulb_action(body.get("device_id", ""), body.get("params", {}))
        return {"ok": True, "result": res}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/automations/sync")
async def sync_automations(body: dict, x_api_secret: str = Header(default="")):
    global synced_device_id, synced_automations
    verify_secret(x_api_secret)
    synced_device_id = body.get("device_id", "")
    synced_automations = body.get("automations", [])
    enabled_count = sum(1 for a in synced_automations if a.get("enabled"))
    return {"ok": True, "synced_jobs": enabled_count}


@app.get("/api/automations")
async def get_automations(x_api_secret: str = Header(default="")):
    verify_secret(x_api_secret)
    return {"device_id": synced_device_id, "automations": synced_automations}

@app.get("/api/debug")
async def debug_cloud(x_api_secret: str = Header(default="")):
    verify_secret(x_api_secret)
    attrs = [a for a in dir(manager) if not a.startswith("__")]
    kasa_raw = None
    tapo_raw = None
    try:
        if hasattr(manager, "_kasa_api") and manager._kasa_api:
            kasa_raw = await manager._kasa_api.get_device_info_list()
    except Exception as e:
        kasa_raw = str(e)
    try:
        if hasattr(manager, "_tapo_api") and manager._tapo_api:
            tapo_raw = await manager._tapo_api.get_device_info_list()
    except Exception as e:
        tapo_raw = str(e)
    return {
        "manager_attrs": attrs,
        "kasa_raw": kasa_raw,
        "tapo_raw": tapo_raw,
    }
