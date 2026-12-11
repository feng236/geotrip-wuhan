"""Independent challenge set. Authors, wording and combinations differ from the 1,000-case set."""
from collections import defaultdict
from itertools import combinations
import json
import random

SPEC = """money|我只是在问三千够不够，先别把它设成预算|{"budget_provided":false,"budget_amount":null}
money|两个人一起最多花六百，不是每位六百|{"budget_amount":600,"budget_basis":"total","budget_provided":true}
money|住宿费用单列，剩下的行程开销每人限四百五|{"budget_amount":450,"budget_basis":"per_person","budget_includes_hotel":false}
money|朋友打算花五百，我们这组每位上限九百|{"budget_amount":900,"budget_basis":"per_person","budget_provided":true}
money|金额还没确认，看到我发的报价别拿来设上限|{"budget_provided":false,"budget_amount":null}
money|所有人合计一千零八十，房费包含在内|{"budget_amount":1080,"budget_basis":"total","budget_includes_hotel":true}
meal|我说不用推荐早餐店，不是说取消早饭，自带面包|{"needs_breakfast":false,"breakfast_self_service":true}
meal|开门就去排队，中间不吃，午饭是当天第一餐|{"needs_breakfast":false}
meal|原计划不吃早点，现在麻烦给我留一段早餐时间|{"needs_breakfast":true}
meal|早餐品种随便，反正帮我们在早上找个吃的|{"needs_breakfast":true}
meal|请给晚餐留时间，早餐安排尚待沟通|{"needs_breakfast":null}
meal|几顿正餐自己解决，早餐例外，请给我安排一下|{"needs_breakfast":true}
transit|白天虽然要步行参观，景点之间统一打车|{"transport_mode":"driving"}
transit|有车但不想开，希望只靠公交和地铁|{"transport_mode":"transit"}
transit|公共交通的方案先别用，这回全程靠双脚|{"transport_mode":"walking"}
transit|不做全程驾车的方案，换成地铁优先|{"transport_mode":"transit"}
transit|等看天气再决定打车还是走路，交通留空|{"transport_mode":null}
transit|如果朋友说坐地铁别当真，我们最终决定自驾|{"transport_mode":"driving"}
stay|住长辈家，不要把找酒店排进计划|{"needs_hotel":false}
stay|当晚留宿，帮挑个安静的旅馆|{"needs_hotel":true}
stay|第一晚酒店有了，第二晚还没订，第二晚请推荐住宿|{"needs_hotel":true}
stay|把原先找住宿的要求取消，朋友有空房|{"needs_hotel":false}
stay|把总预算看作不含房钱，住宿先不考虑推荐|{"needs_hotel":false,"budget_includes_hotel":false}
stay|我只是提到住在汉阳，还没说让你帮忙找房|{"needs_hotel":null}
return|返程不用送我去火车站，散团地点留空|{"destination_name":null}
return|逛完还要回循礼门站和家人汇合|{"destination_name":"循礼门站"}
return|行程在琴台地铁站结束，之后我自己走|{"destination_name":"琴台地铁站"}
return|汉口站是之前的终点，这次最后去武昌站|{"destination_name":"武昌站"}
return|只想参观武汉长江大桥，那里不是本次解散点|{"destination_name":null}
return|临走去武汉天河机场登机，其他地方不是终点|{"destination_name":"武汉天河机场"}
start|集合点从街道口站换成洪山广场站|{"origin_name":"洪山广场站"}
start|住在江滩一带，但具体哪里出发没定|{"origin_name":null}
start|第一站到汉阳客运站下车再开始游玩|{"origin_name":"汉阳客运站"}
start|从归元寺正门集合出发，不在地铁口集合|{"origin_name":"归元寺正门"}
start|我们在古琴台集合，然后才开始逛|{"origin_name":"古琴台"}
start|我从长沙来武汉玩，武汉市内起点等下再说|{"origin_name":null}
when|2027年9月10日培训结束，次日才开始游玩|{"start_date":"2027-09-11"}
when|2027年10月3日和同月2日里，定较早那天为首日|{"start_date":"2027-10-02"}
when|2027年11月5日的计划作废，新出行日期待定|{"start_date":null}
when|2027年12月6日起玩三天，别把结束日当成起始日|{"start_date":"2027-12-06","days":3}
when|票是2027年1月1日买的，2027年1月8日才去玩|{"start_date":"2027-01-08"}
when|2026年12月31日不出发，隔年元旦启程|{"start_date":"2027-01-01"}
near|去古琴台再逛周围，范围压在一公里以内|{"recommend_nearby":true,"nearby_radius_km":1}
near|只在龟山风景区游览，最多帮我找附近餐厅，不加景点|{"recommend_nearby":false}
near|武汉美术馆之外也看看它边上的景点，离它最多五百米|{"recommend_nearby":true,"nearby_radius_km":0.5}
near|不止去归元寺，能走到的周边也看看，别给我写死距离|{"recommend_nearby":true,"nearby_radius_km":null}
near|汉阳造附近只是吃饭，景点别多加|{"recommend_nearby":false}
near|以万林艺术博物馆为中心，另外选周围两公里内的游览点|{"recommend_nearby":true,"nearby_radius_km":2}
count|原说十位，临时少了两位，所以八人一起|{"people":8}
count|两个家庭共七位，大人孩子都算|{"people":7}
count|三个名额是朋友组的，我们人数还不知道|{"people":null}
count|我跟外婆去，不带另外两个孩子|{"people":2}
count|提前请了五天假，只把其中两天留给武汉行程|{"days":2}
count|我独自玩，不是跟那支八人队一起|{"people":1}"""


def fresh_cases():
    source = [(group, clause, json.loads(expected)) for group, clause, expected in
              (line.split("|") for line in SPEC.splitlines())]
    rng = random.Random(761349)
    pools = defaultdict(list)
    for a, b in combinations(source, 2):
        if a[0] == b[0] or a[2].keys() & b[2].keys():
            continue
        if {a[0], b[0]} in ({"stay", "near"}, {"when", "start"}, {"when", "transit"}):
            continue
        pools[a[0], b[0]].append((a, b))
    for pool in pools.values():
        rng.shuffle(pool)
    pairings = [(item,) for item in source]
    groups = list(pools)
    rng.shuffle(groups)
    while len(pairings) < 500:
        for group in groups:
            if pools[group]:
                pairings.append(pools[group].pop())
            if len(pairings) == 500:
                break
    for i, clauses in enumerate(pairings, 1):
        if rng.getrandbits(1):
            clauses = clauses[::-1]
        joiner = ("。还有，", "；另外，", "\n补充一个要求：", "。对了，")[i % 4]
        text = joiner.join(text for _, text, _ in clauses)
        yield {"id": f"FRESH-{i:03}", "input": f"想请你做一份武汉行程。{text}。",
               "expected": {k: v for _, _, expected in clauses for k, v in expected.items()},
               "groups": [g for g, _, _ in clauses]}
