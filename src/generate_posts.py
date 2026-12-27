"""SEO記事ひな形 + SNS投稿文を自動生成。薬機法NGワードを除去。

アフィリ投稿: 全商品を候補にし、カテゴリをローテーション + 直近投稿の除外で
「毎日同じ商品ばかり」を解消。本投稿は「向いてる人・向いてない人」型で、
カテゴリ・タイプ・価格帯・レビュー件数など実データから具体的に書く
(データにない特性・効果・数字は作らない)。文型は複数用意してローテーションし、
同型の繰り返しにしない。実際に使っている前提の言い回し (個人使用を装う表現)
は使わない。
日常つぶやき: アフィリリンク/PR表記なしの普通の投稿を1日2件追加。
"""
import json, re, os, random, pathlib, datetime, statistics, unicodedata
from datetime import timedelta
import yaml

from content import clean_product_name

JST = datetime.timezone(datetime.timedelta(hours=9))

def today():
    return datetime.datetime.now(JST).date()

BASE = pathlib.Path(__file__).resolve().parents[1]
CFG = yaml.safe_load(open(BASE / "config.yaml", encoding="utf-8"))
DATA = BASE / "data"
QUEUE = DATA / "sns_queue"
QUEUE.mkdir(exist_ok=True)

NG = ["治る", "治す", "シミが消える", "シワが消える", "痩せる", "美白になる", "アトピーが治る", "効果絶大", "100%"]

# SNS投稿から除外する商品キーワード (keyword / name の両方をチェック)
EXCLUDE_SNS_KEYWORDS = ["シャンプー"]


def is_excluded_product(p):
    text = f"{p.get('keyword', '')} {p.get('name', '')}"
    return any(w in text for w in EXCLUDE_SNS_KEYWORDS)


def normalize_name(s):
    """商品名の表記ゆれを消して比較用のキーにする。"""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[^\w\u3040-\u30ff\u4e00-\u9fff]", "", s)
    return s.lower()


def posted_name_key(p):
    """sns/*.md に書かれる short_name と同じ形をキーにする。"""
    return normalize_name(short_name(p.get("name", ""), 48))

def clean(s: str) -> str:
    for w in NG:
        s = s.replace(w, "うるおいケア")
    return s

def _num(v, default=0):
    try:
        return v if isinstance(v, (int, float)) else default
    except Exception:
        return default


def short_name(s: str, limit: int = 48) -> str:
    # 共通クリーナーで販促ノイズを除去してから短縮 (サイトと同じ表記に統一)
    return clean_product_name(clean(s), limit)

ARTICLE_TPL = """# {kw} 比較 {ym}【毎朝更新】

PR: 本記事はアフィリエイト広告を利用しています。

## 結論: レビュー件数上位3選
{top3}

## 選び方 (3ポイント)
1. 肌質と成分表示を確認 (敏感肌はパッチテスト推奨)
2. レビューは件数 + 低評価理由の両方を見る
3. 容量あたり価格で比較する

## 比較表
{table}

## 注意点
- 化粧品の効果には個人差があります。断定的な効果はうたえません。
- 価格・在庫はリンク先で最新を確認してください。
"""

