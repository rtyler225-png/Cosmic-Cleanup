"""Reusable UI helpers for Cosmic Cleanup.

The game renders with pygame/pygame_gui, so this module stays deliberately
small: it provides rectangle layout, predictable spacing, and text measurement
helpers that keep screens from becoming a pile of unrelated coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame


@dataclass(frozen=True)
class LayoutMetrics:
    """Responsive spacing values derived from the current window size."""

    width: int
    height: int
    margin: int
    gap: int
    small_gap: int
    panel_padding: int
    button_height: int


@dataclass(frozen=True)
class Palette:
    """Editorial dark UI colours used by hand-drawn pygame surfaces."""

    page: tuple[int, int, int]
    panel: tuple[int, int, int, int]
    panel_strong: tuple[int, int, int, int]
    card: tuple[int, int, int, int]
    card_hover: tuple[int, int, int, int]
    border: tuple[int, int, int]
    border_soft: tuple[int, int, int]
    text: tuple[int, int, int]
    muted: tuple[int, int, int]
    subtle: tuple[int, int, int]
    accent: tuple[int, int, int]
    success: tuple[int, int, int]
    warning: tuple[int, int, int]
    danger: tuple[int, int, int]
    xp: tuple[int, int, int]
    credit: tuple[int, int, int]
    shadow: tuple[int, int, int, int]


PALETTE = Palette(
    page=(8, 10, 14),
    panel=(18, 21, 29, 232),
    panel_strong=(23, 27, 37, 244),
    card=(28, 32, 43, 226),
    card_hover=(38, 44, 58, 236),
    border=(77, 86, 102),
    border_soft=(45, 52, 66),
    text=(238, 241, 246),
    muted=(163, 172, 187),
    subtle=(113, 124, 143),
    accent=(132, 162, 211),
    success=(102, 187, 134),
    warning=(229, 176, 92),
    danger=(225, 101, 105),
    xp=(123, 151, 217),
    credit=(226, 190, 105),
    shadow=(0, 0, 0, 96),
)


def layout_metrics(width: int, height: int) -> LayoutMetrics:
    short_side = max(1, min(width, height))
    return LayoutMetrics(
        width=width,
        height=height,
        margin=max(16, int(short_side * 0.035)),
        gap=max(12, int(short_side * 0.022)),
        small_gap=max(8, int(short_side * 0.012)),
        panel_padding=max(18, int(short_side * 0.03)),
        button_height=max(42, min(56, int(height * 0.07))),
    )


def safe_area(width: int, height: int) -> pygame.Rect:
    metrics = layout_metrics(width, height)
    return pygame.Rect(
        metrics.margin,
        metrics.margin,
        width - metrics.margin * 2,
        height - metrics.margin * 2,
    )


def centered_panel(width: int, height: int, width_ratio: float = 0.72, height_ratio: float = 0.74) -> pygame.Rect:
    """Return a centered panel clamped to the screen's safe area."""
    area = safe_area(width, height)
    panel_width = min(int(width * width_ratio), area.width)
    panel_height = min(int(height * height_ratio), area.height)
    panel_width = max(min(panel_width, area.width), min(360, area.width))
    panel_height = max(min(panel_height, area.height), min(320, area.height))
    rect = pygame.Rect(0, 0, panel_width, panel_height)
    rect.center = area.center
    return rect


def inset_rect(rect: pygame.Rect, padding: int) -> pygame.Rect:
    return rect.inflate(-padding * 2, -padding * 2)


def split_vertical(rect: pygame.Rect, header: int, footer: int, gap: int) -> tuple[pygame.Rect, pygame.Rect, pygame.Rect]:
    header_rect = pygame.Rect(rect.left, rect.top, rect.width, max(0, header))
    footer_rect = pygame.Rect(rect.left, rect.bottom - max(0, footer), rect.width, max(0, footer))
    content_top = header_rect.bottom + (gap if header > 0 else 0)
    content_bottom = footer_rect.top - (gap if footer > 0 else 0)
    content_rect = pygame.Rect(rect.left, content_top, rect.width, max(0, content_bottom - content_top))
    return header_rect, content_rect, footer_rect


