"""PDF-Ops Modern Slate Utility Design System & Material 3 Shared Primitives.

Category Benchmark: Stirling-PDF, iLovePDF, Google Material 3.
Surface Mode: Operate (task efficiency, high scanability, native affordances,
clear semantic hierarchy, accessible contrast across Dark and Light themes).
"""

from collections.abc import Callable
import flet as ft


class ThemeTokens:
    """Design tokens following Modern Slate architecture and Material 3 roles."""

    # Dark Slate Palette
    DARK_BG_APP = "#0B0F17"          # Deep slate canvas
    DARK_BG_SURFACE = "#111827"      # Elevated container / rail / inspector
    DARK_BG_CARD = "#1A2333"         # Cards, inputs, dropzone
    DARK_BG_HOVER = "#263348"        # Interactive hover / tonal pill
    DARK_BORDER = "#1F2937"          # Hairline separator
    DARK_BORDER_MUTED = "#334155"    # Card & control outlines
    DARK_TEXT_PRIMARY = "#F8FAFC"    # Slate 50 (>= 14:1 on canvas)
    DARK_TEXT_SECONDARY = "#CBD5E1"  # Slate 300 (>= 9.5:1 on card)
    DARK_TEXT_MUTED = "#94A3B8"      # Slate 400 (>= 5.2:1 on card)

    # Crisp Paper Light Palette
    LIGHT_BG_APP = "#F8FAFC"         # Slate 50 canvas
    LIGHT_BG_SURFACE = "#FFFFFF"     # Pure white rail / sheet
    LIGHT_BG_CARD = "#F1F5F9"        # Soft slate 100 card / input
    LIGHT_BG_HOVER = "#E2E8F0"       # Slate 200 hover
    LIGHT_BORDER = "#E2E8F0"         # Slate 200 hairline
    LIGHT_BORDER_MUTED = "#CBD5E1"   # Slate 300 card & control outlines
    LIGHT_TEXT_PRIMARY = "#0F172A"   # Slate 900 (>= 16:1 on white)
    LIGHT_TEXT_SECONDARY = "#334155" # Slate 700 (>= 9.5:1 on card)
    LIGHT_TEXT_MUTED = "#475569"     # Slate 600 (>= 6.5:1 on card)

    # Semantic Accents (theme-tuned for >= 4.5:1 WCAG contrast on surfaces & >= 4.5:1 with #FFFFFF)
    ACCENT_PRIMARY = "#2563EB"       # Solid CTA Blue (5.17:1 with #FFFFFF)
    ACCENT_PRIMARY_DARK_FG = "#60A5FA"  # 6.76:1 on #172554, 8.55:1 on #0B0F17
    ACCENT_PRIMARY_LIGHT = "#1D4ED8"    # 5.13:1 on #DBEAFE, 6.70:1 on #FFFFFF
    ACCENT_PRIMARY_HOVER = "#1D4ED8"
    ACCENT_PRIMARY_BG_DARK = "#172554"
    ACCENT_PRIMARY_BG_LIGHT = "#DBEAFE"

    ACCENT_SUCCESS = "#047857"       # Solid Emerald (5.48:1 with #FFFFFF)
    ACCENT_SUCCESS_DARK_FG = "#34D399"  # 7.3:1 on #064E3B
    ACCENT_SUCCESS_LIGHT = "#047857"    # 4.77:1 on #D1FAE5
    ACCENT_SUCCESS_BG_DARK = "#064E3B"
    ACCENT_SUCCESS_BG_LIGHT = "#D1FAE5"

    ACCENT_WARNING = "#B45309"       # Solid Amber (5.02:1 with #FFFFFF)
    ACCENT_WARNING_DARK_FG = "#FBBF24"  # 9.2:1 on #451A03
    ACCENT_WARNING_LIGHT = "#92400E"    # 6.8:1 on #FEF3C7
    ACCENT_WARNING_BG_DARK = "#451A03"
    ACCENT_WARNING_BG_LIGHT = "#FEF3C7"

    ACCENT_DANGER = "#DC2626"        # Solid Rose/Crimson (4.83:1 with #FFFFFF)
    ACCENT_DANGER_DARK_FG = "#F87171"   # 5.7:1 on #450A0A
    ACCENT_DANGER_LIGHT = "#B91C1C"     # 5.27:1 on #FEE2E2
    ACCENT_DANGER_BG_DARK = "#450A0A"
    ACCENT_DANGER_BG_LIGHT = "#FEE2E2"

    ACCENT_CYAN = "#0E7490"          # Solid Cyan (5.36:1 with #FFFFFF)
    ACCENT_CYAN_DARK_FG = "#22D3EE"     # 8.5:1 on #083344
    ACCENT_CYAN_LIGHT = "#155E75"       # 6.0:1 on #CFFAFE
    ACCENT_CYAN_BG_DARK = "#083344"
    ACCENT_CYAN_BG_LIGHT = "#CFFAFE"

    # Geometry & Spacing
    RADIUS_XS = 6
    RADIUS_SM = 8
    RADIUS_MD = 12
    RADIUS_LG = 16

    @classmethod
    def bg_app(cls, is_dark: bool) -> str:
        return cls.DARK_BG_APP if is_dark else cls.LIGHT_BG_APP

    @classmethod
    def bg_surface(cls, is_dark: bool) -> str:
        return cls.DARK_BG_SURFACE if is_dark else cls.LIGHT_BG_SURFACE

    @classmethod
    def bg_card(cls, is_dark: bool) -> str:
        return cls.DARK_BG_CARD if is_dark else cls.LIGHT_BG_CARD

    @classmethod
    def bg_hover(cls, is_dark: bool) -> str:
        return cls.DARK_BG_HOVER if is_dark else cls.LIGHT_BG_HOVER

    @classmethod
    def border(cls, is_dark: bool) -> str:
        return cls.DARK_BORDER if is_dark else cls.LIGHT_BORDER

    @classmethod
    def border_muted(cls, is_dark: bool) -> str:
        return cls.DARK_BORDER_MUTED if is_dark else cls.LIGHT_BORDER_MUTED

    @classmethod
    def text_primary(cls, is_dark: bool) -> str:
        return cls.DARK_TEXT_PRIMARY if is_dark else cls.LIGHT_TEXT_PRIMARY

    @classmethod
    def text_secondary(cls, is_dark: bool) -> str:
        return cls.DARK_TEXT_SECONDARY if is_dark else cls.LIGHT_TEXT_SECONDARY

    @classmethod
    def text_muted(cls, is_dark: bool) -> str:
        return cls.DARK_TEXT_MUTED if is_dark else cls.LIGHT_TEXT_MUTED

    @classmethod
    def primary(cls, is_dark: bool) -> str:
        return cls.ACCENT_PRIMARY_DARK_FG if is_dark else cls.ACCENT_PRIMARY_LIGHT

    @classmethod
    def solid_primary(cls) -> str:
        return cls.ACCENT_PRIMARY

    @classmethod
    def primary_bg(cls, is_dark: bool) -> str:
        return cls.ACCENT_PRIMARY_BG_DARK if is_dark else cls.ACCENT_PRIMARY_BG_LIGHT

    @classmethod
    def success(cls, is_dark: bool) -> str:
        return cls.ACCENT_SUCCESS_DARK_FG if is_dark else cls.ACCENT_SUCCESS_LIGHT

    @classmethod
    def solid_success(cls) -> str:
        return cls.ACCENT_SUCCESS

    @classmethod
    def success_bg(cls, is_dark: bool) -> str:
        return cls.ACCENT_SUCCESS_BG_DARK if is_dark else cls.ACCENT_SUCCESS_BG_LIGHT

    @classmethod
    def warning(cls, is_dark: bool) -> str:
        return cls.ACCENT_WARNING_DARK_FG if is_dark else cls.ACCENT_WARNING_LIGHT

    @classmethod
    def solid_warning(cls) -> str:
        return cls.ACCENT_WARNING

    @classmethod
    def warning_bg(cls, is_dark: bool) -> str:
        return cls.ACCENT_WARNING_BG_DARK if is_dark else cls.ACCENT_WARNING_BG_LIGHT

    @classmethod
    def danger(cls, is_dark: bool) -> str:
        return cls.ACCENT_DANGER_DARK_FG if is_dark else cls.ACCENT_DANGER_LIGHT

    @classmethod
    def solid_danger(cls) -> str:
        return cls.ACCENT_DANGER

    @classmethod
    def danger_bg(cls, is_dark: bool) -> str:
        return cls.ACCENT_DANGER_BG_DARK if is_dark else cls.ACCENT_DANGER_BG_LIGHT

    @classmethod
    def cyan(cls, is_dark: bool) -> str:
        return cls.ACCENT_CYAN_DARK_FG if is_dark else cls.ACCENT_CYAN_LIGHT

    @classmethod
    def solid_cyan(cls) -> str:
        return cls.ACCENT_CYAN

    @classmethod
    def cyan_bg(cls, is_dark: bool) -> str:
        return cls.ACCENT_CYAN_BG_DARK if is_dark else cls.ACCENT_CYAN_BG_LIGHT