# ===== 日常つぶやき (アフィリなし・PRなしの普通の投稿) =====
# 実際に使っている前提の言い回しは使わない。選び方・比較・レビューの読み方など、
# 編集側の視点で書ける話題に絞る。{cat} はその日の投稿カテゴリから自動で入る。
CHAT_TEMPLATES = [
    """{cat}を選ぶとき、レビュー件数と平均評価、どっちを先に見ますか？
件数が多いと低評価の理由まで読めるのがいいところ。
私は「件数→低評価→価格」の順で見ることが多いです。""",
    """同じ{cat}でも、容量あたりの価格で比べると順位が入れ替わることがあります。
本体価格だけ見て「安い」と思ったら、内容量が半分だった、みたいな。
単価表示って地味に大事。""",
    """レビューの平均★4.5と★4.8、数字の差は小さく見えても中身はだいぶ違ったりします。
低評価が「香りが苦手」なのか「肌に合わなかった」なのかで意味が変わる。
みなさんは低評価、読みますか？""",
    """プチプラとデパコス、価格差の理由は成分だけじゃないんだろうなと、比較表を作るたびに思います。
容器、香り、ブランド。どこにお金を払うかは人それぞれ。
みなさんの「ここは譲れない」はどこですか？""",
    """{cat}のレビューを読んでいて面白いのは、評価が割れるポイント。
ベタつきが「しっとり派」と「重い派」で真逆になったり。
自分の好みがどっち寄りか分かると、選びやすくなります。""",
    """成分表示の先頭に何が来ているか、意外と見落としがち。
{cat}でも、水やミネラルオイルが主成分のものと、有効成分が前に来るものでは性格が違います。
買う前に一度チェックしてみてください。""",
    """「敏感肌用」と書いてあっても、合うかどうかは結局人によります。
だからこそレビュー件数が多い商品は、合わなかった人の声も拾えるのが強み。
みなさんはパッチテスト、しますか？""",
    """価格が同じくらいの{cat}が2つあったら、決め手は何ですか？
レビュー件数、容量、送料、ショップの信頼感。
比較表を眺めていると、最後は小さな差で決まることが多いです。""",
    """送料無料かどうかで、実質価格がだいぶ変わることがあります。
本体が安くても送料別だと逆転することも。
みてコスの比較では、そのあたりも含めて見ています。""",
    """季節が変わると、{cat}に求めるものも変わりますね。
夏は軽さ、冬は保湿力。レビューも季節で評価が動くことがあります。
今の時期、みなさんの重視ポイントは？""",
    """「リピート購入」というレビューが多い商品は、やっぱり強い。
一度買って終わりじゃなく、次も選ばれている証拠なので。
レビュー本文で「リピ」の文字を探すのも一つの読み方です。""",
    """容量の表記、gとmlが混ざっているカテゴリは比較が難しい。
{cat}も、単価を出すときは単位が同じもの同士で比べるようにしています。
無理に比べないのも大事。""",
    """新商品のレビューがまだ少ない時期は、判断材料が少なくて悩みます。
逆に定番品はレビューが何万件もあって、良し悪しが見えやすい。
みなさんは新商品派？定番派？""",
    """{cat}の「大容量」表記、実際に何mlか確認すると通常品と大差ないことも。
数字で比べると、印象と実態のズレに気づけます。""",
    """口コミの平均評価が高くても、件数が10件未満だとまだ様子見かなと思います。
件数が増えるにつれて評価が落ち着いてくる。
みなさんは何件くらいから信用しますか？""",
    """同じブランドでも、ショップによって価格が違うことがあります。
公式ショップか、そうでないかでも安心感は変わりますね。
買う前にショップ名もチェックしてみてください。""",
    """{cat}を選ぶ基準、成分派と口コミ派と価格派がいると思います。
みてコスは口コミ数値と価格を並べる担当。
みなさんはどの派ですか？""",
    """レビューで「思ったより小さい」という声が多い商品は、容量表記をよく見るようにしています。
写真の印象と実際のサイズは別物。
数字は正直です。""",
    """無香料かどうかは、商品名に書いてあることが多いので探しやすいポイント。
香りが苦手な人は、まずそこから絞ると選びやすくなります。""",
    """比較記事を作っていて気づくのは、価格と評価がきれいに比例しないこと。
安くて高評価の定番もあれば、高くて評価が割れるものもある。
だから比べる価値があるんだと思います。""",
]


def category_of(p: dict) -> str:
    """keyword '化粧水 敏感肌' -> '化粧水'"""
    kw = p.get("keyword") or ""
    return kw.split()[0] if kw.split() else "スキンケア"


def recent_posted_names(days: int = 30) -> set:
    """直近N日分の sns/YYYY-MM-DD.md から投稿済み商品名を正規化して返す。

    products.json の id は毎日振り直されるため、IDではなく商品名で重複を防ぐ。
    """
    names = set()
    for d in range(1, days + 1):
        day = (today() - timedelta(days=d)).isoformat()
        md = BASE / "sns" / f"{day}.md"
        if not md.exists():
            continue
        text = md.read_text(encoding="utf-8")
        for raw in re.findall(r"^■\s*対象商品：(.+)$", text, flags=re.M):
            key = normalize_name(raw)
            if key:
                names.add(key)
    return names


def recent_chat_ids(days: int) -> set:
    """直近N日に使った日常つぶやきのテンプレートID。"""
    ids = set()
    for d in range(1, days + 1):
        day = (today() - timedelta(days=d)).isoformat()
        md = BASE / "sns" / f"{day}.md"
        if md.exists():
            m = re.search(r"<!--\s*chat_ids:\s*([\d,\s]*)\s*-->", md.read_text(encoding="utf-8"))
            if m:
                ids |= {int(x) for x in re.findall(r"\d+", m.group(1))}
    return ids


