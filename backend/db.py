from __future__ import annotations

import os
import random
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

DB_PATH = Path(__file__).parent / "bi_data.db"


SCHEMA_CATALOG: List[Dict[str, Any]] = [
    {
        "table": "users",
        "domain": "用户中心",
        "description": "注册用户基础信息表，包含用户城市、注册时间、会员等级、获客渠道",
        "keywords": ["用户", "会员", "注册", "城市", "等级", "留存", "新客", "user", "vip", "tier"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "用户唯一ID"),
            ("username", "TEXT", "用户名"),
            ("city", "TEXT", "所在城市，如 上海/北京/深圳/杭州/成都"),
            ("region", "TEXT", "大区：华东/华南/华北/西南"),
            ("vip_tier", "TEXT", "会员等级：普通/银卡/金卡/黑钻"),
            ("signup_channel", "TEXT", "注册渠道：抖音直播/小红书/搜索广告/自然流量"),
            ("created_at", "TEXT", "注册日期 YYYY-MM-DD"),
        ],
        "foreign_keys": [],
    },
    {
        "table": "merchants",
        "domain": "商家管理",
        "description": "入驻商家与店铺信息表，包含店铺名称、主营类目、评分",
        "keywords": ["商家", "店铺", "评分", "merchant", "shop", "store"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "商家ID"),
            ("name", "TEXT", "店铺名称"),
            ("region", "TEXT", "商家所在大区"),
            ("rating", "REAL", "店铺评分 3.5-5.0"),
            ("joined_at", "TEXT", "入驻日期"),
        ],
        "foreign_keys": [],
    },
    {
        "table": "categories",
        "domain": "商品类目",
        "description": "商品一级类目表（电子产品、家居生活、运动户外、美妆护肤、数码配件）",
        "keywords": ["类目", "品类", "分类", "category", "categories"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "类目ID"),
            ("name", "TEXT", "品类名称：电子产品/家居生活/运动户外/美妆护肤/数码配件"),
            ("target_margin", "REAL", "目标毛利率"),
        ],
        "foreign_keys": [],
    },
    {
        "table": "products",
        "domain": "商品中心",
        "description": "商品 SKU 主数据表，包含商品名称、所属类目ID、商家ID、售价与成本价",
        "keywords": ["商品", "产品", "价格", "成本", "毛利", "sku", "product", "price"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "商品ID"),
            ("name", "TEXT", "商品名称"),
            ("category_id", "INTEGER", "关联 categories.id"),
            ("merchant_id", "INTEGER", "关联 merchants.id"),
            ("price", "REAL", "销售单价（元）"),
            ("cost", "REAL", "采购成本（元）"),
            ("status", "TEXT", "状态：on_sale / off_shelf"),
        ],
        "foreign_keys": ["category_id -> categories.id", "merchant_id -> merchants.id"],
    },
    {
        "table": "orders",
        "domain": "交易订单",
        "description": "核心交易订单主表，记录每笔订单的用户、金额、状态、下单日期、大区与支付渠道",
        "keywords": ["订单", "成交", "GMV", "销售额", "营收", "收入", "下单", "客单价", "月度", "趋势", "order", "revenue", "sales", "gmv"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "订单ID"),
            ("order_no", "TEXT", "订单编号"),
            ("user_id", "INTEGER", "关联 users.id"),
            ("order_date", "TEXT", "下单日期 YYYY-MM-DD"),
            ("order_month", "TEXT", "下单月份 YYYY-MM"),
            ("status", "TEXT", "订单状态：completed/paid/cancelled/refunded"),
            ("total_amount", "REAL", "订单实付总额（元）"),
            ("discount_amount", "REAL", "优惠券/满减金额（元）"),
            ("region", "TEXT", "收货大区：华东/华南/华北/西南"),
            ("channel", "TEXT", "成交渠道：抖音直播/小红书/搜索广告/自然流量"),
        ],
        "foreign_keys": ["user_id -> users.id"],
    },
    {
        "table": "order_items",
        "domain": "交易订单",
        "description": "订单明细表，记录每笔订单购买的具体商品、数量、成交单价和小计金额",
        "keywords": ["明细", "销量", "件数", "品类销售", "商品销量", "热销", "top", "order_items", "quantity", "商品"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "明细ID"),
            ("order_id", "INTEGER", "关联 orders.id"),
            ("product_id", "INTEGER", "关联 products.id"),
            ("quantity", "INTEGER", "购买件数"),
            ("unit_price", "REAL", "成交单价（元）"),
            ("subtotal", "REAL", "明细小计（元）"),
        ],
        "foreign_keys": ["order_id -> orders.id", "product_id -> products.id"],
    },
    {
        "table": "payments",
        "domain": "支付财务",
        "description": "支付流水表，记录订单支付方式（微信/支付宝/银行卡）与手续费",
        "keywords": ["支付", "流水", "微信", "支付宝", "手续费", "payment", "pay"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "支付ID"),
            ("order_id", "INTEGER", "关联 orders.id"),
            ("pay_method", "TEXT", "支付方式：wechat/alipay/card"),
            ("paid_amount", "REAL", "支付金额"),
            ("fee", "REAL", "通道手续费"),
            ("paid_at", "TEXT", "支付时间"),
        ],
        "foreign_keys": ["order_id -> orders.id"],
    },
    {
        "table": "refunds",
        "domain": "售后风控",
        "description": "退款与售后记录表，包含退款金额、退款原因（质量问题/尺码不合/拍错/物流慢）及处理状态",
        "keywords": ["退款", "退货", "售后", "退款率", "原因", "refund", "return"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "退款ID"),
            ("order_id", "INTEGER", "关联 orders.id"),
            ("refund_amount", "REAL", "退款金额（元）"),
            ("reason", "TEXT", "退款原因：质量问题/尺码不合/买错了/物流太慢"),
            ("refund_date", "TEXT", "退款日期 YYYY-MM-DD"),
            ("status", "TEXT", "状态：approved/pending/rejected"),
        ],
        "foreign_keys": ["order_id -> orders.id"],
    },
    {
        "table": "marketing_campaigns",
        "domain": "营销投放",
        "description": "营销活动配置表，记录活动名称、投放渠道、预算及起止时间",
        "keywords": ["活动", "营销", "促销", "大促", "预算", "campaign", "marketing"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "活动ID"),
            ("name", "TEXT", "活动名称"),
            ("channel", "TEXT", "主投渠道"),
            ("budget", "REAL", "活动总预算（元）"),
            ("start_date", "TEXT", "开始日期"),
            ("end_date", "TEXT", "结束日期"),
        ],
        "foreign_keys": [],
    },
    {
        "table": "ad_spend",
        "domain": "营销投放",
        "description": "分渠道每日广告投放消耗与曝光点击转化表，用于计算 ROI 和 CAC",
        "keywords": ["广告", "投放", "ROI", "消耗", "曝光", "点击", "转化", "获客成本", "ad", "spend", "roi", "cac"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "记录ID"),
            ("campaign_id", "INTEGER", "关联 marketing_campaigns.id"),
            ("spend_date", "TEXT", "投放日期 YYYY-MM-DD"),
            ("spend_month", "TEXT", "投放月份 YYYY-MM"),
            ("channel", "TEXT", "渠道：抖音直播/小红书/搜索广告"),
            ("spend_amount", "REAL", "广告花费（元）"),
            ("impressions", "INTEGER", "曝光次数"),
            ("clicks", "INTEGER", "点击次数"),
            ("conversions", "INTEGER", "转化订单数"),
        ],
        "foreign_keys": ["campaign_id -> marketing_campaigns.id"],
    },
    {
        "table": "user_events",
        "domain": "流量行为",
        "description": "用户行为埋点日志表（浏览、加购、结算、下单），用于漏斗分析",
        "keywords": ["埋点", "漏斗", "浏览", "加购", "PV", "UV", "行为", "转化率", "event", "funnel"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "事件ID"),
            ("user_id", "INTEGER", "关联 users.id"),
            ("event_type", "TEXT", "事件类型：page_view/add_to_cart/checkout/purchase"),
            ("event_date", "TEXT", "日期 YYYY-MM-DD"),
            ("device", "TEXT", "设备：iOS/Android/Web"),
        ],
        "foreign_keys": ["user_id -> users.id"],
    },
    {
        "table": "support_tickets",
        "domain": "客服运营",
        "description": "客服工单表，记录用户咨询类型、响应时长与满意度评分",
        "keywords": ["客服", "工单", "满意度", "响应", "投诉", "ticket", "support"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "工单ID"),
            ("user_id", "INTEGER", "关联 users.id"),
            ("topic", "TEXT", "问题类型：物流查询/退换货/发票/商品咨询"),
            ("response_minutes", "INTEGER", "首次响应耗时（分钟）"),
            ("csat_score", "INTEGER", "满意度 1-5分"),
            ("created_at", "TEXT", "创建日期"),
        ],
        "foreign_keys": ["user_id -> users.id"],
    },
    {
        "table": "warehouses",
        "domain": "仓储供应链",
        "description": "全国区域仓库信息表",
        "keywords": ["仓库", "仓储", "物流中心", "warehouse"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "仓库ID"),
            ("name", "TEXT", "仓库名称"),
            ("region", "TEXT", "覆盖大区"),
            ("capacity", "INTEGER", "库容上限"),
        ],
        "foreign_keys": [],
    },
    {
        "table": "inventory",
        "domain": "仓储供应链",
        "description": "各仓库商品实时库存水位与安全库存预警表",
        "keywords": ["库存", "缺货", "补货", "安全库存", "周转", "inventory", "stock"],
        "columns": [
            ("id", "INTEGER PRIMARY KEY", "库存记录ID"),
            ("warehouse_id", "INTEGER", "关联 warehouses.id"),
            ("product_id", "INTEGER", "关联 products.id"),
            ("stock_qty", "INTEGER", "当前可用库存"),
            ("safety_stock", "INTEGER", "安全库存阈值"),
            ("updated_at", "TEXT", "更新日期"),
        ],
        "foreign_keys": ["warehouse_id -> warehouses.id", "product_id -> products.id"],
    },
    {
        "table": "daily_kpi_snapshots",
        "domain": "经营看板",
        "description": "每日大盘核心指标汇总快照表（DAU、GMV、订单数、客单价、退款率）",
        "keywords": ["大盘", "日报", "KPI", "DAU", "客单价", "总览", "snapshot", "kpi"],
        "columns": [
            ("snapshot_date", "TEXT PRIMARY KEY", "快照日期 YYYY-MM-DD"),
            ("dau", "INTEGER", "日活跃用户数"),
            ("total_orders", "INTEGER", "当日订单数"),
            ("gmv", "REAL", "当日GMV（元）"),
            ("avg_order_value", "REAL", "当日客单价（元）"),
        ],
        "foreign_keys": [],
    },
]