def build_flet_theme(is_dark: bool) -> ft.Theme:
    """Build Material 3 Flet theme carrying Slate palette and custom scrollbars."""
    primary = ThemeTokens.primary(is_dark)
    surface = ThemeTokens.bg_surface(is_dark)
    canvas = ThemeTokens.bg_app(is_dark)
    card = ThemeTokens.bg_card(is_dark)
    text_pri = ThemeTokens.text_primary(is_dark)
    text_sec = ThemeTokens.text_secondary(is_dark)
    outline = ThemeTokens.border_muted(is_dark)
    thumb = ThemeTokens.DARK_BORDER_MUTED if is_dark else ThemeTokens.LIGHT_BORDER_MUTED

    return ft.Theme(
        use_material3=True,
        color_scheme_seed=primary,
        color_scheme=ft.ColorScheme(
            primary=primary,
            on_primary="#FFFFFF",
            primary_container=ThemeTokens.primary_bg(is_dark),
            on_primary_container=text_pri,
            secondary=ThemeTokens.cyan(is_dark),
            on_secondary="#FFFFFF",
            surface=surface,
            on_surface=text_pri,
            surface_container_lowest=canvas,
            surface_container=card,
            surface_container_high=ThemeTokens.bg_hover(is_dark),
            on_surface_variant=text_sec,
            outline=outline,
            outline_variant=ThemeTokens.border(is_dark),
            error=ThemeTokens.danger(is_dark),
            on_error="#FFFFFF",
        ),
        scrollbar_theme=ft.ScrollbarTheme(
            thumb_color=thumb,
            track_color="transparent",
            thickness=6,
            radius=4,
            interactive=True,
        ),
        visual_density=ft.VisualDensity.COMFORTABLE,
    )