def _round_robin(cands, n, rng, exclude_names, top_ratio):
    """カテゴリをシャッフルして1カテゴリ1件ずつ選ぶ (同じカテゴリが一日に集中しない)。

    exclude_names は正規化済みの商品名セット。上位 top_ratio とそれ以外を
    バランスよく混ぜて、いつも同じ商品だけが選ばれるのを防ぐ。
    """
    by_kw = {}
    for p in cands:
        by_kw.setdefault(p.get("keyword") or "その他", []).append(p)
    for v in by_kw.values():
        v.sort(key=lambda x: -(x.get("review_count", 0) or 0))
    cats = list(by_kw)
    rng.shuffle(cats)
    picks = []
    used_names = set()
    lower_prob = 1.0 - top_ratio
    for _ in range(len(cats) + 3):
        if len(picks) >= n:
            break
        progressed = False
        for kw in cats:
            if len(picks) >= n:
                break
            pool = [p for p in by_kw[kw]
                    if posted_name_key(p) not in exclude_names
                    and posted_name_key(p) not in used_names]
            if not pool:
                continue
            top = max(1, int(len(pool) * top_ratio))
            chosen = (rng.choice(pool[top:]) if len(pool) > top and rng.random() < lower_prob
                      else rng.choice(pool[:top]))
            picks.append(chosen)
            used_names.add(posted_name_key(chosen))
            progressed = True
        if not progressed:
            break
    return picks


def pick_affiliate(products, n, rng, exclude_names, min_reviews, top_ratio):
    """レビュー下限を満たす全商品から、カテゴリ横断でn件選ぶ。"""
    cands = [p for p in products
             if not is_excluded_product(p)
             and (p.get("review_count", 0) or 0) >= min_reviews
             and (p.get("price", 0) or 0) > 0]
    if not cands:
        cands = [p for p in products if not is_excluded_product(p)]
    picks = _round_robin(cands, n, rng, exclude_names, top_ratio)
    if len(picks) < n:
        # 履歴除外で足りない場合は除外なしで補充 (同一日内の重複は避ける)
        used = {posted_name_key(p) for p in picks}
        rest = [p for p in cands if posted_name_key(p) not in used]
        picks += _round_robin(rest, n - len(picks), rng, set(), top_ratio)
    return picks


def _fit_name(name, allowed):
    """文字数が超えそうな時だけ、単語の途中で切らないように短縮。"""
    if len(name) <= allowed:
        return name
    cut = name[:max(1, allowed - 1)]
    sp = max(cut.rfind(" "), cut.rfind("　"))
    if sp >= allowed * 0.6:
        return cut[:sp].rstrip(" 　、。|/｜") + "…"
    return cut.rstrip(" 　、。|/｜") + "…"


def _fmt_unit_price(value):
    """容量あたり価格の表示。100円以上は整数、未満は小数1桁 (末尾.0は落とす)。"""
    if value >= 100:
        return f"{value:,.0f}"
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def _name_unit_price(p):
    """容量が商品名に明記されている場合だけ単価を出す。

    caption 由来の容量はセット内容や詰め替え等の数字を拾うことがあり、
    SNSの短文では誤解を招くため使わない。
    """
    match = re.search(r"(\d+(?:\.\d+)?)\s*(g|ml|mL|グラム)(?![a-zA-Z])",
                      str(p.get("name", "")))
    price = int(_num(p.get("price")))
    if not match or not price:
        return None, ""
    capacity = float(match.group(1))
    if not capacity:
        return None, ""
    unit = "g" if match.group(2) in {"g", "グラム"} else "ml"
    return price / capacity, unit


