"""VISCA over IP client for ZowiePTZ cameras."""
from __future__ import annotations

import asyncio
import logging
from typing import Final

_LOGGER = logging.getLogger(__name__)

# Default VISCA TCP port as per ZowieTek API docs
DEFAULT_VISCA_PORT: Final = 5230
DEFAULT_VISCA_ADDRESS: Final = 1

# VISCA command timeouts
CONNECT_TIMEOUT: Final = 5.0
CMD_TIMEOUT: Final = 3.0

# VISCA power commands (camera address 1 = 0x81; address n = 0x80 | n)
# Power ON:      8x 01 04 00 02 FF
# Power OFF:     8x 01 04 00 03 FF
# Power inquiry: 8x 09 04 00 FF
# Response ON:   y0 50 02 FF  (y = 8 + address)
# Response OFF:  y0 50 03 FF


def _make_cmd(address: int, payload: bytes) -> bytes:
    """Build a VISCA command for the given camera address (1–7)."""
    return bytes([0x80 | address]) + payload + b"\xff"


class ViscaClient:
    """Async VISCA over IP (TCP) client."""

    def __init__(self, host: str, port: int, address: int = DEFAULT_VISCA_ADDRESS) -> None:
        self._host = host
        self._port = port
        self._address = address
        self._lock = asyncio.Lock()

    async def _send_and_receive(self, cmd: bytes) -> bytes:
        """Open a fresh connection, send a VISCA command, return the response, then close."""
        async with self._lock:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=CONNECT_TIMEOUT,
            )
            try:
                writer.write(cmd)
                await writer.drain()
                response = await asyncio.wait_for(
                    reader.readuntil(b"\xff"),
                    timeout=CMD_TIMEOUT,
                )
                _LOGGER.debug("VISCA cmd=%s  resp=%s", cmd.hex(), response.hex())
                return response
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:  # noqa: BLE001
                    pass

    async def get_power(self) -> bool | None:
        """Return True if camera is powered on, False if in standby, None on error."""
        cmd = _make_cmd(self._address, b"\x09\x04\x00")
        try:
            resp = await self._send_and_receive(cmd)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("Power inquiry failed: %s", exc)
            return None

        # Expected: y0 50 0z FF  where z=2 → on, z=3 → standby
        if len(resp) >= 4 and resp[1] == 0x50:
            return resp[2] == 0x02
        _LOGGER.warning("Unexpected power inquiry response: %s", resp.hex())
        return None

    async def set_power(self, on: bool) -> bool:
        """Send power on (True) or power off/standby (False). Returns success."""
        payload = b"\x01\x04\x00\x02" if on else b"\x01\x04\x00\x03"
        cmd = _make_cmd(self._address, payload)
        try:
            resp = await self._send_and_receive(cmd)
            # ACK/completion: y0 4y FF / y0 5y FF
            return resp[1] in (0x40, 0x41, 0x50, 0x51)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("Power set failed: %s", exc)
            return False

    async def async_close(self) -> None:
        """No persistent connection to close."""
