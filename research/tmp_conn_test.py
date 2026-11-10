import asyncio
import sys
from datetime import datetime, timezone

sys.path.insert(0, "C:\\Users\\james\\flow-bt")

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic

from flow_bt.constants import (
    AUTH_KEY, UUID_AUTH, UUID_BATTERY, UUID_COMMAND, UUID_DATA,
)

ADDR = "E4:3D:7F:05:7C:FA"
ACTIVATE = bytes([0x02])

def log(*a):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}]", *a, flush=True)

async def main():
    log("Connecting...")
    client = BleakClient(ADDR, timeout=20.0)
    await asyncio.wait_for(client.connect(), timeout=25)
    log("Connected; discovering services")
    svcs = client.services
    await asyncio.sleep(0.5)
    log("Services discovered")

    for label, uuid in [("AUTH", UUID_AUTH), ("COMMAND", UUID_COMMAND),
                        ("DATA", UUID_DATA), ("BATTERY", UUID_BATTERY)]:
        ch = svcs.get_characteristic(uuid)
        log(label, "handle=", ch.handle if ch else None,
            "props=", ch.properties if ch else None)

    log("Writing AUTH_KEY response=True")
    auth = svcs.get_characteristic(UUID_AUTH)
    await asyncio.wait_for(client.write_gatt_char(auth, AUTH_KEY, response=True), timeout=25)
    log("AUTH written")

    log("Reading battery")
    bat = svcs.get_characteristic(UUID_BATTERY)
    data = await asyncio.wait_for(client.read_gatt_char(bat), timeout=25)
    log("Battery raw:", data.hex(" "))

    notifs = []
    def cb(char: BleakGATTCharacteristic, data: bytearray):
        notifs.append(data.hex(" "))
        log("NOTIFY", len(data), data.hex(" "))

    data_ch = svcs.get_characteristic(UUID_DATA)
    await asyncio.wait_for(client.start_notify(data_ch, cb), timeout=25)
    log("Subscribed to DATA")
    cmd = svcs.get_characteristic(UUID_COMMAND)
    await asyncio.wait_for(client.write_gatt_char(cmd, ACTIVATE, response=True), timeout=25)
    log("ACTIVATE written")
    log("Waiting 12 s for notifications...")
    await asyncio.sleep(12)
    log(f"Done waiting. Notifications: {len(notifs)}")
    for n in notifs:
        log("N:", n)
    await client.stop_notify(data_ch)
    await client.disconnect()
    log("Disconnected")

asyncio.run(main())
