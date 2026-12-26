from __future__ import annotations

import io
import random
import unittest
from collections import Counter
from itertools import islice

import main as quiz


class FakeInput:
    def __init__(self, responses: list[str]) -> None:
        self._responses = iter(responses)
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        try:
            return next(self._responses)
        except StopIteration as exc:
            raise EOFError from exc


def answer_for(artwork: quiz.Artwork) -> list[str]:
    return [artwork.name, artwork.creator, artwork.date]


class QuizTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.artworks, cls.required_correct = quiz.load_artworks()

    def run_one(
        self, artwork: quiz.Artwork, responses: list[str]
    ) -> tuple[str, FakeInput, list]:
        output = io.StringIO()
        fake_input = FakeInput(responses)
        opened: list = []
        quiz.run_quiz(
            self.artworks,
            self.required_correct,
            open_image=opened.append,
            input_func=fake_input,
            output=output,
            order=[artwork],
        )
        return output.getvalue(), fake_input, opened

    def test_source_contains_twelve_valid_artworks(self) -> None:
        self.assertEqual(12, len(self.artworks))
        self.assertEqual(3, self.required_correct)
        self.assertEqual(12, len({artwork.artwork_id for artwork in self.artworks}))
        self.assertEqual(12, len({artwork.image for artwork in self.artworks}))
        self.assertTrue(all(artwork.image.is_file() for artwork in self.artworks))
        self.assertEqual("The School of Athens", self.artworks[0].name)
        self.assertEqual("The Gleaners", self.artworks[-1].name)

    def test_normalization_accepts_harmless_typography_differences(self) -> None:
        self.assertEqual(
            "c 12th 11th century bce",
            quiz.normalize_text("c. 12th–11th century B.C.E."),
        )
        self.assertEqual(
            "jean honore fragonard",
            quiz.normalize_text("Jean-Honoré Fragonard"),
        )
        self.assertEqual(
            "notre dame de paris",
            quiz.normalize_text("Notre Dame de Paris"),
        )
        self.assertEqual("547 ce", quiz.normalize_text("A.D. 547"))

    def test_all_three_fields_must_match(self) -> None:
        artwork = self.artworks[0]
        good = {
            "name": "the school of athens",
            "creator": "Raffaello Sanzio",
            "date": "1509-1511",
        }
        self.assertEqual(
            {"name": True, "creator": True, "date": True},
            quiz.evaluate_answers(artwork, good),
        )
        bad = dict(good, date="1512")
        self.assertEqual(
            {"name": True, "creator": True, "date": False},
            quiz.evaluate_answers(artwork, bad),
        )
        self.assertFalse(quiz.answer_is_correct(artwork, "name", "   "))

    def test_wrong_answer_reveals_answers_and_requires_three_from_zero(self) -> None:
        artwork = self.artworks[0]
        wrong = ["School of Athens", "Raphael", "1509–1511"]
        responses = wrong + answer_for(artwork) * 3
        output, fake_input, opened = self.run_one(artwork, responses)

        self.assertEqual([artwork.image], opened)
        self.assertEqual(12, len(fake_input.prompts))
        self.assertEqual(1, output.count("结果：错误"))
        self.assertEqual(3, output.count("结果：正确"))
        self.assertIn("未通过：作品名称", output)
        self.assertIn("正确答案：", output)
        self.assertIn("作品名称：The School of Athens", output)
        self.assertIn("创作者：Raphael", output)
        self.assertIn("创作时间：1509–1511", output)
        self.assertIn("本题进度已清零", output)
        self.assertIn("本题通过！已完成 3/3 遍。", output)

    def test_error_after_two_correct_answers_resets_progress(self) -> None:
        artwork = self.artworks[2]
        correct = answer_for(artwork)
        wrong = [artwork.name, "Wrong creator", artwork.date]
        responses = correct * 2 + wrong + correct * 3
        output, _, _ = self.run_one(artwork, responses)

        # Two answers succeeded before the error, then three fresh successes were required.
        self.assertEqual(5, output.count("结果：正确"))
        self.assertEqual(1, output.count("结果：错误"))
        self.assertIn("本题已正确 2/3 遍", output)
        self.assertIn("未通过：创作者", output)
        self.assertIn("本题进度已清零", output)
        self.assertIn("本题通过！已完成 3/3 遍。", output)

    def test_three_clean_correct_answers_pass_without_error(self) -> None:
        artwork = self.artworks[9]
        responses = answer_for(artwork) * 3
        output, fake_input, _ = self.run_one(artwork, responses)

        self.assertEqual(9, len(fake_input.prompts))
        self.assertEqual(3, output.count("结果：正确"))
        self.assertNotIn("结果：错误", output)
        self.assertIn("本题通过！已完成 3/3 遍。", output)

    def test_random_order_is_shuffled_and_never_repeats_back_to_back(self) -> None:
        rng = random.Random(20261226)
        sequence = list(islice(quiz.random_order(self.artworks, rng), 48))
        counts = Counter(item.artwork_id for item in sequence)

        self.assertEqual({artwork.artwork_id: 4 for artwork in self.artworks}, dict(counts))
        self.assertTrue(
            all(left.artwork_id != right.artwork_id for left, right in zip(sequence, sequence[1:]))
        )
        for start in range(0, 48, 12):
            cycle = sequence[start : start + 12]
            self.assertEqual(12, len({item.artwork_id for item in cycle}))


if __name__ == "__main__":
    unittest.main()
