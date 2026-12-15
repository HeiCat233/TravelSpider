# -*- coding: utf-8 -*-
"""节点包：一个节点一个文件，图只从这里拿函数。"""

from workflow.nodes.base import safe
from workflow.nodes.compose import compose_node
from workflow.nodes.decision import decision_node
from workflow.nodes.issue import issue_node
from workflow.nodes.review import review_node
from workflow.nodes.sentiment import sentiment_node
from workflow.nodes.trend import trend_node
from workflow.nodes.websearch import websearch_node

__all__ = ["safe", "sentiment_node", "issue_node", "trend_node",
           "websearch_node", "decision_node", "review_node", "compose_node"]
