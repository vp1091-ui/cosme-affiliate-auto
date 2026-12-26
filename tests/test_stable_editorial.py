import datetime
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from content import clean_product_name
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

    def test_promo_prefix_removed_from_product_name(self):
        cases = [
            ("＼最大25%OFFクーポン発行中／HARIAS ハリアス 公式 クッションファンデX",
             "HARIAS ハリアス クッションファンデX"),
            ("＼エントリーで最大10万ポイント贈呈／NEW キルカバー クッション企画セット",
             "NEW キルカバー"),
            ("★20%OFF★容器リニューアル★[COSRX 公式] 「RX ザ・ビタミンC13セラム(20mL)」",
             "RX ザ・ビタミンC13セラム"),
            ("最大 発行中／HARIAS ハリアス クッションファンデX",
             "HARIAS ハリアス クッションファンデX"),
            ("大感謝祭★P10倍＋100円クーポン＋GIFT★[COSRX 公式]「RX ザ・ビタミンC23セラム 2世代 (20g)」",
             "RX ザ・ビタミンC23セラム"),
            ("【期間限定】最大39%OFFクーポン有！12/18 10:00～12/26 9:59【公式】オルナオーガニック クレンジング",
             "オルナオーガニック"),
            ("【お代金が半額チャンス12/26 9:59迄】 ミルボン ジェミールフラン シャンプー 200mL",
             "ミルボン"),
        ]
        for raw, expected_head in cases:
            cleaned = clean_product_name(raw, 30)
            self.assertTrue(cleaned.startswith(expected_head), cleaned)
            for promo in ("発行中", "エントリー", "贈呈", "リニューアル"):
                self.assertNotIn(promo, cleaned)
        # 正式名称の区切りやブランド名の一部は壊さない
        self.assertEqual(clean_product_name("化粧水／乳液 2点セット 保湿"),
                         "化粧水／乳液 2点セット 保湿")
        self.assertEqual(clean_product_name("ポイントメイクリムーバー 150ml"),
                         "ポイントメイクリムーバー 150ml")

    def test_meta_word_provided_information_rejected(self):
        markdown = ("## 商品の概要と主な特徴\n" + "説明です。" * 300
                    + "提供された情報にはレビュー本文が含まれていないため、"
                    + "使用感の傾向は読み取れません。")
        problems = validate_article(markdown, self.article_input)
        self.assertTrue(any("制作メタ表現" in p for p in problems))

    def test_unit_price_must_be_shown_numerically(self):
        # AVENE 16.2円/g、FANCL 22.0円/g。単価の数値がないと不合格。
        base = "## 商品の概要と主な特徴\n" + "説明です。" * 300
        problems = validate_article(base + "単価はやや低めです。", self.article_input)
        self.assertTrue(any("容量あたり単価" in p for p in problems))
        problems = validate_article(
            base + "1gあたり約16.2円と22円で、単価では対象商品が抑えられます。",
            self.article_input)
        self.assertFalse(any("容量あたり単価" in p for p in problems))

    def test_markdown_table_placeholder(self):
        html = markdown_to_html("## 見出し\n\n本文です。\n\n<!-- product-table -->", "<table></table>")
        self.assertIn('<h2 class="sec">見出し</h2>', html)
        self.assertIn("<table></table>", html)


if __name__ == "__main__":
    unittest.main()
