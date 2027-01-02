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

    def test_capacity_multiplier_notation(self):
        # 「1ml×28包」を1mlと解釈して単価が28倍になる誤りの再発防止。
        cases = [
            ({"name": "生ビタミンC 美白美容液 1ml×28包 医薬部外品"}, (28.0, "ml")),
            ({"name": "化粧水 30ml×2本"}, (60.0, "ml")),
            ({"name": "クリーム 50g×3個"}, (150.0, "g")),
            ({"name": "美容液 28包×1ml"}, (28.0, "ml")),
            ({"name": "化粧水 30ml x 2"}, (60.0, "ml")),
            ({"name": "化粧水 30mlX2本セット"}, (60.0, "ml")),
            ({"name": "美容液 1ml×28包×2箱"}, (56.0, "ml")),
            # 掛け算でない表記は従来どおり（合計か1本分か判別できないため）。
            ({"name": "2本セット 化粧水 30ml"}, (30.0, "ml")),
            # 先に合計容量が書かれている場合はそちらを優先する。
            ({"name": "フルーシー 美容液 28ml 1ml×28包 / 1ml×13包"}, (28.0, "ml")),
            # 寸法表記は掛け算として拾わない。
            ({"name": "シートマスク 2g×3cm"}, (2.0, "g")),
            # 個包装の合計容量（caption由来）。
            ({"name": "VinnaC 美容液 個包装 20包",
              "caption": "内容量1箱20包入り（1包あたり0.7ml）"}, (14.0, "ml")),
        ]
        for product, expected in cases:
            self.assertEqual(parse_capacity(product), expected, product)

    def test_capacity_set_total_notation(self):
        # セット単価を1個分で計算する誤りの再発防止。明記がある場合だけ合計にする。
        cases = [
            # 商品名に個数、説明文の内容量に1本分（実例: 2,320円/10.5g=約221.0円/g）。
            ({"name": "マジックキス 落ちない口紅 ブルー3本 3本セット",
              "caption": "◇商品情報 内容量：3.5g 原産国：アメリカ"}, (10.5, "g")),
            # 各容量の2点セット（実例: 5,720円/1,000ml=約5.7円/ml）。
            ({"name": "アロマシャンプー＆トリートメント セット (各500ml)"},
             (1000.0, "ml")),
            # 構成品2点の容量が両方明記されたセット。
            ({"name": "ミルボン シャンプー 500mL + トリートメント 500g 選べるセット"},
             (1000.0, "ml")),
            ({"name": "LUFT シャンプー トリートメント セット 500mL/450mL"},
             (950.0, "ml")),
            # 説明文側の合計明記を優先する。
            ({"name": "ディブ クレンジングオイル 500ml 2本セット",
              "caption": "内容量：500ml × 2本"}, (1000.0, "ml")),
            ({"name": "クレンジングバーム 3個セット",
              "caption": "内容量:90g（約50日分）×3"}, (270.0, "g")),
            ({"name": "ルベル シャンプー ＆ トリートメント 2500mL 選べる2本セット",
              "caption": "商品詳細 内容量 各2500mL"}, (5000.0, "ml")),
            ({"name": "キュレル UVエッセンス 50g 3個セット",
              "caption": "商品情報 内容量50g"}, (150.0, "g")),
            ({"name": "リップ 1本あたり3.5g 3本セット"}, (10.5, "g")),
            ({"name": "【2本セット】クレンジングオイル ボトル容量200ml"},
             (400.0, "ml")),
            # 誤判定しないケース。
            ({"name": "2本セット 化粧水 30ml"}, (30.0, "ml")),
            ({"name": "選べる香り 化粧水 各500ml"}, (500.0, "ml")),
            ({"name": "クレンジングゲル 200g 1本 2本セット 3本セット"},
             (200.0, "g")),
            ({"name": "BBクリーム 50ml 1本 2本セット",
              "caption": "内容量：50ml"}, (50.0, "ml")),
            # 複数容量の羅列は、説明文の明記がなければ判別できないため
            # 単価を出さない（最初の数字を拾うと結論が逆転しうる）。
            ({"name": "美容液 30mL 50ml セット"}, (None, "")),
            ({"name": "リップ 合計内容量10.5g 3本セット"}, (10.5, "g")),
            ({"name": "シャンプー＆トリートメント 500ml セット"}, (500.0, "ml")),
        ]
        for product, expected in cases:
            self.assertEqual(parse_capacity(product), expected, product)

    def test_capacity_multiple_values_in_name(self):
        # 実例: キールズ「30mL 50ml セット」は現品50mLが価格対象。
        # 30mlで計算すると1mlあたり315.3円となり結論が逆転する。
        cases = [
            ({"name": "キールズ 透明美白美容液 30mL 50ml セット 医薬部外品",
              "caption": "透明美白美容液 50mL セット内容 【現品】"
                         "・キールズ DS クリアリーブライト エッセンス 50mL×1 "
                         "【試供品】・キールズ DS プレセラム 1.5mL×2"},
             (50.0, "ml")),
            # セット内容の明記でも現品容量を優先する。
            ({"name": "美容液 30mL 50ml セット",
              "caption": "セット内容：美容液 50ml"}, (50.0, "ml")),
            # 内容量の明記が単一値ならそれを価格対象とする。
            ({"name": "美容液 30mL 50ml セット",
              "caption": "商品情報 内容量：50ml"}, (50.0, "ml")),
            # 内容量側にも複数値が並ぶ場合は判別できないため出さない。
            ({"name": "クレンジングオイル 175mL / 大容量 350mL",
              "caption": "内容量 175mL 約2ヵ月分 350mL（ボトル/つめかえ用）"},
             (None, "")),
            # 容量選択肢・範囲表記・別商品の羅列は単価を出さない。
            ({"name": "ローション EX(110ml or 125ml)"}, (None, "")),
            ({"name": "オーガニック シアバター 各種容量（75g～140g）"},
             (None, "")),
            ({"name": "UVローションEX 35ml / UVシールドEX 30g / UVミルクEX 35g"},
             (None, "")),
            # 合算・合計明記で説明できる複数容量は従来どおり。
            ({"name": "シャンプー トリートメント セット 500mL/450mL"},
             (950.0, "ml")),
            ({"name": "フルーシー 美容液 28ml 1ml×28包 / 1ml×13包"},
             (28.0, "ml")),
            # 現品の散文（購入検討等）は容量明記として拾わない。
            ({"name": "ハンドクリーム 5g お試し",
              "caption": "現品の購入をご検討中の方へ。内容量は5gです。"},
             (5.0, "g")),
        ]
        for product, expected in cases:
            self.assertEqual(parse_capacity(product), expected, product)

    def test_short_name_no_dangling_fragment(self):
        # 切り取りで末尾に接続記号・助詞だけが残る壊れた短縮名を防ぐ。
        cases = [
            ("VC 100 ダブル リペア セラム [ ビタミンC × 美容液 ] ドクターシーラボ",
             "VC 100 ダブル リペア セラム ビタミンC…"),
            ("ミルボン グランドリンケージ シャンプー 500mL + トリートメント 500g",
             "ミルボン グランドリンケージ シャンプー 500mL…"),
            ("手荒れ アクアテクトゲル20g アースケア 手袋 を使う前に塗るクリーム",
             "アクアテクトゲル20g アースケア"),
        ]
        for raw, expected in cases:
            self.assertEqual(clean_product_name(raw, 30), expected, raw)

    def test_short_name_no_appeal_fragment(self):
        # 訴求文の断片（手袋をしても治らない…）が短縮名に残らない。
        cases = [
            ("手荒れ アクアテクトゲル20g アースケア 公式 手袋 を しても "
             "ハンドクリーム を 使っても 治らない 手 肌 に 高保湿 クリーム",
             "アクアテクトゲル20g アースケア"),
            ("アクアテクトゲル20g アースケア 手袋をしても治らない手肌に",
             "アクアテクトゲル20g アースケア"),
            ("【頑固な毛穴の黒ずみ汚れに！】パーフェクトワン フォーカス "
             "スムースクレンジングバーム 75g",
             "パーフェクトワン フォーカス スムースクレンジングバーム 75g"),
            ("【DUOが徹底追求した毛穴対策・黒ずみ毛穴ケア！】 "
             "ザ クレンジングバーム ブラックリペア",
             "DUO ザ クレンジングバーム ブラックリペア"),
            ("エステティシャン ヒィロ 開発！サロン発想の毛穴エステ"
             "クレンジング！DearLily ディアリリー ブルームクレイクレンジング",
             "DearLily ディアリリー ブルームクレイクレンジング"),
            ("20%OFFクーポン有！オルナオーガニック クレンジング ジェル 130g",
             "オルナオーガニック クレンジング ジェル 130g"),
            # 正式名称・複合語・キーワード型は壊さない。
            ("化粧水／乳液 2点セット 保湿", "化粧水／乳液 2点セット 保湿"),
            ("アベンヌ 薬用ハンドクリーム 敏感肌用 手荒れ予防 保湿 102g",
             "アベンヌ 薬用ハンドクリーム 敏感肌用 手荒れ予防 保湿 102g"),
            ("毛穴クレンジングゲル 200g", "毛穴クレンジングゲル 200g"),
            ("毛穴 美容液 エビス cエッセンス 20ml",
             "毛穴 美容液 エビス cエッセンス 20ml"),
            ("化粧水 と 乳液 セット", "化粧水 と 乳液 セット"),
            ("日焼け止め 顔 界面活性剤無配合 セラミド",
             "日焼け止め 顔 界面活性剤無配合 セラミド"),
        ]
        for raw, expected in cases:
            self.assertEqual(clean_product_name(raw, 60), expected, raw)

    def test_validation_rejects_broken_comparison_sentence(self):
        uv = {"id": "rakuten-uv", "name": "日焼け止め ノンケミカル ウルンラップ UVクリーム",
              "keyword": "日焼け止め", "price": 1780, "review_avg": 4.5,
              "review_count": 1611, "caption": "内容量：25g"}
        target = {"id": "rakuten-uv2", "name": "日焼け止め 紫外線吸収剤不使用 透明 ジェル",
                  "keyword": "日焼け止め", "price": 2100, "review_avg": 4.61,
                  "review_count": 93, "caption": "内容量30g"}
        article_input = build_input(target, {"日焼け止め": [target, uv]}, self.today)
        base = "## 商品の概要と主な特徴\n" + "説明です。" * 300
        problems = validate_article(
            base + "比較対象の日は、内容量や仕様に違いがあります。", article_input)
        self.assertTrue(any("壊れた文" in p for p in problems))
        problems = validate_article(
            base + "比較対象の日焼け止めは、内容量や仕様に違いがあります。",
            article_input)
        self.assertFalse(any("壊れた文" in p for p in problems))

    def test_validation_rejects_heading_name_typo(self):
        kiehls = {"id": "rakuten-kiehls", "name": "キールズ 透明美白美容液 50ml",
                  "keyword": "美容液", "price": 9460, "review_avg": 4.76,
                  "review_count": 3742, "caption": ""}
        target = {"id": "rakuten-vc100", "name": "VC100 ダブル リペア セラム 30ml",
                  "keyword": "美容液", "price": 7920, "review_avg": 4.66,
                  "review_count": 198, "caption": ""}
        article_input = build_input(target, {"美容液": [target, kiehls]}, self.today)
        base = "## 商品の概要と主な特徴\n" + "説明です。" * 300
        problems = validate_article(
            base + "\n## キールズ 透明美保美容液 50mlと比べてどう違う？\n",
            article_input)
        self.assertTrue(any("誤変換" in p for p in problems))
        problems = validate_article(
            base + "\n## キールズ 透明美白美容液 50mlと比べてどう違う？\n",
            article_input)
        self.assertFalse(any("誤変換" in p for p in problems))

    def test_unit_price_with_set_capacity(self):
        lip = {"name": "マジックキス 落ちない口紅 ブルー3本 3本セット",
               "price": 2320, "keyword": "リップ", "review_avg": 4.7,
               "review_count": 23, "caption": "内容量：3.5g"}
        shampoo = {"name": "アロマシャンプー＆トリートメント セット (各500ml)",
                   "price": 5720, "keyword": "シャンプー", "review_avg": 4.34,
                   "review_count": 724, "caption": ""}
        lip_input = build_input(lip, {"リップ": [lip, FANCL]}, self.today)
        shampoo_input = build_input(
            shampoo, {"シャンプー": [shampoo, FANCL]}, self.today)
        self.assertEqual(lip_input["product"]["capacity"], 10.5)
        self.assertEqual(lip_input["product"]["unit_price"], 221.0)
        self.assertEqual(shampoo_input["product"]["capacity"], 1000.0)
        self.assertEqual(shampoo_input["product"]["unit_price"], 5.7)

    def test_unit_price_with_multiplier_capacity(self):
        # 実例: 3,960円 / (1ml×28包) = 約141.4円/ml（3960.0円ではない）。
        yunth = {"name": "【Yunth 公式】生ビタミンC 美白美容液 1ml×28包 医薬部外品",
                 "price": 3960, "keyword": "美容液", "review_avg": 4.69,
                 "review_count": 45706, "caption": ""}
        article_input = build_input(yunth, {"美容液": [yunth, FANCL]}, self.today)
        self.assertEqual(article_input["product"]["capacity"], 28.0)
        self.assertEqual(article_input["product"]["unit_price"], 141.4)

    def test_markdown_table_placeholder(self):
        html = markdown_to_html("## 見出し\n\n本文です。\n\n<!-- product-table -->", "<table></table>")
        self.assertIn('<h2 class="sec">見出し</h2>', html)
        self.assertIn("<table></table>", html)


if __name__ == "__main__":
    unittest.main()
