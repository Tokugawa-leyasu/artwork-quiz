from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Sequence, TextIO


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_FILE = BASE_DIR / "artworks.json"
FIELDS = ("name", "creator", "date")
FIELD_LABELS = {
    "name": "作品名称",
    "creator": "创作者",
    "date": "创作时间",
}


@dataclass(frozen=True)
class Artwork:
    artwork_id: str
    image: Path
    name: str
    creator: str
    date: str
    accepted: Mapping[str, tuple[str, ...]]

    def canonical_answer(self, field: str) -> str:
        return str(getattr(self, field))


def _translate_punctuation(value: str) -> str:
    return value.translate(
        str.maketrans(
            {
                "’": "'",
                "‘": "'",
                "“": '"',
                "”": '"',
                "‐": "-",
                "‑": "-",
                "‒": "-",
                "–": "-",
                "—": "-",
                "−": "-",
                "―": "-",
            }
        )
    )


def normalize_text(value: str) -> str:
    """Normalize harmless spelling, spacing, punctuation, and accent differences."""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = _translate_punctuation(text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))

    # Treat common ways of writing approximate dates as the same expression.
    text = re.sub(r"\b(?:circa|approximately|approx|about|ca|c)\b\.?", "c", text)

    # Accept dotted era abbreviations such as B.C.E. and A.D.
    text = re.sub(r"\bb\s*\.?\s*c\s*\.?\s*e\b\.?", "bce", text)
    text = re.sub(r"\ba\s*\.?\s*d\b\.?\s*(\d+)", r"\1 ce", text)
    text = re.sub(r"(\d+)\s*a\s*\.?\s*d\b\.?", r"\1 ce", text)

    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    text = re.sub(r"\s*-\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip(" -")


def answer_is_correct(artwork: Artwork, field: str, answer: str) -> bool:
    normalized_answer = normalize_text(answer)
    if not normalized_answer:
        return False
    accepted = {normalize_text(candidate) for candidate in artwork.accepted[field]}
    return normalized_answer in accepted


def evaluate_answers(artwork: Artwork, answers: Mapping[str, str]) -> dict[str, bool]:
    return {
        field: answer_is_correct(artwork, field, answers.get(field, ""))
        for field in FIELDS
    }


def load_artworks(data_file: Path = DEFAULT_DATA_FILE) -> tuple[list[Artwork], int]:
    data_path = data_file.expanduser().resolve()
    try:
        payload = json.loads(data_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"找不到题库文件：{data_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"题库文件不是有效的 JSON：{data_path}（{exc}）") from exc

    required_correct = payload.get("required_correct")
    if (
        not isinstance(required_correct, int)
        or isinstance(required_correct, bool)
        or required_correct < 1
    ):
        raise ValueError("题库中的 required_correct 必须是正整数。")

    raw_artworks = payload.get("artworks")
    if not isinstance(raw_artworks, list) or not raw_artworks:
        raise ValueError("题库中没有作品。")

    base_dir = data_path.parent
    artworks: list[Artwork] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_artworks, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 个作品的数据格式不正确。")

        artwork_id = str(raw.get("id", "")).strip()
        image_name = str(raw.get("image", "")).strip()
        if not artwork_id or artwork_id in seen_ids:
            raise ValueError(f"第 {index} 个作品的 id 为空或重复。")
        seen_ids.add(artwork_id)

        image_path = (base_dir / image_name).resolve()
        try:
            image_path.relative_to(base_dir)
        except ValueError as exc:
            raise ValueError(f"作品 {artwork_id} 的图片路径超出项目目录。") from exc
        if not image_path.is_file():
            raise ValueError(f"作品 {artwork_id} 的图片不存在：{image_path}")

        canonical: dict[str, str] = {}
        for field in FIELDS:
            value = raw.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"作品 {artwork_id} 缺少字段：{field}")
            canonical[field] = value.strip()

        raw_answers = raw.get("answers", {})
        accepted: dict[str, tuple[str, ...]] = {}
        for field in FIELDS:
            candidates = (
                raw_answers.get(field, [canonical[field]])
                if isinstance(raw_answers, dict)
                else None
            )
            if not isinstance(candidates, list) or not candidates:
                raise ValueError(f"作品 {artwork_id} 的 answers.{field} 必须是非空列表。")
            cleaned = tuple(
                str(candidate).strip()
                for candidate in candidates
                if str(candidate).strip()
            )
            if not cleaned:
                raise ValueError(f"作品 {artwork_id} 的 answers.{field} 没有有效答案。")
            accepted[field] = cleaned

        artworks.append(
            Artwork(
                artwork_id=artwork_id,
                image=image_path,
                name=canonical["name"],
                creator=canonical["creator"],
                date=canonical["date"],
                accepted=accepted,
            )
        )

    return artworks, required_correct


def random_order(
    artworks: Sequence[Artwork], rng: random.Random | None = None
) -> Iterator[Artwork]:
    """Yield shuffled cycles so every artwork appears once before a reshuffle."""
    chooser = rng if rng is not None else random.SystemRandom()
    previous_id: str | None = None
    while True:
        cycle = list(artworks)
        chooser.shuffle(cycle)
        if len(cycle) > 1 and previous_id is not None and cycle[0].artwork_id == previous_id:
            cycle[0], cycle[1] = cycle[1], cycle[0]
        for artwork in cycle:
            previous_id = artwork.artwork_id
            yield artwork


def open_in_default_viewer(image_path: Path) -> None:
    """Open an image with the operating system's default image viewer."""
    path_text = str(image_path)
    if sys.platform == "win32":
        startfile = getattr(os, "startfile", None)
        if startfile is None:
            raise OSError("当前 Python 不支持 os.startfile。")
        startfile(path_text)
    elif sys.platform == "darwin":
        subprocess.Popen(
            ["open", path_text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.Popen(
            ["xdg-open", path_text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def _write(output: TextIO, message: str = "") -> None:
    output.write(message + "\n")
    output.flush()


def _print_correct_answer(output: TextIO, artwork: Artwork) -> None:
    _write(output, "正确答案：")
    for field in FIELDS:
        _write(output, f"  {FIELD_LABELS[field]}：{artwork.canonical_answer(field)}")


def run_quiz(
    artworks: Sequence[Artwork],
    required_correct: int,
    *,
    open_image: Callable[[Path], None] = open_in_default_viewer,
    input_func: Callable[[str], str] = input,
    output: TextIO = sys.stdout,
    order: Iterable[Artwork] | None = None,
    rng: random.Random | None = None,
    show_path_only: bool = False,
) -> None:
    _write(output, "=" * 60)
    _write(output, "艺术作品三要素练习")
    _write(
        output,
        f"题库共 {len(artworks)} 幅作品，随机抽取；同一幅需正确输入 {required_correct} 遍。",
    )
    _write(output, "每遍依次输入作品名称、创作者、创作时间，三项全部正确才算一遍。")
    _write(output, "任意一项答错都会显示正确答案并清零本题进度，随后须重新正确输入三遍。")
    _write(output, "输入英文答案；随时按 Ctrl+C 退出。")
    _write(output, "=" * 60)

    question_number = 0
    chosen_order = order if order is not None else random_order(artworks, rng)
    for artwork in chosen_order:
        question_number += 1
        _write(output)
        _write(output, "-" * 60)
        _write(output, f"第 {question_number} 幅随机作品")
        if show_path_only:
            _write(output, f"图片路径：{artwork.image}")
        else:
            try:
                open_image(artwork.image)
            except Exception as exc:  # The quiz remains usable if a viewer cannot be launched.
                _write(output, f"无法自动打开图片查看器：{exc}")
                _write(output, f"请手动打开这张图片：{artwork.image}")
            else:
                _write(output, "图片已用系统默认查看器打开。")
        _write(output, "-" * 60)

        correct_count = 0
        attempt_number = 0
        while correct_count < required_correct:
            attempt_number += 1
            _write(output)
            _write(
                output,
                f"[第 {attempt_number} 次输入｜本题已正确 {correct_count}/{required_correct} 遍]",
            )
            answers: dict[str, str] = {}
            for field in FIELDS:
                answers[field] = input_func(f"{FIELD_LABELS[field]}> ")

            verdict = evaluate_answers(artwork, answers)
            wrong_fields = [field for field in FIELDS if not verdict[field]]
            if not wrong_fields:
                correct_count += 1
                _write(output, f"结果：正确（本题 {correct_count}/{required_correct} 遍）")
                continue

            wrong_labels = "、".join(FIELD_LABELS[field] for field in wrong_fields)
            correct_count = 0
            _write(output, f"结果：错误（未通过：{wrong_labels}）")
            _print_correct_answer(output, artwork)
            _write(
                output,
                f"本题进度已清零。请对照正确答案，重新完整地正确输入 {required_correct} 遍。",
            )

        _write(output, f"本题通过！已完成 {required_correct}/{required_correct} 遍。")
        _print_correct_answer(output, artwork)
        _write(output, "即将随机显示下一幅作品……")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="艺术作品名称、创作者、创作时间终端练习")
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA_FILE,
        help="题库 JSON 文件路径（默认使用项目内的 artworks.json）",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="不自动打开图片查看器，仅在终端显示图片路径",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        artworks, required_correct = load_artworks(args.data)
    except (OSError, ValueError) as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        return 2

    try:
        run_quiz(
            artworks,
            required_correct,
            open_image=open_in_default_viewer,
            show_path_only=args.no_open,
        )
    except KeyboardInterrupt:
        print("\n已退出练习。")
        return 130
    except EOFError:
        print("\n已退出练习。")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
