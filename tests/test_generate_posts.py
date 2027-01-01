import pathlib
import random
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import generate_posts
from generate_posts import (POST_STYLES, audience_pairs, build_main_post,
                            build_reply_text, fact_lines)

PRODUCT = {
    "id": "rakuten-attenir-10000252",
    "name": "アテニア スキンクリア クレンズ オイル 175ml",
    "keyword": "クレンジング 毛穴",
    "price": 2200,
    "review_avg": 4.8,
    "review_count": 51393,
    "links": {"rakuten": "https://hb.afl.rakuten.co.jp/hgc/example/"},
    "caption": "内容量 175mL",
}

# 実際に使っている前提の言い回し (個人使用を装う表現) の代表例
PERSONAL_USE_PHRASES = [
    "カバンの中で",
    "いつも同じ場所にある",
    "手放せない",
    "リピートしています",
    "使い切",
    "私の定番",
    "愛用",
]


def peers_for(product, n=12):
    peers = [product]
    for i in range(n):
        peers.append({
            "id": f"rakuten-peer-{i}",
            "name": f"他社クレンジング{i} 150ml",
            "keyword": product["keyword"],
            "price": 1500 + i * 200,
            "review_avg": 4.2,
            "review_count": 100 + i * 10,
            "caption": "内容量 150mL",
        })
    return peers


class RestartConfigTest(unittest.TestCase):
    def test_sns_config_matches_restart_plan(self):
        sns = generate_posts.CFG["sns"]
        self.assertEqual(sns["max_posts_per_day"], 3)
        self.assertEqual(sns["draft_posts_per_day"], 6)
        self.assertFalse(sns["reply_include_rakuten"])
        self.assertFalse(sns["reply_cache_buster"])
        for pool in (sns["main_hashtags"], sns["hashtags"], sns["chat_hashtags"]):
            for entry in pool:
                self.assertLessEqual(entry.count("#"), 1, entry)
                self.assertNotIn("繋がりたい", entry)


