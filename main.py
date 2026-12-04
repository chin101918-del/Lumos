# main.py (Deploy ฟรีบน Render / Railway)
# pip install fastapi uvicorn tplink-cloud-api apscheduler
import os
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from tplinkcloud import TPLinkDeviceManager

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

EMAIL = os.environ["TPLINK_EMAIL"]
PASSWORD = os.environ["TPLINK_PASSWORD"]
SECRET = os.environ.get("API_SECRET", "")
manager = None

@app.on_event("startup")
async def startup():
    global manager
    # Keep-Alive Login (No-2FA) เก็บ Token ไว้ใน RAM เพื่อให้ Real-time ที่สุด
    manager = TPLinkDeviceManager(EMAIL, PASSWORD)
    await manager.get_devices()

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
    # ส่งคำสั่ง set_device_info ผ่าน Cloud Passthrough
    res = await dev.passthrough({"method": "set_device_info", "params": body["params"]})
    return {"ok": True, "result": res}