def fact_lines(p, peers=None):
    """商品固有の数字だけから作る一文の候補 [(種類, 文), ...]。

    データがない数字は作らない。peers は同じカテゴリ (keyword) の商品リストで、
    レビュー件数の順位や単価の中央値との差は peers がある場合だけ出す。
    同じ種類の文は1投稿に1つまで (同じ数字の繰り返しを避ける)。
    """
    cat = category_of(p)
    rc = int(_num(p.get("review_count")))
    avg = float(_num(p.get("review_avg")))
    price = int(_num(p.get("price")))
    up_value, unit = _name_unit_price(p)
    lines = []
    if rc > 0 and avg > 0:
        lines.append(("review", f"{cat}でレビュー{rc:,}件、平均★{avg:.1f}の商品です。"))
        if rc >= 100:
            lines.append(("review",
                          f"レビュー{rc:,}件で平均★{avg:.1f}。低評価の理由まで読める件数です。"))
    elif rc > 0:
        lines.append(("review", f"{cat}でレビュー{rc:,}件の商品です。"))
    if price > 0 and up_value:
        lines.append(("price",
                      f"{price:,}円、1{unit}あたり約{_fmt_unit_price(up_value)}円です。"))
    elif price > 0:
        lines.append(("price", f"価格は{price:,}円です。"))
    if peers and rc > 0:
        same = [q for q in peers if q.get("keyword") == p.get("keyword")]
        if len(same) >= 5:
            rank = 1 + sum(1 for q in same if int(_num(q.get("review_count"))) > rc)
            if rank <= 10:
                lines.append(("rank",
                              f"レビュー件数は{cat}カテゴリ{len(same)}商品中{rank}位です。"))
    if peers and up_value:
        peer_ups = []
        for q in peers:
            if q is p or q.get("keyword") != p.get("keyword"):
                continue
            q_value, q_unit = _name_unit_price(q)
            if q_value and q_unit == unit:
                peer_ups.append(q_value)
        if len(peer_ups) >= 5:
            med = statistics.median(peer_ups)
            if med > 0 and abs(up_value - med) / med >= 0.1:
                side = "安い" if up_value < med else "高い"
                lines.append(("median",
                              f"1{unit}あたり約{_fmt_unit_price(up_value)}円で、"
                              f"{cat}の中央値（約{_fmt_unit_price(med)}円）より{side}価格帯です。"))
    if not lines:
        # 数字の材料がない場合は、数字を作らず比較の観点だけを述べる
        lines.append(("none", f"{cat}の候補を、レビューと価格で比べています。"))
    return lines


# ===== 「向いてる人・向いてない人」型の本投稿 =====
# 向いてる/向いてないは、商品名・説明文に明記されたタイプや属性、
# 価格帯・レビュー件数などの実データからだけ導く。データにない特性や
# 効能は書かない。タイプ一般の性質 (オイルはぬるつきが残りやすい等) は
# カテゴリの選び方として述べる範囲にとどめる。

def _has(text, *words):
    return any(w in text for w in words)


