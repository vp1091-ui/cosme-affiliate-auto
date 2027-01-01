"""みてコス編集プロンプトによる記事生成、保存、検証、HTML変換。"""
import datetime
import difflib
import hashlib
import html
import json
import pathlib
import re
import statistics
import traceback

import requests

from content import clean_product_name, parse_product_capacity

BASE = pathlib.Path(__file__).resolve().parents[1]
ARTICLE_CACHE = BASE / "data" / "daily_articles.json"
NG_WORDS = ["治る", "治り", "治す", "消える", "消え", "確実に効く", "効果絶大", "痩せる", "痩せ", "若返る", "誰でも合う"]
# 制作側の事情を表す言葉。読者向け本文に出たら不合格にして再生成させる。
META_WORDS = ["入力データ", "入力情報", "提供された入力", "提供された情報",
              "提供されたデータ", "入力されていない", "入力内", "入力には",
              "入力からは", "レビュー本文が含まれていない", "省略します"]
REQUIRED_HEADINGS = ["の概要と主な特徴", "成分・仕様から確認できること", "と比べてどう違う？",
                     "口コミ数値から読めること・読めないこと", "買いか？様子見か？",
                     "まとめ：購入前のチェックポイント"]


def _num(value, default=0):
    try:
        return float(str(value).replace(",", ""))
    except Exception:
        return default


def display_name(product, limit=60):
    return clean_product_name(product.get("name", ""), limit)


def parse_capacity(product):
    """商品名と説明文から容量を取る。セットは合計容量にする。"""
    return parse_product_capacity(product.get("name", ""),
                                  product.get("caption", ""))


def unit_price(product):
    capacity, unit = parse_capacity(product)
    price = _num(product.get("price"))
    if not capacity or not price:
        return None, unit
    return price / capacity, unit