def init_database(force: bool = False) -> Path:
    """Create and seed the SQLite database with 15 realistic BI tables."""
    if DB_PATH.exists() and not force:
        return DB_PATH

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL,
            city TEXT NOT NULL,
            region TEXT NOT NULL,
            vip_tier TEXT NOT NULL,
            signup_channel TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE merchants (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            region TEXT NOT NULL,
            rating REAL NOT NULL,
            joined_at TEXT NOT NULL
        );

        CREATE TABLE categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            target_margin REAL NOT NULL
        );

        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            merchant_id INTEGER NOT NULL,
            price REAL NOT NULL,
            cost REAL NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id),
            FOREIGN KEY (merchant_id) REFERENCES merchants(id)
        );

        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            order_no TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            order_month TEXT NOT NULL,
            status TEXT NOT NULL,
            total_amount REAL NOT NULL,
            discount_amount REAL NOT NULL,
            region TEXT NOT NULL,
            channel TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE order_items (
            id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            subtotal REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE payments (
            id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            pay_method TEXT NOT NULL,
            paid_amount REAL NOT NULL,
            fee REAL NOT NULL,
            paid_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        );

        CREATE TABLE refunds (
            id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            refund_amount REAL NOT NULL,
            reason TEXT NOT NULL,
            refund_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        );

        CREATE TABLE marketing_campaigns (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            channel TEXT NOT NULL,
            budget REAL NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL
        );

        CREATE TABLE ad_spend (
            id INTEGER PRIMARY KEY,
            campaign_id INTEGER NOT NULL,
            spend_date TEXT NOT NULL,
            spend_month TEXT NOT NULL,
            channel TEXT NOT NULL,
            spend_amount REAL NOT NULL,
            impressions INTEGER NOT NULL,
            clicks INTEGER NOT NULL,
            conversions INTEGER NOT NULL,
            FOREIGN KEY (campaign_id) REFERENCES marketing_campaigns(id)
        );

        CREATE TABLE user_events (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            event_date TEXT NOT NULL,
            device TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE support_tickets (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            topic TEXT NOT NULL,
            response_minutes INTEGER NOT NULL,
            csat_score INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE warehouses (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            region TEXT NOT NULL,
            capacity INTEGER NOT NULL
        );

        CREATE TABLE inventory (
            id INTEGER PRIMARY KEY,
            warehouse_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            stock_qty INTEGER NOT NULL,
            safety_stock INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (warehouse_id) REFERENCES warehouses(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE daily_kpi_snapshots (
            snapshot_date TEXT PRIMARY KEY,
            dau INTEGER NOT NULL,
            total_orders INTEGER NOT NULL,
            gmv REAL NOT NULL,
            avg_order_value REAL NOT NULL
        );
        """
    )

    rng = random.Random(42)

    region_cities = {
        "华东": ["上海", "杭州", "南京", "苏州"],
        "华南": ["深圳", "广州", "厦门"],
        "华北": ["北京", "天津", "青岛"],
        "西南": ["成都", "重庆"],
    }
    regions = list(region_cities.keys())
    channels = ["抖音直播", "小红书", "搜索广告", "自然流量"]
    vip_tiers = ["普通", "普通", "银卡", "金卡", "黑钻"]

    # 1. Users (300)
    users_rows = []
    for uid in range(1, 301):
        reg = rng.choice(regions)
        city = rng.choice(region_cities[reg])
        m = rng.randint(1, 10)
        d = rng.randint(1, 28)
        users_rows.append(
            (
                uid,
                f"user_{uid:04d}",
                city,
                reg,
                rng.choice(vip_tiers),
                rng.choices(channels, weights=[35, 25, 20, 20])[0],
                f"2026-{m:02d}-{d:02d}",
            )
        )
    cur.executemany("INSERT INTO users VALUES (?,?,?,?,?,?,?)", users_rows)

    # 2. Merchants (12)
    merchants_rows = []
    merchant_names = [
        "极客数码旗舰店", "星云生活馆", "山野户外专营", "植萃美颜社",
        "声波科技直营", "暖居设计家", "追风运动屋", "云朵护肤工坊",
        "未来配件实验室", "优品严选店", "森系家居店", "潮流数码港",
    ]
    for mid, mname in enumerate(merchant_names, start=1):
        merchants_rows.append(
            (mid, mname, rng.choice(regions), round(rng.uniform(4.2, 4.98), 2), f"2025-{rng.randint(1,12):02d}-10")
        )
    cur.executemany("INSERT INTO merchants VALUES (?,?,?,?,?)", merchants_rows)

    # 3. Categories (5)
    categories_rows = [
        (1, "电子产品", 0.32),
        (2, "家居生活", 0.45),
        (3, "运动户外", 0.40),
        (4, "美妆护肤", 0.58),
        (5, "数码配件", 0.50),
    ]
    cur.executemany("INSERT INTO categories VALUES (?,?,?)", categories_rows)

    # 4. Products (25)
    product_catalog = [
        ("降噪无线耳机 Pro", 1, 1299, 780),
        ("4K 便携显示器", 1, 1699, 1050),
        ("机械键盘 75%", 1, 599, 310),
        ("智能体脂秤 S2", 1, 249, 120),
        ("高速固态移动硬盘 2TB", 1, 999, 620),
        ("人体工学办公椅", 2, 1499, 820),
        ("智能恒温养生壶", 2, 329, 155),
        ("北欧纯棉四件套", 2, 459, 210),
        ("无叶空气循环扇", 2, 549, 280),
        ("香薰加湿器", 2, 199, 85),
        ("轻量碳板跑鞋", 3, 899, 460),
        ("防风冲锋衣三合一", 3, 799, 390),
        ("自动速开露营帐篷", 3, 649, 330),
        ("防滑瑜伽垫 8mm", 3, 159, 60),
        ("钛合金保温水壶", 3, 219, 95),
        ("玻尿酸修护精华液", 4, 389, 130),
        ("氨基酸温和洁面乳", 4, 129, 42),
        ("防晒隔离霜 SPF50", 4, 179, 58),
        ("夜间修护面霜", 4, 429, 145),
        ("舒缓面膜 10片装", 4, 149, 48),
        ("氮化镓 100W 快充头", 5, 169, 68),
        ("磁吸无线充电宝", 5, 229, 95),
        ("编织 C-to-C 快充线", 5, 49, 14),
        ("铝合金笔记本支架", 5, 139, 52),
        ("防窥钢化膜 2片装", 5, 59, 15),
    ]
    products_rows = []
    for pid, (pname, cid, price, cost) in enumerate(product_catalog, start=1):
        products_rows.append((pid, pname, cid, rng.randint(1, 12), float(price), float(cost), "on_sale"))
    cur.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?)", products_rows)

    # 5 & 6. Orders (1,200) & Order Items across 2026-01 to 2026-11
    # Make Q3-Q4 (especially 06, 08, 11) visibly higher and 抖音直播 / 华东 stronger for compelling charts
    month_weights = {
        1: 75, 2: 65, 3: 85, 4: 90, 5: 105, 6: 145,
        7: 110, 8: 120, 9: 115, 10: 130, 11: 180,
    }
    orders_rows = []
    items_rows = []
    payments_rows = []
    refunds_rows = []

    item_id = 1
    pay_id = 1
    refund_id = 1
    pay_methods = ["wechat", "alipay", "card"]
    refund_reasons = ["质量问题", "尺码不合", "买错了", "物流太慢"]

    order_id = 1
    for month, count in month_weights.items():
        for _ in range(count):
            uid = rng.randint(1, 300)
            user_row = users_rows[uid - 1]
            reg = user_row[3]
            channel = rng.choices(channels, weights=[40, 26, 18, 16])[0]
            day = rng.randint(1, 28)
            odate = f"2026-{month:02d}-{day:02d}"
            omonth = f"2026-{month:02d}"

            status = rng.choices(["completed", "paid", "refunded", "cancelled"], weights=[78, 10, 8, 4])[0]

            # 1-3 items per order
            num_items = rng.choices([1, 2, 3], weights=[65, 25, 10])[0]
            chosen_products = rng.sample(products_rows, k=num_items)
            order_total = 0.0
            for prod in chosen_products:
                qty = rng.choices([1, 2, 3], weights=[78, 17, 5])[0]
                uprice = prod[4]
                sub = round(uprice * qty, 2)
                order_total += sub
                items_rows.append((item_id, order_id, prod[0], qty, uprice, sub))
                item_id += 1

            discount = round(order_total * rng.choice([0.0, 0.05, 0.1, 0.12]), 2)
            net_total = round(max(10.0, order_total - discount), 2)

            orders_rows.append(
                (
                    order_id,
                    f"ORD2026{month:02d}{order_id:05d}",
                    uid,
                    odate,
                    omonth,
                    status,
                    net_total,
                    discount,
                    reg,
                    channel,
                )
            )

            if status != "cancelled":
                pm = rng.choices(pay_methods, weights=[52, 38, 10])[0]
                payments_rows.append(
                    (pay_id, order_id, pm, net_total, round(net_total * 0.006, 2), f"{odate} 14:22:00")
                )
                pay_id += 1

            if status == "refunded":
                reason = rng.choices(refund_reasons, weights=[38, 28, 18, 16])[0]
                refunds_rows.append(
                    (refund_id, order_id, net_total, reason, odate, "approved")
                )
                refund_id += 1

            order_id += 1

    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?)", orders_rows)
    cur.executemany("INSERT INTO order_items VALUES (?,?,?,?,?,?)", items_rows)
    cur.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?)", payments_rows)
    cur.executemany("INSERT INTO refunds VALUES (?,?,?,?,?,?)", refunds_rows)

    # 9. Marketing Campaigns (6)
    campaigns_rows = [
        (1, "新年焕新季", "抖音直播", 120000.0, "2026-01-01", "2026-02-15"),
        (2, "春季种草节", "小红书", 95000.0, "2026-03-01", "2026-04-30"),
        (3, "618 年中狂欢", "抖音直播", 260000.0, "2026-05-20", "2026-06-20"),
        (4, "暑期数码风暴", "搜索广告", 110000.0, "2026-07-01", "2026-08-31"),
        (5, "金秋换季大促", "小红书", 140000.0, "2026-09-01", "2026-10-20"),
        (6, "双11 巅峰盛典", "抖音直播", 380000.0, "2026-10-25", "2026-11-15"),
    ]
    cur.executemany("INSERT INTO marketing_campaigns VALUES (?,?,?,?,?,?)", campaigns_rows)

    # 10. Ad Spend across 11 months x 3 paid channels
    ad_rows = []
    ad_id = 1
    paid_channels = ["抖音直播", "小红书", "搜索广告"]
    for month in range(1, 12):
        for ch in paid_channels:
            for day in (5, 12, 20, 26):
                camp_id = min(6, (month + 1) // 2)
                base_spend = {"抖音直播": 12000, "小红书": 7500, "搜索广告": 5200}[ch]
                if month in (6, 11):
                    base_spend *= 1.8
                spend = round(base_spend * rng.uniform(0.85, 1.25), 2)
                imp = int(spend * rng.uniform(18, 32))
                clicks = int(imp * rng.uniform(0.025, 0.055))
                conv = max(5, int(clicks * rng.uniform(0.03, 0.08)))
                ad_rows.append(
                    (ad_id, camp_id, f"2026-{month:02d}-{day:02d}", f"2026-{month:02d}", ch, spend, imp, clicks, conv)
                )
                ad_id += 1
    cur.executemany("INSERT INTO ad_spend VALUES (?,?,?,?,?,?,?,?,?)", ad_rows)

    # 11. User Events (600)
    event_types = ["page_view", "add_to_cart", "checkout", "purchase"]
    devices = ["iOS", "Android", "Web"]
    event_rows = []
    for eid in range(1, 601):
        et = rng.choices(event_types, weights=[50, 25, 15, 10])[0]
        event_rows.append(
            (eid, rng.randint(1, 300), et, f"2026-{rng.randint(1,11):02d}-{rng.randint(1,28):02d}", rng.choice(devices))
        )
    cur.executemany("INSERT INTO user_events VALUES (?,?,?,?,?)", event_rows)

    # 12. Support Tickets (120)
    topics = ["物流查询", "退换货", "发票", "商品咨询"]
    ticket_rows = []
    for tid in range(1, 121):
        ticket_rows.append(
            (
                tid,
                rng.randint(1, 300),
                rng.choice(topics),
                rng.randint(2, 45),
                rng.choices([5, 4, 3, 2, 1], weights=[50, 30, 12, 5, 3])[0],
                f"2026-{rng.randint(1,11):02d}-{rng.randint(1,28):02d}",
            )
        )
    cur.executemany("INSERT INTO support_tickets VALUES (?,?,?,?,?,?)", ticket_rows)

    # 13 & 14. Warehouses (4) & Inventory (100)
    wh_rows = [
        (1, "上海嘉定主仓", "华东", 50000),
        (2, "深圳坪山南仓", "华南", 40000),
        (3, "北京通州北仓", "华北", 35000),
        (4, "成都青白江西仓", "西南", 25000),
    ]
    cur.executemany("INSERT INTO warehouses VALUES (?,?,?,?)", wh_rows)

    inv_rows = []
    inv_id = 1
    for wid in range(1, 5):
        for pid in range(1, 26):
            safety = rng.randint(30, 80)
            stock = rng.randint(10, 260)
            inv_rows.append((inv_id, wid, pid, stock, safety, "2026-11-30"))
            inv_id += 1
    cur.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?)", inv_rows)

    # 15. Daily KPI Snapshots (aggregate from orders by order_date)
    cur.execute(
        """
        SELECT order_date,
               COUNT(*) AS total_orders,
               ROUND(SUM(total_amount), 2) AS gmv,
               ROUND(AVG(total_amount), 2) AS aov
        FROM orders
        WHERE status != 'cancelled'
        GROUP BY order_date
        ORDER BY order_date
        """
    )
    snap_rows = []
    for odate, cnt, gmv, aov in cur.fetchall():
        dau = cnt * rng.randint(18, 28)
        snap_rows.append((odate, dau, cnt, gmv, aov))
    cur.executemany("INSERT INTO daily_kpi_snapshots VALUES (?,?,?,?,?)", snap_rows)

    conn.commit()
    conn.close()
    return DB_PATH


def get_readonly_connection() -> sqlite3.Connection:
    """Open SQLite in strict read-only URI mode."""
    if not DB_PATH.exists():
        init_database()
    uri = f"file:{DB_PATH.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


if __name__ == "__main__":
    path = init_database(force=True)
    print(f"Database initialized at: {path}")