def audience_pairs(p, peers=None):
    """(優先度, 向いてる人, 向いてない人) の候補リスト。

    優先度が高いほど商品固有 (タイプ・属性 > 価格帯・件数 > 汎用)。
    同じ特性でも言い回しを複数用意し、同型の繰り返しを避ける。
    """
    cat = category_of(p)
    name = str(p.get("name", ""))
    caption = str(p.get("caption", ""))
    rc = int(_num(p.get("review_count")))
    avg = float(_num(p.get("review_avg")))
    price = int(_num(p.get("price")))
    pairs = []

    def add(priority, variants):
        for fit, unfit in variants:
            pairs.append((priority, fit, unfit))

    # --- 明記された属性 (商品名中心。説明文は明示フレーズのみ) ---
    if _has(name + caption, "W洗顔不要", "w洗顔不要", "ダブル洗顔不要", "洗顔不要"):
        add(90, [("夜の手順を減らしたい人", "洗顔まできっちりやりたい人"),
                 ("クレンジング後の洗顔が面倒な人", "すすぎ残しが気になる人")])
    if _has(name, "無香料"):
        add(85, [("香りが苦手な人", "香りで気分を切り替えたい人"),
                 ("仕事中や食事前に使いたい人", "いい香りのアイテムが好きな人")])
    if _has(name, "アルコールフリー", "エタノールフリー", "無添加"):
        add(80, [("肌がゆらぎやすい時期の人", "清涼感のある使い心地が好きな人")])
    if _has(name, "敏感肌"):
        add(80, [("肌がゆらぎやすい人", "刺激感のあるアイテムでも平気な人")])
    if _has(name + caption, "石けんで落とせる", "石鹸で落とせる", "せっけんで落とせる",
            "石けんオフ", "石鹸オフ"):
        add(85, [("夜のクレンジングを省きたい人", "汗や水に強いタイプを探してる人")])
    if _has(name + caption, "ウォータープルーフ"):
        add(85, [("汗をかく場面が多い人", "石けんだけで落としたい人")])
    if _has(name, "詰め替え", "つめかえ", "レフィル"):
        add(75, [("リピート前提でコストを抑えたい人", "まず本体から試したい人")])
    if _has(name + caption, "個包装"):
        add(75, [("衛生的に使い切りたい人", "ゴミを減らしたい人"),
                 ("旅行や出張に持っていきたい人", "大容量で長く使いたい人")])
    if _has(name, "セット") and not _has(name, "セット割"):
        add(60, [("一式そろえて始めたい人", "単品だけ欲しい人")])
    if _has(name, "大容量"):
        add(70, [("家に置いて長く使いたい人", "持ち歩き用を探してる人")])
    if _has(name, "ミニ", "お試し", "トライアル"):
        add(70, [("まず試してから決めたい人", "たっぷり長く使いたい人")])

    # --- カテゴリ × タイプ (商品名から判定) ---
    if cat == "クレンジング":
        if _has(name, "オイル"):
            add(88, [("メイクをしっかり落としたい人", "洗い上がりのぬるつきが苦手な人"),
                     ("濃いメイクの日が多い人", "さっぱりした洗い上がりが好きな人")])
        elif _has(name, "ジェル"):
            add(88, [("さっぱりした洗い上がりが好きな人", "濃いメイクを一発で落としたい人")])
        elif _has(name, "バーム"):
            add(88, [("摩擦を減らして落としたい人", "容器から取る手間が面倒な人")])
        elif _has(name, "ミルク", "クリーム"):
            add(88, [("乾燥が気になる人", "しっかりメイクの日が多い人")])
    elif cat == "化粧水":
        if _has(name, "ミスト", "スプレー"):
            add(88, [("手早くうるおいを足したい人", "手でじっくりなじませたい人")])
        elif _has(name, "しっとり", "とろみ", "濃密", "リッチ"):
            add(85, [("乾燥が気になる人", "さっぱりした使い心地が好きな人")])
        elif _has(name, "さっぱり"):
            add(85, [("ベタつきが苦手な人", "冬の乾燥が強い人")])
    elif cat == "美容液":
        if _has(name, "ビタミンC", "ビタミンｃ"):
            add(85, [("ビタミンC系の美容液を探してる人", "刺激が心配で様子見したい人")])
        if _has(name, "セラミド"):
            add(85, [("乾燥とバリアケアを重視する人", "軽い使用感を最優先する人")])
    elif cat == "日焼け止め":
        spf = re.search(r"SPF\s*(\d+)", name) or re.search(r"SPF\s*(\d+)", caption)
        if spf and int(spf.group(1)) >= 50:
            add(88, [("屋外にいる時間が長い人", "日常使いで軽さ最優先の人")])
        elif spf and int(spf.group(1)) <= 35:
            add(88, [("通勤や買い物中心の人", "海やレジャーで使う人")])
        if _has(name, "ティント", "色付き", "トーンアップ"):
            add(82, [("下地も兼ねて時短したい人", "色のつかないタイプがいい人")])
    elif cat == "リップ":
        if _has(name, "リップライナー", "リップペンシル"):
            add(88, [("輪郭をきれいに描きたい人", "さっと塗るだけで済ませたい人")])
        elif _has(name, "ティント", "落ちない"):
            add(88, [("色持ちを重視する人", "唇が荒れやすい人"),
                     ("塗り直しの回数を減らしたい人", "こまめに塗り直すのが苦じゃない人")])
        elif _has(name, "グロス"):
            add(85, [("ツヤ感を足したい人", "マットな仕上がりが好きな人")])
        elif _has(name, "クリーム", "バーム", "保湿"):
            add(85, [("乾燥で皮むけしやすい人", "しっかり発色させたい人")])
        if _has(name, "UV", "SPF"):
            add(80, [("日中に使うリップを探してる人", "夜のケア用を探してる人")])
    elif cat == "ファンデーション":
        if _has(name, "クッション"):
            add(88, [("手早く仕上げたい人", "パフの管理が面倒な人"),
                     ("持ち歩いて直したい人", "衛生面を最優先する人")])
        elif _has(name, "パウダー"):
            add(85, [("さらっと仕上げたい人", "乾燥が気になる人")])
        elif _has(name, "リキッド"):
            add(85, [("仕上がりを細かく調整したい人", "朝に時間をかけたくない人")])
        elif _has(name, "BBクリーム", "CCクリーム"):
            add(85, [("下地とファンデを一本化したい人", "カバー力を最優先する人")])
        if _has(name, "カバー"):
            add(78, [("色ムラを隠したい人", "素肌っぽい仕上がりが好きな人")])
    elif cat == "ハンドクリーム":
        if _has(name, "べたつかない", "ベタつかない", "さらっと"):
            add(85, [("塗った直後に作業したい人", "こってりした保湿感が好きな人")])
        if _has(name, "ミニ", "40g", "30g"):
            add(78, [("ポーチに入れて持ち歩きたい人", "家でたっぷり使いたい人")])

    # --- 価格帯・レビュー件数 (実データ) ---
    if peers and price > 0:
        same_prices = [int(_num(q.get("price"))) for q in peers
                       if q.get("keyword") == p.get("keyword") and int(_num(q.get("price"))) > 0]
        if len(same_prices) >= 5:
            med = statistics.median(same_prices)
            if price <= med * 0.7:
                add(65, [("予算を抑えて試したい人", "容器や香りまでこだわりたい人")])
            elif price >= med * 1.5:
                add(65, [("使用感やブランドにこだわりたい人", "価格重視で選びたい人")])
    if rc >= 10000:
        add(68, [("口コミの母数で判断したい人", "新商品をいち早く試したい人")])
    elif 0 < rc < 100:
        add(62, [("新しいもの好きな人", "口コミが揃ってから買いたい人")])
    if avg >= 4.6 and rc >= 100:
        add(60, [("評価の安定感を重視する人", "低評価の理由まで精査したい人")])

    if not pairs:
        add(10, [("レビューと価格を比べて選びたい人", "店頭で試してから買いたい人")])
    return pairs


