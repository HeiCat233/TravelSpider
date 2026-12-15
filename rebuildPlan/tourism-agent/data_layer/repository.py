# -*- coding: utf-8 -*-
"""
数据访问接口（成员 B 的契约）。

约定，已冻结：
    query_reviews(**filters) -> list[dict]
    analyze_trends(**kw)     -> dict   # points / change_pct / alert
    mine_issues(**kw)        -> dict   # issues[{aspect,count,sample_ids}]
    list_objects()           -> list[str]

严禁返回 DataFrame：DataFrame 进不了 LangGraph 的 state，checkpoint 会直接崩。
要换数据源（真实景点数据 / 数据库 / 接口），实现同一个 Protocol 即可，上层一行都不用改。
"""

from collections import Counter, defaultdict
from typing import Optional, Protocol

from data_layer.loaders import load_aspects, load_reviews


class Repository(Protocol):
    def query_reviews(self, **filters) -> list[dict]: ...
    def analyze_trends(self, **kw) -> dict: ...
    def mine_issues(self, **kw) -> dict: ...
    def list_objects(self) -> list[str]: ...
    def object_aspect_profile(self) -> dict: ...


class CsvRepository:
    """当前实现：三张 CSV 全量装进内存（6,857 条，几十毫秒）。"""

    def query_reviews(self, object_name=None, category=None, region=None,
                      start=None, end=None, min_rating=None,
                      keyword=None, limit=200) -> list[dict]:
        rows = load_reviews()
        out = []
        for r in rows:
            if object_name and r["object_name"] != object_name:
                continue
            if category and r.get("category") != category:
                continue
            if region and r.get("region") != region:
                continue
            d = r.get("comment_date", "")
            if start and d < start:
                continue
            if end and d > end:
                continue
            if min_rating is not None:
                try:
                    if int(r.get("rating") or 0) < int(min_rating):
                        continue
                except ValueError:
                    continue
            if keyword and keyword not in r.get("text", ""):
                continue
            out.append(r)
            if len(out) >= (limit or 10 ** 9):
                break
        return out

    def analyze_trends(self, object_name=None, granularity="month",
                       start=None, end=None) -> dict:
        by_period = defaultdict(lambda: {"total": 0, "negative": 0})
        for r in load_reviews():
            if object_name and r["object_name"] != object_name:
                continue
            d = r.get("comment_date", "")
            if len(d) < 7:
                continue
            if start and d < start:
                continue
            if end and d > end:
                continue
            period = d[:7] if granularity == "month" else d[:4]
            by_period[period]["total"] += 1
            if r.get("overall_polarity") == "负面":
                by_period[period]["negative"] += 1

        periods = sorted(by_period)
        points = [{"period": p, "total": by_period[p]["total"],
                   "negative": by_period[p]["negative"]} for p in periods]

        recent, prior = points[-3:], points[:-3]
        recent_avg = sum(p["negative"] for p in recent) / max(len(recent), 1)
        prior_avg = sum(p["negative"] for p in prior) / max(len(prior), 1)
        change = round((recent_avg - prior_avg) / prior_avg * 100, 1) if prior_avg else 0.0

        return {
            "object_name": object_name,
            "granularity": granularity,
            "points": points[-12:],
            "recent_3m_avg": round(recent_avg, 1),
            "prior_avg": round(prior_avg, 1),
            "change_pct": change,
            "alert": bool(change >= 50 and sum(p["negative"] for p in recent) >= 10),
        }

    def mine_issues(self, object_name=None, top_k=10, group_by="aspect") -> dict:
        """
        负面排行。group_by="aspect" 按方面聚合（抱怨的是什么），
        group_by="object" 按对象聚合（哪个片区最集中）。
        返回里统一用 aspect 字段承载分组标签，方便下游不区分场景地渲染。
        """
        cnt = Counter()
        samples = defaultdict(list)

        if group_by == "object":
            for r in load_reviews():
                if object_name and r["object_name"] != object_name:
                    continue
                if r.get("overall_polarity") != "负面":
                    continue
                name = r["object_name"]
                cnt[name] += 1
                if len(samples[name]) < 3 and r["review_id"] not in samples[name]:
                    samples[name].append(r["review_id"])
        else:
            for a in load_aspects():
                if object_name and a.get("object_name") != object_name:
                    continue
                if a.get("polarity") != "负面" and a.get("sentiment") != "negative":
                    continue
                aspect = a.get("aspect", "其他")
                cnt[aspect] += 1
                if len(samples[aspect]) < 3 and a["review_id"] not in samples[aspect]:
                    samples[aspect].append(a["review_id"])

        issues = [{"aspect": k, "count": v, "sample_ids": samples[k]}
                  for k, v in cnt.most_common(top_k)]
        return {"object_name": object_name, "group_by": group_by, "issues": issues}

    def list_objects(self) -> list[str]:
        seen, out = set(), []
        for r in load_reviews():
            n = r["object_name"]
            if n not in seen:
                seen.add(n)
                out.append(n)
        return out

    def count_negative_reviews(self, object_name: str) -> dict:
        sub = [r for r in load_reviews() if r["object_name"] == object_name]
        if not sub:
            return {"error": f"未找到对象：{object_name}"}
        neg = sum(1 for r in sub if r.get("overall_polarity") == "负面")
        return {"obj": object_name, "total": len(sub), "negative": neg,
                "negative_ratio": round(neg / len(sub) * 100, 1)}

    def object_aspect_profile(self) -> dict:
        """按对象聚合方面级正/负面计数与 evidence 例句（推荐个性化用）。

        为什么放这里：推荐节点的回答要“根据评论内容”，而 aspects_baseline.csv
        里每条方面观点都带 evidence 原文片段，是唯一能直接引用的评论依据。
        6 万次左右的遍历只做一次，结果缓存在实例上。
        """
        cached = getattr(self, "_aspect_profile", None)
        if cached is not None:
            return cached
        prof = defaultdict(
            lambda: defaultdict(lambda: {"pos": 0, "neg": 0,
                                         "pos_samples": [], "neg_samples": []}))
        for a in load_aspects():
            obj = a.get("object_name") or ""
            asp = a.get("aspect") or "其他"
            d = prof[obj][asp]
            ev = (a.get("evidence") or "").strip()
            if a.get("polarity") == "正面":
                d["pos"] += 1
                if ev and len(d["pos_samples"]) < 2:
                    d["pos_samples"].append(ev)
            else:
                d["neg"] += 1
                if ev and len(d["neg_samples"]) < 2:
                    d["neg_samples"].append(ev)
        self._aspect_profile = {o: {a: dict(v) for a, v in m.items()}
                                for o, m in prof.items()}
        return self._aspect_profile


_REPO: Optional[Repository] = None


def get_repository() -> Repository:
    """单例。将来换成 SQL / HTTP 实现，只改这一行。"""
    global _REPO
    if _REPO is None:
        _REPO = CsvRepository()
    return _REPO
