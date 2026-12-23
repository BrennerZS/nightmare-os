from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


SNAPS = ("left", "right", "top", "bottom", "maximize", "top-left", "top-right", "bottom-left", "bottom-right")


def snap(area: Rect, where: str) -> Rect:
    hw, hh = area.w // 2, area.h // 2
    table = {
        "left": Rect(area.x, area.y, hw, area.h),
        "right": Rect(area.x + hw, area.y, area.w - hw, area.h),
        "top": Rect(area.x, area.y, area.w, hh),
        "bottom": Rect(area.x, area.y + hh, area.w, area.h - hh),
        "maximize": area,
        "top-left": Rect(area.x, area.y, hw, hh),
        "top-right": Rect(area.x + hw, area.y, area.w - hw, hh),
        "bottom-left": Rect(area.x, area.y + hh, hw, area.h - hh),
        "bottom-right": Rect(area.x + hw, area.y + hh, area.w - hw, area.h - hh),
    }
    if where not in table:
        raise ValueError(f"unknown snap target {where!r}")
    return table[where]


def snap_zone(area: Rect, px: int, py: int, edge: int = 16) -> str | None:
    """Which snap target a dragged window triggers when the pointer is at (px, py)."""
    l, r = px - area.x < edge, area.x + area.w - px <= edge
    t, b = py - area.y < edge, area.y + area.h - py <= edge
    for cond, name in ((t and l, "top-left"), (t and r, "top-right"), (b and l, "bottom-left"), (b and r, "bottom-right"), (l, "left"), (r, "right"), (t, "maximize")):
        if cond:
            return name
    return None


def resize(rect: Rect, dx: int, dy: int, minimum: tuple[int, int] = (200, 120)) -> Rect:
    return replace(rect, w=max(minimum[0], rect.w + dx), h=max(minimum[1], rect.h + dy))


@dataclass
class Window:
    wid: int
    title: str
    rect: Rect
    minimized: bool = False
    group: str | None = None


@dataclass
class Workspaces:
    count: int = 4
    current: int = 0
    windows: dict[int, tuple[int, Window]] = field(default_factory=dict)  # wid -> (workspace, window)
    order: list[int] = field(default_factory=list)  # focus history, most recent last
    _next: int = 1

    def open(self, title: str, rect: Rect) -> Window:
        w = Window(self._next, title, rect)
        self._next += 1
        self.windows[w.wid] = (self.current, w)
        self.order.append(w.wid)
        return w

    def close(self, wid: int) -> None:
        self.windows.pop(wid)
        self.order.remove(wid)

    def switch(self, index: int) -> None:
        if not 0 <= index < self.count:
            raise ValueError("no such workspace")
        self.current = index

    def move(self, wid: int, index: int) -> None:
        if not 0 <= index < self.count:
            raise ValueError("no such workspace")
        self.windows[wid] = (index, self.windows[wid][1])

    def focus(self, wid: int) -> None:
        if wid not in self.windows:
            raise KeyError(wid)
        self.order.remove(wid)
        self.order.append(wid)

    def focused(self) -> int | None:
        for wid in reversed(self.order):
            ws, w = self.windows[wid]
            if ws == self.current and not w.minimized:
                return wid
        return None

    def minimize(self, wid: int) -> None:
        self.windows[wid][1].minimized = True

    def restore(self, wid: int) -> None:
        self.windows[wid][1].minimized = False
        self.focus(wid)

    def group(self, wids: list[int], name: str) -> None:
        for wid in wids:
            self.windows[wid][1].group = name

    def in_group(self, name: str) -> list[int]:
        return [wid for wid, (_, w) in self.windows.items() if w.group == name]

    def visible(self) -> list[int]:
        return [wid for wid, (ws, w) in self.windows.items() if ws == self.current and not w.minimized]
