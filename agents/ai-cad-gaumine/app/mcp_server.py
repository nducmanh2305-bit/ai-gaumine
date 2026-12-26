"""Stdio MCP Server exposing AI CAD Gaumine AutoCAD tools to any MCP client."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from app.cad_bridge.base import CadAdapter
from app.config import AppConfig
from app.main import create_cad_adapter


class AutoCadMcpTools:
    """Testable AutoCAD tool handlers backed by a CadAdapter."""

    def __init__(self, cad: CadAdapter) -> None:
        self._cad = cad

    def _ensure_connected(self) -> None:
        if not self._cad.is_connected():
            self._cad.connect()

    def cad_connect(self) -> str:
        res = self._cad.connect()
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_get_drawing_state(self) -> str:
        self._ensure_connected()
        return json.dumps(asdict(self._cad.get_drawing_state()), ensure_ascii=False)

    def cad_ensure_layer(
        self, name: str, color_index: int = 7, set_active: bool = True
    ) -> str:
        self._ensure_connected()
        res = self._cad.ensure_layer(name=name, color_index=color_index, set_active=set_active)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_set_selection_layer(self, layer_name: str) -> str:
        self._ensure_connected()
        res = self._cad.set_selection_layer(layer_name=layer_name)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_add_line(
        self, x1: float, y1: float, x2: float, y2: float, layer: str | None = None
    ) -> str:
        self._ensure_connected()
        res = self._cad.add_line((x1, y1), (x2, y2), layer=layer)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_add_rectangle(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        layer: str | None = None,
    ) -> str:
        self._ensure_connected()
        res = self._cad.add_rectangle((x, y), width, height, layer=layer)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_add_circle(
        self, cx: float, cy: float, radius: float, layer: str | None = None
    ) -> str:
        self._ensure_connected()
        res = self._cad.add_circle((cx, cy), radius, layer=layer)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_add_text(
        self,
        text: str,
        x: float,
        y: float,
        height: float = 150.0,
        layer: str | None = None,
    ) -> str:
        self._ensure_connected()
        res = self._cad.add_text(text, (x, y), height=height, layer=layer)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_add_dim_aligned(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        tx: float,
        ty: float,
        layer: str | None = None,
    ) -> str:
        self._ensure_connected()
        res = self._cad.add_dim_aligned((x1, y1), (x2, y2), (tx, ty), layer=layer)
        return json.dumps(asdict(res), ensure_ascii=False)

    def cad_count_blocks(self, block_name_filter: str | None = None) -> str:
        self._ensure_connected()
        blocks = [asdict(b) for b in self._cad.count_blocks(block_name_filter)]
        return json.dumps({"blocks": blocks}, ensure_ascii=False)

    def cad_sum_lengths_by_layer(self, layer_filter: str | None = None) -> str:
        self._ensure_connected()
        lengths = [asdict(s) for s in self._cad.sum_lengths_by_layer(layer_filter)]
        return json.dumps({"lengths": lengths}, ensure_ascii=False)

    def cad_send_command(self, command: str) -> str:
        self._ensure_connected()
        res = self._cad.send_command(command)
        return json.dumps(asdict(res), ensure_ascii=False)


def create_mcp_server(cad: CadAdapter | None = None) -> Any:
    """Build a FastMCP server instance wired to AutoCadMcpTools."""
    from mcp.server.fastmcp import FastMCP  # type: ignore[import-untyped]

    adapter = cad or create_cad_adapter(AppConfig())
    tools = AutoCadMcpTools(adapter)
    mcp = FastMCP("AI CAD Gaumine")

    for fn in (
        tools.cad_connect,
        tools.cad_get_drawing_state,
        tools.cad_ensure_layer,
        tools.cad_set_selection_layer,
        tools.cad_add_line,
        tools.cad_add_rectangle,
        tools.cad_add_circle,
        tools.cad_add_text,
        tools.cad_add_dim_aligned,
        tools.cad_count_blocks,
        tools.cad_sum_lengths_by_layer,
        tools.cad_send_command,
    ):
        mcp.tool()(fn)

    return mcp


def main() -> None:
    server = create_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