def clean_caption(caption, limit=1800):
    text = html.unescape(str(caption or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"ポイント(?:最大)?\s*\d+\s*倍|P\d+\s*倍|\d+\s*%\s*OFF|クーポン|セール|SALE",
                  " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def product_input(product, today):
    capacity, unit = parse_capacity(product)
    unit_value, _ = unit_price(product)
    postage_flag = str(product.get("postage_flag", "")).strip()
    postage = "送料無料" if postage_flag in {"0", "0.0"} else (
        "送料別" if postage_flag in {"1", "1.0"} else "送料の記載なし")
    return {
        "id": product.get("id"),
        "name": display_name(product, 90),
        # 見出し・本文用。楽天の販売用タイトル全文を見出しに入れないための短縮表示名。
        "short_name": display_name(product, 30).rstrip("…"),
        "category": product.get("keyword") or "コスメ",
        "price": int(_num(product.get("price"))),
        "price_checked_at": today.isoformat(),
        "capacity": capacity,
        "capacity_unit": unit,
        "unit_price": round(unit_value, 1) if unit_value else None,
        "review_average": _num(product.get("review_avg")),
        "review_count": int(_num(product.get("review_count"))),
        "shop": product.get("shop", ""),
        "postage": postage,
        "shop_description": clean_caption(product.get("caption", "")),
    }


def select_comparison(product, category_items):
    """同カテゴリで、容量単位と価格帯が近く、レビュー材料が多い商品を選ぶ。"""
    _, target_unit = parse_capacity(product)
    target_price = _num(product.get("price")) or 1
    candidates = []
    for item in category_items:
        if item.get("id") == product.get("id"):
            continue
        _, unit = parse_capacity(item)
        price = _num(item.get("price"))
        if not price:
            continue
        same_unit = bool(target_unit and unit == target_unit)
        price_ratio = abs(price - target_price) / target_price
        score = (0 if same_unit else 2) + price_ratio
        score -= min(int(_num(item.get("review_count"))), 2000) / 10000
        candidates.append((score, item))
    return min(candidates, key=lambda pair: pair[0])[1] if candidates else None


def build_input(product, all_products, today):
    category = product.get("keyword") or "コスメ"
    items = list(all_products.get(category, []))
    prices = sorted(int(_num(item.get("price"))) for item in items if _num(item.get("price")) > 0)
    ratings = [_num(item.get("review_avg")) for item in items if _num(item.get("review_avg")) > 0]
    comparison = select_comparison(product, items)
    return {
        "product": product_input(product, today),
        "comparison": product_input(comparison, today) if comparison else None,
        "category_stats": {
            "count": len(items),
            "median_price": int(statistics.median(prices)) if prices else None,
            "average_rating": round(statistics.mean(ratings), 2) if ratings else None,
        },
    }


def load_prompt(config):
    editorial = config.get("editorial", {}) or {}
    path = BASE / editorial.get("prompt_path", "prompts/editorial.md")
    return path.read_text(encoding="utf-8")


def build_prompt(config, article_input):
    return (
        load_prompt(config)
        + "\n\n## 今回の入力\n\n```json\n"
        + json.dumps(article_input, ensure_ascii=False, indent=2)
        + "\n```\n\nMarkdown本文だけを出力してください。コードフェンスで囲まないでください。"
        + "\n見出しと本文の商品名は product.short_name / comparison.short_name を使ってください。"
        + "name の販売用タイトル全文をそのまま書かないでください。"
        + "\n比較商品がある場合は、入力の comparison.short_name を本文中に最低1回書いてください。"
        + "\nproduct.unit_price と comparison.unit_price が両方あり容量単位も同じ場合は、"
        + "比較セクションで容量あたり価格を両商品とも数値で示してください"
        + "（例:「1mlあたり約50.7円と79.2円」）。unit_price が null の商品については"
        + "単価の数値を作らず、価格と容量の比較にとどめてください。"
        + "\n数値は入力にあるものだけを使い、入力にない数値を書かないでください。"
        + "\n商品名は入力の表記を一字も変えずに書いてください"
        + "（漢字の置き換えや誤変換をしないこと）。"
    )


def _numbers_in(value):
    found = set()
    if isinstance(value, dict):
        for item in value.values():
            found |= _numbers_in(item)
    elif isinstance(value, list):
        for item in value:
            found |= _numbers_in(item)
    elif isinstance(value, (int, float)):
        found.add(float(value))
    elif isinstance(value, str):
        for match in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", value):
            found.add(float(match.replace(",", "")))
    return found


def validate_article(markdown, article_input):
    """公開してよい記事か検証し、問題の一覧を返す。空なら合格。"""
    text = str(markdown or "").strip()
    problems = []
    if not 1000 <= len(text) <= 2600:
        problems.append(f"文字数が範囲外: {len(text)}")
    for heading in REQUIRED_HEADINGS:
        if heading not in text:
            problems.append(f"必須見出し不足: {heading}")
    if "<!-- product-table -->" not in text:
        problems.append("商品表プレースホルダ不足")
    for word in NG_WORDS:
        if word in text:
            problems.append(f"NG表現: {word}")
    for word in META_WORDS:
        if word in text:
            problems.append(f"制作メタ表現: {word}（読者向けに言い換えること）")
    if re.search(r"(私|僕|筆者|編集部員).{0,12}(使って|塗って|試して|実感)", text):
        problems.append("一人称の使用体験")
    sentences = [s.strip() for s in re.split(r"[。！？\n]", text) if len(s.strip()) >= 18]
    duplicates = {s for s in sentences if sentences.count(s) > 1}
    if duplicates:
        problems.append("同じ文の重複")
    comparison = article_input.get("comparison")
    if comparison:
        # 「比較対象の日は、内容量や…」のように比較対象名が1文字に
        # 切り取られた壊れた文を弾く（比較商品名の先頭文字+は、の形）。
        short = str(comparison.get("short_name") or "")
        first_token = re.split(r"\s+", short)[0] if short else ""
        if len(first_token) >= 3 and re.search(
                r"比較対象の" + re.escape(first_token[0]) + r"は", text):
            problems.append("壊れた文: 比較対象名が切り取られている"
                            "（比較対象の〜は、の形で書かないこと）")
        # 見出しの商品名が入力と一字違いの誤変換（透明美白→透明美保等）。
        name_tokens = set()
        for item in (article_input.get("product"), comparison):
            name_tokens |= {t for t in re.findall(
                r"[一-龥ァ-ヶー]{4,}", str((item or {}).get("short_name") or ""))}
        for line in text.splitlines():
            if not line.startswith("#"):
                continue
            for cand in re.findall(r"[一-龥ァ-ヶー]{4,}", line):
                if cand in name_tokens:
                    continue
                for token in name_tokens:
                    if cand in token or token in cand:
                        continue
                    if difflib.SequenceMatcher(None, cand, token).ratio() >= 0.75:
                        problems.append(
                            f"見出しの商品名の誤変換の疑い: {cand}（入力は{token}）")
                        break
    if comparison and comparison.get("short_name") not in text \
            and comparison.get("name") not in text:
        # 長い商品名は略して書かれることが多い。特徴的な中核語があれば合格とする。
        core = re.split(r"[\s【】\[\]（）()｜|/・…]+",
                        str(comparison.get("short_name") or comparison.get("name") or ""))
        core = [c for c in core if len(c) >= 4]
        if not any(c in text for c in core):
            problems.append("比較商品名が本文にない")
    product = article_input.get("product") or {}
    if comparison and product.get("unit_price") and comparison.get("unit_price") \
            and product.get("capacity_unit") \
            and product.get("capacity_unit") == comparison.get("capacity_unit"):
        # 容量あたり単価は「やや低い」等の定性表現で済ませず、両商品とも数値で示す。
        def _unit_variants(value):
            return {"{:g}".format(value), "{:g}".format(round(value, 1)),
                    "{:,}".format(round(value)), str(round(value))}
        if not any(v in text for v in _unit_variants(product["unit_price"])) \
                or not any(v in text for v in _unit_variants(comparison["unit_price"])):
            problems.append("容量あたり単価の数値提示がない"
                            "（両商品のunit_priceを数値で示すこと）")
    allowed = _numbers_in(article_input) | {1.0, 2.0, 3.0}
    # 丸めた容量あたり価格とカテゴリ平均を許容する。
    allowed |= {round(value, 1) for value in list(allowed)}
    allowed |= {round(value) for value in list(allowed)}
    for match in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text):
        value = float(match.replace(",", ""))
        if value not in allowed and not any(abs(value - known) < 0.051 for known in allowed):
            problems.append(f"入力にない数値: {match}")
            break
    return problems


def _inline(text):
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)


