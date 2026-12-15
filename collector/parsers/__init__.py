"""站点解析器。每个 parse_* 都是纯函数：给 HTML 文本，返回 Review 列表。

约束：
- 不联网、不读文件、不依赖全局状态，方便用本地 HTML 快照做单测。
- 解析不到数据就返回空列表，绝不返回占位内容。
"""

from .ctrip import parse_ctrip
from .dianping import parse_dianping
from .maigoo import parse_maigoo
from .qyer import parse_qyer
from .xiaohongshu import parse_xiaohongshu

PARSERS = {
    "ctrip": parse_ctrip,
    "dianping": parse_dianping,
    "maigoo": parse_maigoo,
    "qyer": parse_qyer,
    "xiaohongshu": parse_xiaohongshu,
}

__all__ = [
    "PARSERS",
    "parse_ctrip",
    "parse_dianping",
    "parse_maigoo",
    "parse_qyer",
    "parse_xiaohongshu",
]
