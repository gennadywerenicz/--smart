#!/usr/bin/env python3
"""Шаблоны точек для двух стёкол в SVG, размер в миллиметрах 1:1.

Запуск: python3 tools/make_dot_template.py
Печатать без масштабирования, проверить линейкой контрольный отрезок
50 мм, наклеить/нанести точки только по периферии, центр свободен.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lihtar.config import Config
from lihtar.geometry import plate_dot_offset_mm


def make_svg(cfg, plate_m, path):
    max_r = plate_dot_offset_mm(max(cfg.dot_angles_deg), plate_m) * 1.25
    size = 2 * max_r
    dots = []
    for ang in cfg.dot_angles_deg:
        r = plate_dot_offset_mm(ang, plate_m)
        for sx in (-1, 1):
            for sy in (-1, 1):
                # Вертикаль сжата 0.62 как в маске детектора.
                dots.append((max_r + sx * r, max_r + sy * r * 0.62))
    circles = "\n".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.2" fill="black"/>'
        for x, y in dots)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size:.0f}mm" height="{size:.0f}mm" viewBox="0 0 {size:.1f} {size:.1f}">
<rect width="100%" height="100%" fill="none" stroke="black" stroke-width="0.3"/>
<line x1="{max_r:.1f}" y1="0" x2="{max_r:.1f}" y2="{size:.1f}" stroke="gray" stroke-width="0.2"/>
<line x1="0" y1="{max_r:.1f}" x2="{size:.1f}" y2="{max_r:.1f}" stroke="gray" stroke-width="0.2"/>
{circles}
<line x1="5" y1="{size - 5:.1f}" x2="55" y2="{size - 5:.1f}" stroke="black" stroke-width="0.5"/>
<text x="5" y="{size - 8:.1f}" font-size="4">контроль 50 мм, стекло {plate_m * 1000:.0f} мм от линзы</text>
</svg>
"""
    Path(path).write_text(svg, encoding="utf-8")
    print(path, f"точек {len(dots)}, размер {size:.0f} мм")


if __name__ == "__main__":
    cfg = Config()
    out = Path(__file__).resolve().parent.parent / "templates"
    out.mkdir(exist_ok=True)
    make_svg(cfg, cfg.plate_a_m, out / "plate_A_180mm.svg")
    make_svg(cfg, cfg.plate_b_m, out / "plate_B_320mm.svg")