def markdown_to_html(markdown, product_table_html=""):
    """編集記事で使う範囲だけを安全にHTML化する。"""
    lines = str(markdown or "").strip().splitlines()
    out, paragraph, list_items, list_tag = [], [], [], None

    def flush_paragraph():
        if paragraph:
            out.append("<p>" + _inline("".join(paragraph)) + "</p>")
            paragraph.clear()

    def flush_list():
        nonlocal list_tag
        if list_items:
            out.append(f"<{list_tag}>" + "".join(f"<li>{_inline(item)}</li>" for item in list_items) + f"</{list_tag}>")
            list_items.clear()
            list_tag = None

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_paragraph(); flush_list(); continue
        if line == "<!-- product-table -->":
            flush_paragraph(); flush_list(); out.append(product_table_html); continue
        if line.startswith("## "):
            flush_paragraph(); flush_list()
            out.append(f'<h2 class="sec">{_inline(line[3:])}</h2>'); continue
        if line.startswith("### "):
            flush_paragraph(); flush_list()
            out.append(f"<h3>{_inline(line[4:])}</h3>"); continue
        # ## を付け忘れた見出し行も見出しとして描画する
        if len(line) <= 120 and any(line.endswith(h) or line.startswith(h) for h in REQUIRED_HEADINGS):
            flush_paragraph(); flush_list()
            out.append(f'<h2 class="sec">{_inline(line)}</h2>'); continue
        bullet = re.match(r"^[*\-]\s+(.+)", line)
        ordered = re.match(r"^\d+[.)]\s+(.+)", line)
        if bullet or ordered:
            flush_paragraph()
            tag = "ul" if bullet else "ol"
            if list_tag and list_tag != tag:
                flush_list()
            list_tag = tag
            list_items.append((bullet or ordered).group(1)); continue
        flush_list()
        paragraph.append(line)
    flush_paragraph(); flush_list()
    return "\n".join(out)


def product_table(product, today):
    data = product_input(product, today)
    capacity = f"{data['capacity']:g}{data['capacity_unit']}" if data["capacity"] else "販売ページで確認"
    rows = [
        ("カテゴリ", data["category"]),
        ("容量・内容量", capacity),
        ("参考価格", f"{data['price']:,}円（{today.isoformat()}時点）" if data["price"] else "販売ページで確認"),
        ("レビュー", f"★{data['review_average']}／{data['review_count']:,}件"),
        ("販売店・送料", f"{data['shop']}／{data['postage']}"),
    ]
    body = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>" for k, v in rows)
    return f'<table class="top3"><tbody>{body}</tbody></table>'


