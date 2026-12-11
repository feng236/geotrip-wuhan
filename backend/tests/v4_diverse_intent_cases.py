"""Fixed seed corpus with distinct authored situations and balanced scenario combinations."""
import json
import random
from itertools import combinations

SPEC = """budget|别按人均两千，钱还没定|{"budget_provided":false,"budget_amount":null}
budget|不是总共八百，是每个人八百|{"budget_provided":true,"budget_amount":800,"budget_basis":"per_person"}
budget|上次花了三千，这次先不设上限|{"budget_provided":false,"budget_amount":null}
budget|全家拢共就拿一千五出来玩|{"budget_provided":true,"budget_amount":1500,"budget_basis":"total"}
budget|每位最多七百五，不算往返大交通|{"budget_amount":750,"budget_basis":"per_person","budget_provided":true}
budget|预算先写两千……算了先空着|{"budget_provided":false,"budget_amount":null}
budget|预算原本是人均六百，改成总共一千二|{"budget_amount":1200,"budget_basis":"total","budget_provided":true}
budget|不超过两千是朋友那一组，我们这组还没定|{"budget_provided":false,"budget_amount":null}
budget|所有人加在一起，最好控制在九百以内|{"budget_amount":900,"budget_basis":"total","budget_provided":true}
budget|就按每人半千块算吧|{"budget_amount":500,"budget_basis":"per_person","budget_provided":true}
breakfast|第一顿安排午饭，上午别停下来吃东西|{"needs_breakfast":false}
breakfast|我们先在家吃完再出门，行程不用管早餐|{"needs_breakfast":false,"breakfast_self_service":true}
breakfast|别删过早，早上要有一站吃热干面|{"needs_breakfast":true}
breakfast|午餐想吃鱼，最好不要太辣|{"needs_breakfast":null,"breakfast_self_service":null}
breakfast|原来想早餐自理，现在还是给我安排个早点吧|{"needs_breakfast":true}
breakfast|早餐自带，不需要推荐吃早饭的地方|{"needs_breakfast":false,"breakfast_self_service":true}
breakfast|不是不吃早饭，是想留出吃早点的时间|{"needs_breakfast":true}
breakfast|早餐这件事我还没想好，别替我作决定|{"needs_breakfast":null}
breakfast|睡到中午起，醒来直接找午餐|{"needs_breakfast":false}
breakfast|早餐省略，晚餐我也想自己找|{"needs_breakfast":false}
transport|地铁就免了，这次全程网约车|{"transport_mode":"driving"}
transport|虽说能开车，实际只打算公交加地铁|{"transport_mode":"transit"}
transport|所有地点之间靠走，不坐任何车|{"transport_mode":"walking"}
transport|车不开了，改成搭公交|{"transport_mode":"transit"}
transport|想走一走但路上还是都坐地铁|{"transport_mode":"transit"}
transport|交通方式等我们商量完再定|{"transport_mode":null}
transport|上一趟全靠地铁，这次从头到尾自己开车|{"transport_mode":"driving"}
transport|放弃公交，全部徒步串联|{"transport_mode":"walking"}
transport|代步一律出租，景区里随便逛|{"transport_mode":"driving"}
transport|最好搭公共交通，没打算驾车|{"transport_mode":"transit"}
hotel|住处订妥了，别给我推荐酒店|{"needs_hotel":false}
hotel|住宿也一起帮我们找一下|{"needs_hotel":true}
hotel|朋友家能住，不需要再订房|{"needs_hotel":false}
hotel|原来订的房退了，麻烦重新找住宿|{"needs_hotel":true}
hotel|住不住外面还没商量好|{"needs_hotel":null}
hotel|不用操心过夜的地方，我们回家住|{"needs_hotel":false}
hotel|酒店单独结账，不占旅行预算|{"budget_includes_hotel":false}
hotel|安排住宿，房费也要算进行程预算|{"needs_hotel":true,"budget_includes_hotel":true}
hotel|别说不找酒店，我是说别找太吵的酒店|{"needs_hotel":true}
hotel|住宿的事情先搁置，暂时不帮我找|{"needs_hotel":false}
duration|想在武汉待三天，不是两天|{"days":3}
duration|只有一天空档，别排第二天|{"days":1}
duration|之前说五天，改成四天吧|{"days":4}
duration|周六周日一共玩两天|{"days":2}
duration|有整整六天可用|{"days":6}
duration|七天都留给武汉|{"days":7}
duration|玩多久尚未确定|{"days":null}
duration|敲定三天完整游览|{"days":3}
duration|先定个五日游|{"days":5}
duration|压缩到两天，不能再延长|{"days":2}
party|总共我们俩，别按一个人算|{"people":2}
party|我和爸妈三个人一起|{"people":3}
party|算我在内一共六个人|{"people":6}
party|原说四位，有人不来了，现在五位|{"people":5}
party|我自己一个人去|{"people":1}
party|会带老人参加，不知道最终几位|{"people":null}
party|两名成人加三名孩子都参加|{"people":5}
party|朋友四个加上我|{"people":5}
party|十二人一起走，不能拆成两团|{"people":12}
party|不是二十个，最后确认是十个人|{"people":10}
origin|从武昌站出发|{"origin_name":"武昌站"}
origin|住在光谷一带，但不确定从哪里集合|{"origin_name":null}
origin|首日先抵达武汉站，再开始玩|{"origin_name":"武汉站"}
origin|集合地原定汉口站，改到武汉站出发|{"origin_name":"武汉站"}
origin|打算从岳家嘴站开始逛|{"origin_name":"岳家嘴站"}
origin|从粮道街启程，不是从附近民宿出发|{"origin_name":"粮道街"}
origin|别把住在徐东附近当成行程起点|{"origin_name":null}
origin|先到天河机场，然后再开始行程|{"origin_name":"天河机场"}
origin|从洪山广场出发，集合点不在武汉站|{"origin_name":"洪山广场"}
origin|一早在循礼门站集合再动身|{"origin_name":"循礼门站"}
destination|最后回汉口站赶车|{"destination_name":"汉口站"}
destination|最后去武汉站乘火车离开|{"destination_name":"武汉站"}
destination|不必安排统一解散地点|{"destination_name":null}
destination|返程改去天河机场，不去武昌站了|{"destination_name":"天河机场"}
destination|我想去古德寺参观，不是去那里集合散团|{"destination_name":null}
destination|行程结束送到武昌站|{"destination_name":"武昌站"}
destination|我们打算到汉口江滩看看，回程地点先留空|{"destination_name":null}
destination|最后到光谷广场就结束，不再安排下一站|{"destination_name":"光谷广场"}
destination|结束把大家带回楚河汉街|{"destination_name":"楚河汉街"}
destination|高铁改签了，返程终点从武汉站改到汉口站|{"destination_name":"汉口站"}
nearby|只排湖北省博物馆，其他景点不要补|{"recommend_nearby":false}
nearby|以古德寺为中心，顺便看看周边二公里内的景点|{"recommend_nearby":true,"nearby_radius_km":2}
nearby|住在江汉路附近，不是要游览周边|{"recommend_nearby":false}
nearby|除了黄鹤楼本身，再推荐附近景点|{"recommend_nearby":true}
nearby|去晴川阁，附近只找吃饭的地方，不推荐新景点|{"recommend_nearby":false}
nearby|不止昙华林，也想去一公里内的景点|{"recommend_nearby":true,"nearby_radius_km":1}
nearby|只选我们点名的地方，不要自动加点|{"recommend_nearby":false}
nearby|想逛汉口江滩和周围可以玩的地方，不限半径|{"recommend_nearby":true,"nearby_radius_km":null}
nearby|一开始说只逛武汉大学，后来想看看校外附近还有什么|{"recommend_nearby":true}
nearby|以东湖听涛为中心，推荐周围三公里以内的游览点|{"recommend_nearby":true,"nearby_radius_km":3}
date|2027年1月2日开始玩|{"start_date":"2027-01-02"}
date|原定2027年2月15日，起程改成2027年2月17日|{"start_date":"2027-02-17"}
date|不限定哪天开始，日期先空着|{"start_date":null}
date|从2027-03-21那天起算|{"start_date":"2027-03-21"}
date|2027年4月2日放假，但4月4日才开始旅行|{"start_date":"2027-04-04"}
date|2027/05/01开始排|{"start_date":"2027-05-01"}
date|不是2027年6月1日，是同年的6月12日出发|{"start_date":"2027-06-12"}
date|日期别写死，我们还没请假|{"start_date":null}
date|2027年七月八日是首日|{"start_date":"2027-07-08"}
date|预计2027年8月3日开始行程|{"start_date":"2027-08-03"}"""


