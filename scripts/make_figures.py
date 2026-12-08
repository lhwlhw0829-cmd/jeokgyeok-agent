"""설명서용 그림 생성.

처리 흐름도와 상태 기계를 matplotlib으로 그린다. 설명서 PDF가 이 파일들을 삽입한다.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
FONT = "/workspace/.fonts/NanumGothic-Regular.ttf"

if Path(FONT).exists():
    font_manager.fontManager.addfont(FONT)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=FONT).get_name()
plt.rcParams["axes.unicode_minus"] = False


def _box(ax, x, y, w, h, text, fc="#f2f2ee", ec="#4a4a45", fs=8.4, bold=False):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.012",
            linewidth=0.9, facecolor=fc, edgecolor=ec,
        )
    )
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color="#1c1c1a", linespacing=1.5)


def _arrow(ax, x1, y1, x2, y2, style="-|>", color="#4a4a45", ls="-"):
    ax.add_patch(
        FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=9,
                        linewidth=0.9, color=color, linestyle=ls, shrinkA=1, shrinkB=1)
    )


def pipeline() -> Path:
    fig, ax = plt.subplots(figsize=(7.4, 3.5), dpi=200)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    rows = [
        (0.86, "이벤트  공고 도착 · 공고 정정 · 사용자 답변 · 로컬 재생", "#e8ece6"),
        (0.70, "normalizer  원문 스냅샷 · content hash · 이전 판 diff", "#f2f2ee"),
        (0.54, "extractor  LLM 요건 추출 → 인용 검증 → 인자 검증 → 캐시 고정", "#f2f2ee"),
        (0.38, "gate  결정적 판정기 · 3값 논리 · 판정 해시", "#dfe7ef"),
    ]
    for y, text, fc in rows:
        _box(ax, 0.04, y, 0.62, 0.12, text, fc=fc)

    for i in range(len(rows) - 1):
        _arrow(ax, 0.35, rows[i][0], 0.35, rows[i + 1][0] + 0.12)

    # 분기
    _box(ax, 0.04, 0.20, 0.28, 0.11, "변화 없음 → 침묵\n(감사 로그만)", fc="#f7f3ea")
    _box(ax, 0.38, 0.20, 0.28, 0.11, "변화 있음 → Deep Agent\n브리프 · 일정 초안", fc="#e6efe6")
    _arrow(ax, 0.22, 0.38, 0.18, 0.31)
    _arrow(ax, 0.46, 0.38, 0.52, 0.31)

    _box(ax, 0.38, 0.03, 0.28, 0.11, "approval → action\n승인 후에만 실행", fc="#efe6e6")
    _arrow(ax, 0.52, 0.20, 0.52, 0.14)

    # 오른쪽 설명
    ax.text(0.72, 0.90, "게이트가 에이전트 앞에 있다", fontsize=8.6, fontweight="bold")
    ax.text(
        0.72, 0.60,
        "· 판정이 바뀌지 않은 공고는\n  에이전트 컨텍스트에 들어가지 않음\n"
        "· 13개 이벤트 중 4건은\n  에이전트 미호출 (토큰 0)\n"
        "· 같은 입력 → 같은 판정 해시",
        fontsize=7.4, va="top", linespacing=1.7, color="#33332f",
    )
    fig.tight_layout(pad=0.4)
    out = DOCS / "fig_pipeline.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    print(pipeline())


if __name__ == "__main__":
    main()
