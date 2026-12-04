import os
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from tplinkcloud import TPLinkDeviceManager

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

EMAIL = os.environ["TPLINK_EMAIL"]
PASSWORD = os.environ["TPLINK_PASSWORD"]
SECRET = os.environ.get("API_SECRET", "")
manager = None
scheduler = AsyncIOScheduler(timezone="Asia/Bangkok")

@app.on_event("startup")
async def startup():
    global manager
    manager = TPLinkDeviceManager(EMAIL, PASSWORD)
    await manager.get_devices()
    scheduler.start()

async def execute_bulb_action(device_id: str, params: dict):
    dev = await manager.find_device_by_id(device_id)
    if dev:
        await dev.passthrough({"method": "set_device_info", "params": params})

@app.get("/api/devices")
async def list_devices(x_api_secret: str = Header(default="")):
    if SECRET and x_api_secret != SECRET:
        raise HTTPException(401, "Invalid Secret")
    devs = await manager.get_devices()
    return {"devices": [{"device_id": d.device_id, "alias": d.get_alias()} for d in devs]}

@app.post("/api/l530/set")
async def set_l530(body: dict, x_api_secret: str = Header(default="")):
    if SECRET and x_api_secret != SECRET:
        raise HTTPException(401, "Invalid Secret")
    dev = await manager.find_device_by_id(body["device_id"])
    res = await dev.passthrough({"method": "set_device_info", "params": body["params"]})
    return {"ok": True, "result": res}

@app.post("/api/automations/sync")
async def sync_automations(body: dict, x_api_secret: str = Header(default="")):
    if SECRET and x_api_secret != SECRET:
        raise HTTPException(401, "Invalid Secret")
    scheduler.remove_all_jobs()
    device_id = body.get("device_id", "")
    count = 0
    for au in body.get("automations", []):
        if not au.get("enabled"):
            continue
        if au.get("triggerType") == "time" and au.get("time"):
            hh, mm = map(int, au["time"].split(":"))
            scheduler.add_job(
                execute_bulb_action, "cron", hour=hh, minute=mm,
                args=[device_id, au["payload"]], id=au["id"], replace_existing=True
            )
            count += 1
    return {"ok": True, "synced_jobs": count}