def _load_cache_store():
    if not ARTICLE_CACHE.exists():
        return {}
    try:
        data = json.loads(ARTICLE_CACHE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_cached(product, config, today):
    entry = _load_cache_store().get(str(product.get("id"))) or {}
    markdown = entry.get("markdown", "") if isinstance(entry, dict) else ""
    meta = entry.get("meta", {}) if isinstance(entry, dict) else {}
    if not markdown:
        return "", meta
    if any(word in markdown for word in META_WORDS):
        # 制作メタ表現を含む旧キャッシュは使わず、再生成（不可なら定型）へ回す。
        return "", meta
    editorial = config.get("editorial", {}) or {}
    if meta.get("prompt_version") != editorial.get("prompt_version", "2026-12-23"):
        return "", meta
    old_price = _num(meta.get("price"))
    new_price = _num(product.get("price"))
    ratio = float(editorial.get("regenerate_price_diff_ratio", 0.10))
    if old_price and new_price and abs(new_price - old_price) / old_price > ratio:
        return "", meta
    return markdown, meta


def save_cached(product, config, today, markdown, article_input):
    editorial = config.get("editorial", {}) or {}
    meta = {
        "product_id": product.get("id"),
        "prompt_version": editorial.get("prompt_version", "2026-12-23"),
        "generated_at": today.isoformat(),
        "price": int(_num(product.get("price"))),
        "review_average": _num(product.get("review_avg")),
        "review_count": int(_num(product.get("review_count"))),
        "comparison_id": (article_input.get("comparison") or {}).get("id"),
        "input_hash": hashlib.sha256(
            json.dumps(article_input, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }
    store = _load_cache_store()
    # 旧形式（日付キーでHTML断片）が残っていても、商品IDキーへ移行する。
    store = {k: v for k, v in store.items() if isinstance(v, dict) and "markdown" in v}
    store[str(product.get("id"))] = {"markdown": markdown.strip(), "meta": meta}
    ARTICLE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    ARTICLE_CACHE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def call_gemini(prompt, api_key, model, temperature=0.4):
    if not api_key:
        return ""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 3000},
    }
    try:
        response = requests.post(url, params={"key": api_key}, json=payload, timeout=90)
        if response.status_code != 200:
            print(f"[editorial] Gemini HTTP {response.status_code}")
            return ""
        data = response.json()
        return "".join(
            part.get("text", "")
            for candidate in data.get("candidates", [])
            for part in candidate.get("content", {}).get("parts", [])
        ).strip()
    except Exception as exc:
        print(f"[editorial] Gemini呼び出し失敗: {type(exc).__name__}")
        return ""


def get_editorial_html(product, all_products, config, api_key, model, today,
                       allow_api=True, call_fn=None):
    """キャッシュ優先で編集記事HTMLを返す。失敗時は空文字でフォールバックさせる。"""
    try:
        return _get_editorial_html(product, all_products, config, api_key, model, today,
                                   allow_api=allow_api, call_fn=call_fn)
    except Exception:
        print("[editorial] 生成失敗、定型記事へフォールバック", flush=True)
        traceback.print_exc()
        return "", False


def _get_editorial_html(product, all_products, config, api_key, model, today,
                        allow_api=True, call_fn=None):
    editorial = config.get("editorial", {}) or {}
    if not editorial.get("enabled", True):
        return "", False
    markdown, _ = load_cached(product, config, today)
    used_api = False
    if not markdown:
        if not allow_api or not api_key:
            return "", False
        article_input = build_input(product, all_products, today)
        prompt = build_prompt(config, article_input)
        caller = call_fn or (lambda text: call_gemini(
            text, api_key, model, float(editorial.get("temperature", 0.4))))
        markdown = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", caller(prompt).strip(), flags=re.I)
        problems = validate_article(markdown, article_input)
        if problems:
            print(f"[editorial] 検証NG {product.get('id')}: {'; '.join(problems)} / 1回だけ再生成", flush=True)
            retry_prompt = (prompt + "\n\n前回の出力は次の理由で不合格でした: "
                            + "; ".join(problems)
                            + "\nこれらをすべて直して、Markdown本文だけを最初から出力し直してください。")
            markdown = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", caller(retry_prompt).strip(), flags=re.I)
            problems = validate_article(markdown, article_input)
        if problems:
            print(f"[editorial] 検証NG {product.get('id')}: {'; '.join(problems)}")
            return "", False
        save_cached(product, config, today, markdown, article_input)
        used_api = True
    return markdown_to_html(markdown, product_table(product, today)), used_api


def cached_editorial_html(product, config, today):
    try:
        return _cached_editorial_html(product, config, today)
    except Exception:
        print("[editorial] キャッシュ表示失敗", flush=True)
        traceback.print_exc()
        return ""


def _cached_editorial_html(product, config, today):
    markdown, _ = load_cached(product, config, today)
    if not markdown:
        return ""
    return markdown_to_html(markdown, product_table(product, today))
