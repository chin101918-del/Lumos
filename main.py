@app.get("/api/debug")
async def debug_cloud(x_api_secret: str = Header(default="")):
    verify_secret(x_api_secret)
    kasa_token = manager.get_token()
    tapo_token = manager.get_tapo_token()
    kasa_raw = None
    tapo_raw = None
    try:
        if manager._kasa_api and kasa_token:
            res = await manager._kasa_api.get_device_info_list(kasa_token)
            kasa_raw = [vars(d) if hasattr(d, "__dict__") else str(d) for d in res]
    except Exception as e:
        kasa_raw = str(e)
    try:
        if manager._tapo_api and tapo_token:
            res = await manager._tapo_api.get_device_info_list(tapo_token)
            tapo_raw = [vars(d) if hasattr(d, "__dict__") else str(d) for d in res]
    except Exception as e:
        tapo_raw = str(e)
    return {
        "has_kasa_token": bool(kasa_token),
        "has_tapo_token": bool(tapo_token),
        "kasa_raw": kasa_raw,
        "tapo_raw": tapo_raw,
    }