class MainPostTest(unittest.TestCase):
    def test_main_post_is_audience_fit_style(self):
        fits = {fit for _p, fit, _u in audience_pairs(PRODUCT, peers_for(PRODUCT))}
        unfits = {unfit for _p, _f, unfit in audience_pairs(PRODUCT, peers_for(PRODUCT))}
        for seed in range(20):
            text = build_main_post(PRODUCT, random.Random(seed),
                                   peers=peers_for(PRODUCT))
            self.assertLessEqual(len(text), 140)
            self.assertIn("#PR", text)
            # ハッシュタグは #PR を除いて0〜1個
            tags = [t for t in re.findall(r"#\S+", text) if t != "#PR"]
            self.assertLessEqual(len(tags), 1, text)
            # 向いてる人・向いてない人の両方が入っている
            self.assertTrue(any(fit in text for fit in fits), text)
            self.assertTrue(any(unfit in text for unfit in unfits), text)
            # 実データ由来の数字が入っている
            self.assertRegex(text, r"\d", text)
            for phrase in PERSONAL_USE_PHRASES:
                self.assertNotIn(phrase, text)

    def test_post_styles_rotate_and_differ(self):
        # 文型をずらすと骨格が変わる (同型の繰り返しにしない)
        skeletons = set()
        for style in range(len(POST_STYLES)):
            text = build_main_post(PRODUCT, random.Random(0),
                                   peers=peers_for(PRODUCT), style=style)
            skeleton = re.sub(r"[^\s、。？\n]", "x", text)
            skeletons.add(skeleton)
            self.assertLessEqual(len(text), 140)
        self.assertEqual(len(skeletons), len(POST_STYLES))

    def test_audience_pairs_come_from_real_traits(self):
        # オイルタイプ + レビュー5万件超の商品では、その特性由来の候補が出る
        joined = " ".join(fit + unfit for _p, fit, unfit
                          in audience_pairs(PRODUCT, peers_for(PRODUCT)))
        self.assertIn("メイクをしっかり落としたい人", joined)
        self.assertIn("口コミの母数で判断したい人", joined)
        # 商品名・説明文にない属性 (無香料・W洗顔不要) は主張しない
        self.assertNotIn("香りが苦手な人", joined)
        self.assertNotIn("夜の手順を減らしたい人", joined)

    def test_main_post_uses_short_name(self):
        long_named = dict(
            PRODUCT,
            name="【ポイント10倍】アテニア スキンクリア クレンズ オイル 175ml "
                 "クレンジングオイル メイク落とし 毛穴 くすみ 角質 角栓 詰め替え "
                 "エイジングケア 洗顔 乾燥肌 敏感肌 送料無料")
        text = build_main_post(long_named, random.Random(3),
                               peers=peers_for(long_named))
        self.assertLessEqual(len(text), 140)
        self.assertNotIn("ポイント10倍", text)
        self.assertNotIn("送料無料", text)

    def test_fact_lines_use_only_real_data(self):
        lines = fact_lines(PRODUCT, peers_for(PRODUCT))
        joined = "".join(text for _kind, text in lines)
        self.assertIn("51,393件", joined)
        self.assertIn("平均★4.8", joined)
        self.assertIn("2,200円", joined)
        # 2200円 / 175ml = 約12.6円/ml
        self.assertIn("1mlあたり約12.6円", joined)

    def test_no_data_no_invented_numbers(self):
        bare = {"id": "x", "name": "無名クレンジング", "keyword": "クレンジング 毛穴",
                "price": 0, "review_avg": 0, "review_count": 0, "caption": ""}
        for _kind, line in fact_lines(bare):
            self.assertNotRegex(line, r"\d", line)
        text = build_main_post(bare, random.Random(1))
        # 数字の材料がない商品では、本文に数字を作らない
        self.assertNotRegex(text, r"\d", text)
        self.assertIn("人", text)

    def test_unit_price_needs_capacity_in_name(self):
        # caption にだけ容量があるセット商品では単価を出さない (取り違え防止)
        p = dict(PRODUCT, name="お試し3点セット 化粧水 保湿クリーム",
                 caption="化粧水20ml、クリーム10g")
        joined = "".join(text for _kind, text in fact_lines(p, peers_for(p)))
        self.assertNotIn("あたり約", joined)

    def test_unit_price_multiplier_capacity_in_name(self):
        # 「1ml×28包」は合計28mlとして単価を出す (3960/28=約141円/ml)。
        p = dict(PRODUCT, name="生ビタミンC 美白美容液 1ml×28包 医薬部外品",
                 price=3960)
        joined = "".join(text for _kind, text in fact_lines(p, peers_for(p)))
        self.assertIn("1mlあたり約141円", joined)
        self.assertNotIn("あたり約3,960円", joined)

    def test_unit_price_set_capacity_in_name(self):
        # 各500mlの2点セットは合計1,000ml（5720/1000=約5.7円/ml）。
        p = dict(PRODUCT, name="アロマシャンプー＆トリートメント セット (各500ml)",
                 price=5720)
        joined = "".join(text for _kind, text in fact_lines(p, peers_for(p)))
        self.assertIn("1mlあたり約5.7円", joined)
        self.assertNotIn("あたり約11.4円", joined)
        # 容量とセット個数が隣接する明記も合計にする。
        p = dict(PRODUCT, name="ディブ クレンジングオイル 500ml 2本セット",
                 price=2420)
        joined = "".join(text for _kind, text in fact_lines(p, peers_for(p)))
        self.assertIn("1mlあたり約2.4円", joined)

    def test_unit_price_ambiguous_capacities_in_name(self):
        # 「30mL 50ml セット」は判別できないため単価を出さない
        # (30mlで計算すると約315円/mlと誤る)。
        p = dict(PRODUCT, name="キールズ 透明美白美容液 30mL 50ml セット",
                 price=9460)
        joined = "".join(text for _kind, text in fact_lines(p, peers_for(p)))
        self.assertNotIn("あたり約", joined)

    def test_chat_templates_have_no_personal_use(self):
        for template in generate_posts.CHAT_TEMPLATES:
            for phrase in PERSONAL_USE_PHRASES:
                self.assertNotIn(phrase, template)


class ReplyTextTest(unittest.TestCase):
    def test_reply_is_single_mitekosu_link_without_date_query(self):
        text = build_reply_text(PRODUCT, "https://mitekosu.com")
        urls = re.findall(r"https?://\S+", text)
        self.assertEqual(urls, ["https://mitekosu.com/product-rakuten-attenir-10000252"])
        self.assertNotIn("?x=", text)
        self.assertNotIn("rakuten.co.jp", text)


if __name__ == "__main__":
    unittest.main()