def padding_symmetric(horizontal: float = 0, vertical: float = 0) -> ft.Padding:
    """Create symmetric padding."""
    return ft.Padding(left=horizontal, right=horizontal, top=vertical, bottom=vertical)


def padding_only(left: float = 0, top: float = 0, right: float = 0, bottom: float = 0) -> ft.Padding:
    """Create directional padding."""
    return ft.Padding(left=left, top=top, right=right, bottom=bottom)


def make_badge(text: str, bg_color: str, text_color: str, icon: str | None = None) -> ft.Container:
    """Create a compact, high-scanability semantic status badge."""
    controls: list[ft.Control] = []
    if icon:
        controls.append(ft.Icon(icon, size=12, color=text_color))
    controls.append(
        ft.Text(
            text,
            size=11,
            weight=ft.FontWeight.W_600,
            color=text_color,
        )
    )
    return ft.Container(
        content=ft.Row(controls, spacing=4, alignment=ft.MainAxisAlignment.CENTER, tight=True),
        bgcolor=bg_color,
        border_radius=ThemeTokens.RADIUS_XS,
        padding=padding_symmetric(horizontal=8, vertical=4),
    )


def page_header(
    title: str,
    subtitle: str,
    icon: str,
    is_dark: bool,
    badge_text: str | None = None,
    badge_bg: str | None = None,
    badge_fg: str | None = None,
    trailing: ft.Control | None = None,
) -> ft.Control:
    """Uniform Material 3 tool header used across all 12 workspaces."""
    accent = ThemeTokens.primary(is_dark)
    icon_badge = ft.Container(
        content=ft.Icon(icon, size=20, color=accent),
        width=40,
        height=40,
        border_radius=ThemeTokens.RADIUS_SM,
        bgcolor=ThemeTokens.primary_bg(is_dark),
        border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
        alignment=ft.Alignment.CENTER,
    )
    title_block = ft.Column(
        [
            ft.Text(
                title,
                size=18,
                weight=ft.FontWeight.W_700,
                color=ThemeTokens.text_primary(is_dark),
            ),
            ft.Text(
                subtitle,
                size=12,
                color=ThemeTokens.text_secondary(is_dark),
            ),
        ],
        spacing=2,
        expand=True,
    )

    right_controls: list[ft.Control] = []
    if badge_text:
        right_controls.append(
            make_badge(
                badge_text,
                badge_bg or ThemeTokens.bg_card(is_dark),
                badge_fg or ThemeTokens.text_secondary(is_dark),
            )
        )
    if trailing is not None:
        right_controls.append(trailing)

    header_row = ft.Row(
        [
            icon_badge,
            title_block,
            *(
                [ft.Row(right_controls, spacing=8, tight=True, wrap=True)]
                if right_controls
                else []
            ),
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    return ft.Column(
        [
            header_row,
            ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
        ],
        spacing=12,
    )


def section_card(
    content: ft.Control,
    is_dark: bool,
    title: str | None = None,
    subtitle: str | None = None,
    icon: str | None = None,
    trailing: ft.Control | None = None,
    padding: int = 16,
    expand: bool = False,
    bgcolor: str | None = None,
    border_color: str | None = None,
) -> ft.Container:
    """Material 3 surface card with crisp 1px hairline outline."""
    body_controls: list[ft.Control] = []
    if title or trailing is not None:
        head_items: list[ft.Control] = []
        if icon:
            head_items.append(ft.Icon(icon, size=18, color=ThemeTokens.primary(is_dark)))
        if title:
            title_col: list[ft.Control] = [
                ft.Text(
                    title,
                    size=14,
                    weight=ft.FontWeight.W_600,
                    color=ThemeTokens.text_primary(is_dark),
                )
            ]
            if subtitle:
                title_col.append(
                    ft.Text(
                        subtitle,
                        size=11,
                        color=ThemeTokens.text_muted(is_dark),
                    )
                )
            head_items.append(ft.Column(title_col, spacing=2, expand=True))
        else:
            head_items.append(ft.Container(expand=True))
        if trailing is not None:
            head_items.append(trailing)
        body_controls.append(
            ft.Row(head_items, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        )

    body_controls.append(content)
    return ft.Container(
        content=ft.Column(body_controls, spacing=12, tight=not expand, expand=expand),
        padding=padding,
        border_radius=ThemeTokens.RADIUS_MD,
        bgcolor=bgcolor or ThemeTokens.bg_surface(is_dark),
        border=ft.Border.all(1, border_color or ThemeTokens.border_muted(is_dark)),
        expand=expand,
    )


def status_banner(message: str, level: str, is_dark: bool) -> ft.Container:
    """Consistent inline status callout across all tools."""
    palette = {
        "info": (ThemeTokens.primary(is_dark), ThemeTokens.primary_bg(is_dark), ft.Icons.INFO_OUTLINE),
        "success": (ThemeTokens.success(is_dark), ThemeTokens.success_bg(is_dark), ft.Icons.CHECK_CIRCLE_OUTLINE),
        "warning": (ThemeTokens.warning(is_dark), ThemeTokens.warning_bg(is_dark), ft.Icons.WARNING_AMBER_ROUNDED),
        "error": (ThemeTokens.danger(is_dark), ThemeTokens.danger_bg(is_dark), ft.Icons.ERROR_OUTLINE),
    }
    fg, bg, icon = palette.get(level, palette["info"])
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(icon, size=18, color=fg),
                ft.Text(
                    message,
                    size=12,
                    weight=ft.FontWeight.W_500,
                    color=ThemeTokens.text_primary(is_dark),
                    expand=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=padding_symmetric(horizontal=12, vertical=10),
        border_radius=ThemeTokens.RADIUS_SM,
        bgcolor=bg,
        border=ft.Border.all(1, fg),
    )


def empty_state_panel(
    icon: str,
    title: str,
    subtitle: str,
    is_dark: bool,
    action: ft.Control | None = None,
) -> ft.Container:
    """Consistent empty state that teaches the workflow."""
    items: list[ft.Control] = [
        ft.Container(
            content=ft.Icon(icon, size=28, color=ThemeTokens.primary(is_dark)),
            width=56,
            height=56,
            border_radius=ThemeTokens.RADIUS_MD,
            bgcolor=ThemeTokens.primary_bg(is_dark),
            alignment=ft.Alignment.CENTER,
        ),
        ft.Text(
            title,
            size=14,
            weight=ft.FontWeight.W_600,
            color=ThemeTokens.text_primary(is_dark),
            text_align=ft.TextAlign.CENTER,
        ),
        ft.Text(
            subtitle,
            size=12,
            color=ThemeTokens.text_secondary(is_dark),
            text_align=ft.TextAlign.CENTER,
        ),
    ]
    if action is not None:
        items.append(action)

    return ft.Container(
        content=ft.Column(
            items,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=10,
            tight=True,
        ),
        padding=24,
        border_radius=ThemeTokens.RADIUS_MD,
        bgcolor=ThemeTokens.bg_card(is_dark),
        border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
        alignment=ft.Alignment.CENTER,
    )


def primary_button(
    label: str,
    icon: str | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    bgcolor: str | None = None,
    expand: bool = False,
) -> ft.FilledButton:
    """Unified Material 3 primary CTA button with 44px+ hit target."""
    return ft.FilledButton(
        label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        expand=expand,
        style=ft.ButtonStyle(
            bgcolor=bgcolor or ThemeTokens.solid_primary(),
            color="#FFFFFF",
            padding=padding_symmetric(horizontal=18, vertical=12),
            shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
        ),
    )


def outlined_button(
    label: str,
    icon: str | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    expand: bool = False,
) -> ft.OutlinedButton:
    """Unified Material 3 secondary outlined button."""
    return ft.OutlinedButton(
        label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        expand=expand,
        style=ft.ButtonStyle(
            padding=padding_symmetric(horizontal=14, vertical=12),
            shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
        ),
    )