def _short_fact(p, rng):
    """投稿末尾に添える実データの数字 (1つだけ)。なければ空文字。"""
    rc = int(_num(p.get("review_count")))
    avg = float(_num(p.get("review_avg")))
    price = int(_num(p.get("price")))
    up_value, unit = _name_unit_price(p)
    options = []
    if rc > 0 and avg > 0:
        options.append(f"レビュー{rc:,}件・平均★{avg:.1f}")
    if price > 0:
        options.append(f"{price:,}円")
    if up_value:
        options.append(f"1{unit}あたり約{_fmt_unit_price(up_value)}円")
    if rc > 0 and price > 0:
        options.append(f"レビュー{rc:,}件・{price:,}円")
    return rng.choice(options) if options else ""


# 文型ローテーション。{fit}/{unfit} は「〜人」、{name} は短縮表示名、
# {fact} は実データの数字、{cat} はカテゴリ。
POST_STYLES = [
    "{fit}向けの{cat}。\n逆に、{unfit}には合わないかも。\n{fact}、{name}。",
    "向いてるのは{fit}。\n向いてないのは{unfit}。\n{name}（{fact}）",
    "{fit}なら候補に入る{cat}。\nただし{unfit}は別のタイプがいいかも。\n{name}、{fact}。",
    "{cat}、{fit}？\nそれとも{unfit}？\n前者なら{name}。{fact}。",
    "{unfit}にはすすめにくいけど、{fit}には刺さる{name}。\n{fact}。",
    "{fit}向けに作られたような{cat}、{name}。\nただし{unfit}は要注意。{fact}。",
    "{fit}は要チェック。\n{unfit}は見送ってよさそう。\n{name}、{fact}。",
]


def build_main_post(p, rng, peers=None, style=None):
    """本投稿: 「向いてる人・向いてない人」+ 短縮表示名 + 実データの数字。

    URLなし・140字以内。文型は POST_STYLES をローテーションし、
    個人使用を前提とする言い回しや捏造した数字・特性は使わない。
    style を渡すと文型を固定できる (同日投稿で型をずらすため)。
    """
    pairs = audience_pairs(p, peers)
    top = max(priority for priority, _f, _u in pairs)
    # 最優先の特性を中心に、近い優先度の候補も混ぜて毎回同じにならないようにする
    pool = [(fit, unfit) for priority, fit, unfit in pairs if priority >= top - 15]
    fit, unfit = rng.choice(pool)
    fact = _short_fact(p, rng)
    # 短縮表示名を使う (長いSEO名をそのまま出さない)。「愛用」等の
    # 個人使用を装う語が商品名に混ざっている場合は落とす
    name = clean(clean_product_name(p.get("name", ""), 28)).replace("愛用", "").strip()
    if style is None:
        style = rng.randrange(len(POST_STYLES))
    template = POST_STYLES[style % len(POST_STYLES)]
    if not fact:
        # 数字の材料がない場合は {fact} を含む区切りごと落とす
        template = template.replace("、{fact}", "").replace("（{fact}）", "") \
                           .replace("{fact}。", "").replace("{fact}、", "")
    tags_pool = CFG["sns"].get("main_hashtags")
    if tags_pool is None:
        tags_pool = CFG["sns"].get("hashtags", [""])
    tag = clean(rng.choice(tags_pool)) if tags_pool else ""
    tags = f"{tag} #PR" if tag else "#PR"
    limit = int(CFG["sns"].get("main_post_limit", 140))

    def render(nm):
        body = template.format(fit=fit, unfit=unfit, name=nm,
                               fact=fact, cat=category_of(p))
        # 短縮名の末尾「…」と文の句読点が重ならないようにする
        body = body.replace("…。", "…").replace("…、", "… ")
        return clean(f"{body}\n{tags}")

    text = render(name)
    while len(text) > limit and len(name) > 12:
        name = _fit_name(name, len(name) - 2)
        text = render(name)
    return text


