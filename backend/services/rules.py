# -*- coding: utf-8 -*-
from __future__ import annotations

RULES = [{'slug': 'packs', 'table': 'packs', 'title': '包册登记', 'hint': '先登记包代号与试档标记，后面的外层嗅探都挂在这个包上。', 'status': '在册'}, {'slug': 'outersniffs', 'table': 'outer_sniffs', 'title': '外层嗅探', 'hint': '外层必须嗅探成功且闭合标记为已闭，未闭包不得抽内层。', 'status': '在册'}, {'slug': 'nestjobs', 'table': 'nest_jobs', 'title': '嵌套展开', 'hint': '展开作业绑定嗅探号，声明深度与内层个数要和试档对得上。', 'status': '在册'}, {'slug': 'depthgates', 'table': 'depth_gates', 'title': '深度闸', 'hint': '允许深度必须大于等于实测深度，嵌套过深不得进入内层核验。', 'status': '在册'}, {'slug': 'inners', 'table': 'inner_objects', 'title': '内层对象核验', 'hint': '内层声明类型不得冒充容器外壳，父引用不得成环。', 'status': '在册'}, {'slug': 'reports', 'table': 'expand_reports', 'title': '展开对抗报告', 'hint': '报告要把嗅探、深度、核验三项写齐，缺一不得标通过。', 'status': '在册'}, {'slug': 'seals', 'table': 'seal_stamps', 'title': '封存放行', 'hint': '报告未过或展开失败时，封存放行按钮必须停住。', 'status': '在册'}]


def rules_bundle() -> dict:
    return {"count": len(RULES), "items": RULES}


def all_rule_entries() -> list[dict]:
    return list(RULES)