def diverse_cases():
    authored = []
    for line in SPEC.splitlines():
        group, clause, expected = line.split("|")
        authored.append((group, clause, json.loads(expected)))
    rng = random.Random(90461)
    pools = [[], []]
    for left, right in combinations(range(len(authored)), 2):
        a, b = authored[left], authored[right]
        if a[0] == b[0] or a[2].keys() & b[2].keys():
            continue
        if {a[0], b[0]} == {"hotel", "nearby"}:
            continue
        pools[int(left % 10 >= 8 and right % 10 >= 8)].append((left, right))
    for pool in pools:
        rng.shuffle(pool)
    # Holdout contains authored phrasings absent from development, plus fresh
    # combinations involving them. No numeric or place-name substitution.
    dev = [(i,) for i in range(100) if i % 10 < 8]
    hold = [(i,) for i in range(100) if i % 10 >= 8]
    dev_pool = [p for p in pools[0] if all(i % 10 < 8 for i in p)]
    hold_pool = pools[1] + [p for p in pools[0] if any(i % 10 >= 8 for i in p)]
    combos = dev + dev_pool[:720] + hold + hold_pool[:180]
    joins = ("。另外，", "；还有，", "\n补充一下：", "。再说一个要求，")
    for idx, pair in enumerate(combos, 1):
        phrases = [authored[i] for i in pair]
        if len(pair) > 1 and rng.getrandbits(1):
            phrases.reverse()
        text = joins[idx % len(joins)].join(phrase for _, phrase, _ in phrases)
        yield {"id": f"DIVERSE-{idx:04}", "input": f"帮我规划武汉旅行。{text}。",
               "expected": {k: v for _, _, e in phrases for k, v in e.items()},
               "groups": [group for group, _, _ in phrases],
               "split": "dev" if idx <= 800 else "holdout"}