def build_reply_text(p, site):
    """リプライ: リンクはみてコス記事URL1本のみ (日付クエリなし)。

    config で reply_include_rakuten を true にした場合だけ楽天URLを先に併記する
    (Xは先頭URLのプレビューを採用するため)。
    """
    url = f"{site}/product-{p['id']}"
    if CFG["sns"].get("reply_cache_buster", False):
        url += f"?x={today().strftime('%Y%m%d')}"
    rakuten = p.get("links", {}).get("rakuten") or p.get("url", "")
    lines = []
    if CFG["sns"].get("reply_include_rakuten", False) and rakuten:
        lines += ["▼楽天で直接チェックする", rakuten, ""]
    lines += ["▼口コミまとめ・他商品との比較はこちら（みてコス）", url]
    return "\n".join(lines)


def main():
    f = DATA / "products.json"
    if not f.exists():
        print("[posts] products.json無し"); return
    products = json.loads(f.read_text(encoding="utf-8"))
    ym = today().strftime("%Y年%m月")
    art_dir = BASE / "public" / "articles"
    art_dir.mkdir(parents=True, exist_ok=True)

    # キーワード別に記事生成
    for kw in CFG["keywords"]:
        items = [p for p in products if p.get("keyword") == kw][:8]
        if not items:
            continue
        top3 = "\n".join(f"- {clean_product_name(p['name'], 50)} ★{p.get('review_avg',0)}({p.get('review_count',0)}件) {p.get('price',0):,}円" for p in items[:3])
        table = "\n".join(f"| {clean_product_name(p['name'], 30)} | {p.get('price',0):,}円 | ★{p.get('review_avg',0)} | [楽天]({p['links'].get('rakuten','')}) [Amazon]({p['links'].get('amazon','')}) |" for p in items)
        table = "| 商品 | 価格 | 評価 | リンク |\n|---|---|---|---|\n" + table
        md = ARTICLE_TPL.format(kw=kw, ym=ym, top3=top3, table=table)
        safe = re.sub(r"[\\/:*?\"<>| ]+", "_", kw)[:40]
        (art_dir / f"{safe}.md").write_text(md, encoding="utf-8")

    sns_cfg = CFG.get("sns", {})
    rng = random.Random(today().isoformat())
    n_posts = int(sns_cfg.get("max_posts_per_day", 3))
    n_drafts = int(sns_cfg.get("draft_posts_per_day", 6))
    n_chat = int(sns_cfg.get("chat_posts_per_day", 2))
    history_days = int(sns_cfg.get("affiliate_history_days", 10))
    min_reviews = int(sns_cfg.get("affiliate_min_review_count", 10))
    top_ratio = float(sns_cfg.get("affiliate_top_ratio", 0.6))
    site = os.getenv("SITE_URL", CFG["site"]["url"]).rstrip("/")

    # ---- アフィリ投稿: 直近30日分の商品名を除外し、カテゴリを均等に回す ----
    recent_names = recent_posted_names(30)
    picks_all = pick_affiliate(products, n_drafts, rng, recent_names, min_reviews, top_ratio)
    picks = picks_all[:n_posts]  # 自動投稿キューは先頭 n_posts 件まで
    print(f"[posts] アフィリ候補: 全{len(products)}件 / 直近30日除外{len(recent_names)}名 -> "
          f"下書き{len(picks_all)}件 (自動投稿キュー{len(picks)}件)")

    bundle = [f"# SNS原稿 {today().isoformat()}（コピペ用 アフィリ下書き{len(picks_all)}件＋日常{n_chat}件）", "",
              "アフィリ本投稿の目安: ①8:00 ②12:15 ③20:00（間隔を空け、同じ時間帯・同じ型の連投を避ける）",
              f"※ コピペ用は{len(picks_all)}件の中から選んでください。自動投稿キューは先頭{n_posts}件のみです。",
              "※ 本投稿の直後に【リプライ】を返信してください (リンクはリプライ側のみ・みてコス記事URL1本)",
              "日常つぶやきの目安: ④12:45 ⑤22:30 (PRなし・リンクなしの普通の投稿)", "",
              "## ■ アフィリエイト投稿 (本投稿＝リンクなし / リプライ＝リンクあり)", ""]
    for i, p in enumerate(picks_all, 1):
        # 文型を投稿ごとにずらして、同日・連日の同型連投を避ける
        main_text = build_main_post(p, rng, peers=products, style=i - 1)
        reply_text = build_reply_text(p, site)
        if i <= n_posts:
            # 本投稿は product-*.txt、リプライは zzz_reply-*.txt (自動投稿時に本投稿→リプライの順)
            (QUEUE / f"{today().isoformat()}_product-{p['id']}.txt").write_text(main_text, encoding="utf-8")
            (QUEUE / f"{today().isoformat()}_zzz_reply-{p['id']}.txt").write_text(reply_text, encoding="utf-8")
        name = short_name(p["name"], 48)
        rc = int(_num(p.get("review_count")))
        avg = float(_num(p.get("review_avg")))
        pr = int(_num(p.get("price")))
        memo = f"[{i}/{len(picks_all)}] 【{category_of(p)}】 ★{avg}({rc:,}件) / {pr:,}円"
        bundle += [memo, f"■ 対象商品：{name}", "",
                   "--- 【本投稿】（このままコピーして投稿・URLなし） ---", main_text, "",
                   "--- 【リプライ】（本投稿に返信して投稿・リンクあり） ---", reply_text, "",
                   f"商品ページ: {site}/product-{p['id']}",
                   "────────────────────", ""]

    # ---- 日常つぶやき: 直近使ったテンプレを除外して選ぶ ----
    chat_recent = recent_chat_ids(history_days)
    chat_pool = [i for i in range(len(CHAT_TEMPLATES)) if i not in chat_recent]
    if len(chat_pool) < n_chat:
        chat_pool = list(range(len(CHAT_TEMPLATES)))
    chat_ids = rng.sample(chat_pool, min(len(chat_pool), n_chat))
    chat_source = [p for p in (picks_all or products) if not is_excluded_product(p)]
    if not chat_source:
        chat_source = [p for p in products if not is_excluded_product(p)]
    bundle += ["## ■ 日常つぶやき (アフィリなし・PRなしの普通の投稿)", ""]
    chat_times = ["12:45", "22:30"]
    for i, idx in enumerate(chat_ids, 1):
        text = CHAT_TEMPLATES[idx]
        if "{cat}" in text:
            cat = category_of(rng.choice(chat_source)) if chat_source else "スキンケア"
            text = text.replace("{cat}", cat)
        if rng.random() < float(sns_cfg.get("chat_hashtag_rate", 0.6)):
            tags = sns_cfg.get("chat_hashtags", [])
            if tags:
                text += "\n" + rng.choice(tags)
        text = clean(text)
        # zz_ 接頭辞でアフィリ投稿の後ろに並ぶようにする (自動投稿時の順序維持)
        (QUEUE / f"{today().isoformat()}_zz_chat-{i}.txt").write_text(text, encoding="utf-8")
        when = chat_times[i - 1] if i - 1 < len(chat_times) else "適当な時間"
        bundle += [f"### 日常 {i}/{n_chat}（{when}ごろ）", "", "```", text, "```", ""]

    # 履歴は sns/*.md に埋め込んで GitHub に残す (次回の重複回避に使う)
    bundle += [f"<!-- chat_ids: {','.join(map(str, chat_ids))} -->"]
    sns_dir = BASE / "sns"
    sns_dir.mkdir(exist_ok=True)
    (sns_dir / f"{today().isoformat()}.md").write_text("\n".join(bundle), encoding="utf-8")
    print(f"[posts] 記事 {len(CFG['keywords'])}件 + アフィリ下書き {len(picks_all)}件 "
          f"(キュー{len(picks)}件) + 日常つぶやき {len(chat_ids)}件 生成")

if __name__ == "__main__":
    main()
