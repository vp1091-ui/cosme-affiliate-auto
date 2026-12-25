import datetime
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from editorial import build_input, markdown_to_html, parse_capacity, validate_article
from product_id import assign_stable_ids, stable_product_id


AVENE = {
    "id": "rakuten-rakuten24-4964259674763",
    "name": "アベンヌ 薬用ハンドクリーム 敏感肌用 無香料 大容量(102g)",
    "keyword": "ハンドクリーム 保湿",
    "price": 1650,
    "review_avg": 4.73,
    "review_count": 259,
    "shop": "楽天24",
    "postage_flag": 0,
    "caption": "医薬部外品。無香料。有効成分グリチルリチン酸モノアンモニウム。",
    "url": "https://hb.afl.rakuten.co.jp/hgc/x/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Frakuten24%2F4964259674763%2F",
}
FANCL = {
    "id": "rakuten-fancl-hand",
    "name": "ファンケル 薬用ハンドクリーム 50g",
    "keyword": "ハンドクリーム 保湿",
    "price": 1100,
    "review_avg": 4.71,
    "review_count": 904,
    "shop": "FANCL公式ショップ 楽天市場店",
    "postage_flag": 0,
    "caption": "医薬部外品。50g。",
}


class StableIdTest(unittest.TestCase):
    def test_rakuten_affiliate_url(self):
        self.assertEqual(stable_product_id(AVENE), "rakuten-rakuten24-4964259674763")

    def test_order_does_not_change_id_and_duplicates_collapse(self):
        first = assign_stable_ids([dict(AVENE), dict(FANCL)])
        second = assign_stable_ids([dict(FANCL), dict(AVENE), dict(AVENE)])
        self.assertEqual({p["id"] for p in first}, {p["id"] for p in second})
        self.assertEqual(len(second), 2)


class EditorialTest(unittest.TestCase):
    def setUp(self):
        self.today = datetime.date(2026, 12, 23)
        self.article_input = build_input(
            AVENE, {"ハンドクリーム 保湿": [AVENE, FANCL]}, self.today)

    def test_capacity_and_comparison(self):
        self.assertEqual(parse_capacity(AVENE), (102.0, "g"))
        self.assertEqual(self.article_input["comparison"]["id"], FANCL["id"])
        self.assertEqual(self.article_input["product"]["unit_price"], 16.2)

    def test_validation_rejects_invented_number_and_ng(self):
        markdown = "## 商品の概要と主な特徴\n" + "説明です。" * 300 + "9999円で治ります。"
        problems = validate_article(markdown, self.article_input)
        self.assertTrue(any("入力にない数値" in p for p in problems))
        self.assertTrue(any("NG表現" in p for p in problems))

    def test_short_name_and_meta_word_rejection(self):
        self.assertIn("short_name", self.article_input["comparison"])
        self.assertLessEqual(len(self.article_input["comparison"]["short_name"]), 30)
        markdown = ("## 商品の概要と主な特徴\n" + "説明です。" * 300
                    + "提供された入力データには口コミ本文が含まれていないため、"
                    + "使用感の詳細は省略します。")
        problems = validate_article(markdown, self.article_input)
        self.assertTrue(any("制作メタ表現" in p for p in problems))

    def test_markdown_table_placeholder(self):
        html = markdown_to_html("## 見出し\n\n本文です。\n\n<!-- product-table -->", "<table></table>")
        self.assertIn('<h2 class="sec">見出し</h2>', html)
        self.assertIn("<table></table>", html)


if __name__ == "__main__":
    unittest.main()
