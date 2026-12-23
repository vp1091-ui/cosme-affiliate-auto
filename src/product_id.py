"""商品URLに使う固定IDを作る。

並び順ではなく、販売店の商品コードを優先する。取得できない場合だけ
商品名と販売店名のハッシュを使い、日替わりでIDが変わらないようにする。
"""
import hashlib
import re
import urllib.parse


def _slug(value, limit=72):
    s = urllib.parse.unquote(str(value or "")).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) <= limit:
        return s
    digest = hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]
    return s[: limit - 11].rstrip("-") + "-" + digest


def _rakuten_codes_from_url(url):
    """楽天アフィリエイトURLや商品URLから店舗コードと商品コードを取る。"""
    if not url:
        return "", ""
    parsed = urllib.parse.urlparse(str(url))
    candidates = [str(url)]
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("pc", "m", "url", "u"):
        candidates.extend(query.get(key, []))
    for candidate in candidates:
        decoded = urllib.parse.unquote(candidate)
        match = re.search(r"(?:item|m)\.rakuten\.co\.jp/([^/?#]+)/([^/?#]+)", decoded)
        if match:
            return match.group(1), match.group(2)
        match = re.search(r"rakuten\.co\.jp/([^/?#]+)/([^/?#]+)", decoded)
        if match and match.group(1) not in {"search", "category"}:
            return match.group(1), match.group(2)
    return "", ""


def _amazon_asin_from_url(url):
    if not url:
        return ""
    decoded = urllib.parse.unquote(str(url))
    match = re.search(r"amazon\.[^/]+/(?:[^?#]*/)?(?:dp|gp/product)/([A-Z0-9]{10})", decoded, re.I)
    return match.group(1).lower() if match else ""


def stable_product_id(product):
    """商品dictから安定したID文字列を返す。"""
    shop_code = product.get("shop_code") or product.get("shopCode") or ""
    item_code = product.get("item_code") or product.get("itemCode") or ""
    if item_code and ":" in str(item_code):
        shop_code, item_code = str(item_code).split(":", 1)
    if shop_code and item_code:
        return _slug(f"rakuten-{shop_code}-{item_code}")

    links = product.get("links") or {}
    urls = [links.get("rakuten"), product.get("url"), links.get("amazon")]
    for url in urls:
        shop_code, item_code = _rakuten_codes_from_url(url)
        if shop_code and item_code:
            return _slug(f"rakuten-{shop_code}-{item_code}")
    for url in urls:
        asin = _amazon_asin_from_url(url)
        if asin:
            return _slug(f"amazon-{asin}")

    jan = re.sub(r"\D", "", str(product.get("jan") or ""))
    if len(jan) >= 8:
        return _slug(f"jan-{jan}")

    basis = "|".join([
        str(product.get("shop") or ""),
        re.sub(r"\s+", "", str(product.get("name") or "").lower()),
    ])
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]
    return f"item-{digest}"


def assign_stable_ids(products):
    """IDを付与し、衝突と完全重複を処理して返す。"""
    seen = {}
    out = []
    for product in products:
        product_id = stable_product_id(product)
        if product_id in seen:
            # 同じ販売店商品がカテゴリ補充で複製された場合は1件に寄せる。
            continue
        product["id"] = product_id
        seen[product_id] = product
        out.append(product)
    return out