def vertical_stack(
    rect: pygame.Rect,
    count: int,
    item_height: int,
    gap: int,
    *,
    max_width: int | None = None,
    align: str = "center",
) -> list[pygame.Rect]:
    if count <= 0:
        return []
    available_height = rect.height
    item_height = min(item_height, max(4, (available_height - gap * (count - 1)) // count))
    total_height = count * item_height + (count - 1) * gap
    start_y = rect.top + max(0, (rect.height - total_height) // 2)
    item_width = min(max_width or rect.width, rect.width)
    x = rect.centerx - item_width // 2
    if align == "left":
        x = rect.left
    elif align == "right":
        x = rect.right - item_width
    return [pygame.Rect(x, start_y + i * (item_height + gap), item_width, item_height) for i in range(count)]


def grid_rects(rect: pygame.Rect, count: int, columns: int, gap: int, *, aspect: float = 1.0) -> list[pygame.Rect]:
    if count <= 0 or columns <= 0:
        return []
    columns = min(columns, count)
    rows = (count + columns - 1) // columns
    cell_width = (rect.width - gap * (columns - 1)) // columns
    cell_height = int(cell_width / aspect) if aspect else cell_width
    if rows * cell_height + gap * (rows - 1) > rect.height:
        cell_height = (rect.height - gap * (rows - 1)) // rows
        cell_width = int(cell_height * aspect) if aspect else cell_height
    total_width = columns * cell_width + gap * (columns - 1)
    start_x = rect.left + max(0, (rect.width - total_width) // 2)
    rects = []
    for index in range(count):
        row = index // columns
        col = index % columns
        rects.append(pygame.Rect(start_x + col * (cell_width + gap), rect.top + row * (cell_height + gap), cell_width, cell_height))
    return rects


def draw_box(
    surface: pygame.Surface,
    rect: pygame.Rect,
    *,
    fill: tuple[int, int, int, int] | tuple[int, int, int] | None = None,
    border: tuple[int, int, int] | None = None,
    border_width: int = 1,
    radius: int = 8,
    shadow: bool = False,
) -> pygame.Rect:
    """Draw a quiet rounded rectangle and return the normalized rect."""
    rect = pygame.Rect(rect)
    if shadow and rect.width > 2 and rect.height > 2:
        shadow_rect = rect.move(0, 3)
        shadow_surface = pygame.Surface((shadow_rect.width, shadow_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(
            shadow_surface,
            PALETTE.shadow,
            shadow_surface.get_rect(),
            border_radius=radius,
        )
        surface.blit(shadow_surface, shadow_rect)

    if fill is not None:
        fill_surface = pygame.Surface((max(1, rect.width), max(1, rect.height)), pygame.SRCALPHA)
        pygame.draw.rect(fill_surface, fill, fill_surface.get_rect(), border_radius=radius)
        surface.blit(fill_surface, rect)

    if border is not None and border_width > 0:
        pygame.draw.rect(surface, border, rect, border_width, border_radius=radius)
    return rect


def draw_meter(
    surface: pygame.Surface,
    rect: pygame.Rect,
    percentage: float,
    color: tuple[int, int, int],
    *,
    background: tuple[int, int, int, int] = (10, 12, 17, 210),
    border: tuple[int, int, int] | None = None,
    radius: int = 5,
) -> pygame.Rect:
    """Draw a clean continuous progress meter."""
    rect = pygame.Rect(rect)
    percentage = max(0.0, min(1.0, float(percentage)))
    draw_box(surface, rect, fill=background, border=border or PALETTE.border_soft, radius=radius)
    if percentage > 0:
        inset = max(2, min(4, rect.height // 5))
        fill_rect = rect.inflate(-inset * 2, -inset * 2)
        fill_rect.width = max(1, int(fill_rect.width * percentage))
        draw_box(surface, fill_rect, fill=color, border=None, radius=max(2, radius - 2))
    return rect


def dashboard_layout(
    width: int,
    height: int,
    *,
    width_ratio: float = 0.9,
    height_ratio: float = 0.84,
    nav_ratio: float = 0.28,
) -> tuple[LayoutMetrics, pygame.Rect, pygame.Rect, pygame.Rect, pygame.Rect]:
    """Return metrics, shell, nav, content, and footer rects for management screens."""
    metrics = layout_metrics(width, height)
    shell = centered_panel(width, height, width_ratio, height_ratio)
    inner = inset_rect(shell, metrics.panel_padding)
    footer_height = max(metrics.button_height + metrics.small_gap, int(inner.height * 0.1))
    content_top = inner.top
    content_bottom = inner.bottom - footer_height - metrics.gap
    nav_width = min(max(168, int(inner.width * nav_ratio)), 270)
    nav_width = min(nav_width, max(0, inner.width - metrics.gap * 2 - 40))
    nav = pygame.Rect(inner.left, content_top, nav_width, max(0, content_bottom - content_top))
    content = pygame.Rect(
        nav.right + metrics.gap,
        content_top,
        max(0, inner.right - nav.right - metrics.gap),
        max(0, content_bottom - content_top),
    )
    footer = pygame.Rect(inner.left, inner.bottom - footer_height, inner.width, footer_height)
    return metrics, shell, nav, content, footer


def action_bar(rect: pygame.Rect, count: int, item_width: int, item_height: int, gap: int) -> list[pygame.Rect]:
    """Right-align a compact horizontal button group inside a footer/action area."""
    if count <= 0:
        return []
    item_width = min(item_width, max(1, (rect.width - gap * (count - 1)) // count))
    total_width = count * item_width + gap * (count - 1)
    start_x = rect.right - total_width
    y = rect.centery - item_height // 2
    return [pygame.Rect(start_x + index * (item_width + gap), y, item_width, item_height) for index in range(count)]


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    if not text:
        return [""]
    words = str(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        if font.size(word)[0] > max_width:
            if current:
                lines.append(" ".join(current))
                current = []
            chunk = ""
            for character in word:
                if chunk and font.size(chunk + character)[0] > max_width:
                    lines.append(chunk)
                    chunk = character
                else:
                    chunk += character
            if chunk:
                current = [chunk]
            continue
        candidate = " ".join(current + [word])
        if font.size(candidate)[0] <= max_width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def fit_font_size(text: str, get_font, max_size: int, rect: pygame.Rect, *, min_size: int = 12, max_lines: int = 1) -> int:
    for size in range(int(max_size), min_size - 1, -1):
        font = get_font(size)
        lines = wrap_text(text, font, rect.width)
        if len(lines) <= max_lines and len(lines) * font.get_linesize() <= rect.height:
            return size
    return min_size


def clamp_rect(rect: pygame.Rect, bounds: pygame.Rect) -> pygame.Rect:
    clamped = rect.copy()
    if clamped.right > bounds.right:
        clamped.right = bounds.right
    if clamped.left < bounds.left:
        clamped.left = bounds.left
    if clamped.bottom > bounds.bottom:
        clamped.bottom = bounds.bottom
    if clamped.top < bounds.top:
        clamped.top = bounds.top
    return clamped


def __getattr__(name: str):
    if name in {"draw_panel", "draw_status_bar", "Button"}:
        from . import game

        return getattr(game, name)
    raise AttributeError(name)
