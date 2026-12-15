"""测试夹具：把项目根加入 sys.path，并提供本地 HTML 快照。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 本机 threadpoolctl 无法枚举 MKL 模块（WinError 2），会让 sklearn 在
# _check_mkl_vcomp 和 threadpool_limits 两处抛 AttributeError。
# 这里把 threadpool 相关调用替换成空实现，只影响测试进程；
# 手写 K-Means 本身不依赖 sklearn，sklearn 仅用于对拍。
import contextlib
import os
import tempfile
from pathlib import Path

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
# 审计日志写到临时库，避免测试污染项目 data/kunming.db
os.environ.setdefault(
    "KUNMING_AUDIT_DB", str(Path(tempfile.gettempdir()) / "kunming_test_audit.db")
)

try:
    import sklearn.utils.fixes as _sk_fixes

    _sk_fixes.threadpool_limits = lambda limits=None, user_api=None: contextlib.nullcontext()
    _sk_fixes.threadpool_info = lambda: []

    from sklearn.cluster import _kmeans as _sk_kmeans

    _sk_kmeans.threadpool_limits = _sk_fixes.threadpool_limits
    _sk_kmeans.KMeans._check_mkl_vcomp = lambda self, X, n_samples: None
except Exception:  # pragma: no cover
    pass


@pytest.fixture
def qyer_html() -> str:
    return """
    <html><body>
      <div class="poi-list">
        <div class="poi-item">
          <a class="poi-name" href="/kunming/poi/101/">滇池</a>
          <span class="poi-score">8.4</span>
          <span class="poi-comment">69条点评</span>
          <p class="poi-desc">高原明珠，云南第一大淡水湖，冬季红嘴鸥越冬胜地</p>
        </div>
        <div class="poi-item">
          <a class="poi-name" href="/kunming/poi/102/">翠湖公园</a>
          <span class="poi-score">8.0</span>
          <span class="poi-comment">215条点评</span>
          <p class="poi-desc">城中碧玉，冬天有海鸥，春天有郁金香</p>
        </div>
      </div>
    </body></html>
    """


@pytest.fixture
def maigoo_html() -> str:
    return """
    <html><body>
      <div class="rank-list">
        <dl class="rank-item">
          <dt><a href="/top/446430_1.html">云南石林</a></dt>
          <dd class="rank-score">综合指数 91.9</dd>
          <dd class="rank-desc">世界自然遗产喀斯特地貌奇观</dd>
        </dl>
        <dl class="rank-item">
          <dt><a href="/top/446430_2.html">九乡风景名胜区</a></dt>
          <dd class="rank-score">综合指数 90.3</dd>
          <dd class="rank-desc">喀斯特溶洞群，地下暗河</dd>
        </dl>
      </div>
    </body></html>
    """


@pytest.fixture
def ctrip_list_html() -> str:
    return """
    <html><body>
      <div class="list_mod2">
        <a class="name" href="/sight/kunming29/1234.html">石林风景区</a>
        <span class="score">4.7</span>
        <p class="des">世界自然遗产，喀斯特地貌</p>
      </div>
      <div class="list_mod2">
        <a class="name" href="/sight/kunming29/5678.html">滇池</a>
        <span class="score">4.6</span>
        <p class="des">高原明珠，冬季观鸥</p>
      </div>
    </body></html>
    """


@pytest.fixture
def ctrip_comment_html() -> str:
    return """
    <html><body>
      <h1>石林风景区</h1>
      <div class="commentList">
        <div class="comment-item">
          <span class="score">5.0</span>
          <p class="comment-content">景色非常壮观，值得一去，交通也方便。</p>
          <span class="time">2024-05-01</span>
        </div>
        <div class="comment-item">
          <span class="score">3.0</span>
          <p class="comment-content">人太多了，排队很久，体验一般。</p>
          <span class="time">2024-06-11</span>
        </div>
      </div>
    </body></html>
    """


@pytest.fixture
def dianping_html() -> str:
    return """
    <html><body>
      <h1>建新园过桥米线</h1>
      <div class="comment-item">
        <p class="comment-txt">汤头很鲜，米线爽滑，价格实惠，服务热情。</p>
        <span class="comment-rst"><span class="rst">\ue123\ue124</span></span>
        <span class="comment-time">2024-03-08</span>
      </div>
    </body></html>
    """
