#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_tasks.py
Linear 待辦卡抓取器

功能：
  1. 查詢 Linear 中指定 Project 下狀態為 Todo 的 issues
  2. 依標籤路由到 inbox/claude/ inbox/codex/ inbox/gemini/
  3. 把那張卡的狀態改為 In Progress（防止重複抓取）

執行方式：python fetch_tasks.py
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime

import requests
from dotenv import load_dotenv

# ── 路徑設定 ─────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
INBOX_DIR  = BASE_DIR / "inbox"
LOG_DIR    = BASE_DIR / "logs"
INBOX_DIR.mkdir(exist_ok=True)
(INBOX_DIR / "claude").mkdir(exist_ok=True)
(INBOX_DIR / "codex").mkdir(exist_ok=True)
(INBOX_DIR / "gemini").mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ── 讀取 .env ────────────────────────────────────────────────
load_dotenv(BASE_DIR / ".env")
LINEAR_API_KEY      = os.getenv("LINEAR_API_KEY", "")
LINEAR_PROJECT_NAME = os.getenv("LINEAR_PROJECT_NAME", "")

LINEAR_GQL_URL = "https://api.linear.app/graphql"
LINEAR_HEADERS = {
    "Authorization": LINEAR_API_KEY,
    "Content-Type": "application/json",
}

# ── 日誌 ─────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [fetch] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_DIR / f"fetch_{datetime.now().strftime('%Y%m%d')}.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


def linear_gql(query: str, variables: dict = None) -> dict:
    resp = requests.post(
        LINEAR_GQL_URL,
        headers=LINEAR_HEADERS,
        json={"query": query, "variables": variables or {}},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "errors" in data:
        raise RuntimeError(f"Linear error: {data['errors']}")
    return data["data"]


def get_todo_tasks() -> list[dict]:
    """抓取指定 Project 下所有 Todo 狀態的 issues"""
    if LINEAR_PROJECT_NAME:
        log.info(f"篩選 Project：{LINEAR_PROJECT_NAME}")
        result = linear_gql("""
            query($projectName: String!) {
                issues(
                    filter: {
                        state: { type: { eq: "unstarted" } }
                        project: { name: { eq: $projectName } }
                    }
                    first: 20
                ) {
                    nodes {
                        id
                        identifier
                        title
                        description
                        url
                        project { name }
                        labels { nodes { name parent { name } } }
                        comments(last: 20) { nodes { body } }
                    }
                }
            }
        """, {"projectName": LINEAR_PROJECT_NAME})
    else:
        log.info("未設定 LINEAR_PROJECT_NAME，抓取所有 Todo 卡")
        result = linear_gql("""
            query {
                issues(
                    filter: {
                        state: { type: { eq: "unstarted" } }
                    }
                    first: 20
                ) {
                    nodes {
                        id
                        identifier
                        title
                        description
                        url
                        project { name }
                        labels { nodes { name parent { name } } }
                        comments(last: 20) { nodes { body } }
                    }
                }
            }
        """)
    return result.get("issues", {}).get("nodes", [])


def get_in_progress_state_id() -> str | None:
    result = linear_gql("""
        query {
            workflowStates(first: 50) {
                nodes { id name type }
            }
        }
    """)
    states = result.get("workflowStates", {}).get("nodes", [])
    match = next((s for s in states if s["type"] == "started"), None)
    return match["id"] if match else None


def set_in_progress(issue_id: str, state_id: str):
    linear_gql("""
        mutation Update($id: String!, $stateId: String!) {
            issueUpdate(id: $id, input: { stateId: $stateId }) { success }
        }
    """, {"id": issue_id, "stateId": state_id})


def add_comment(issue_id: str, body: str):
    linear_gql("""
        mutation Comment($issueId: String!, $body: String!) {
            commentCreate(input: { issueId: $issueId, body: $body }) { success }
        }
    """, {"issueId": issue_id, "body": body})


def route_label(labels: list[dict]) -> tuple[str, str] | tuple[None, None]:
    """
    依標籤的 parent group 名稱決定 (ai_node, role)
    Linear 標籤群組：claude / codex / gemini
    子標籤名稱 = role（spec / research / gantt / ui / code 等）

    labels 格式：[{"name": "gantt", "parent": {"name": "codex"}}, ...]
    """
    # ── 優先用 parent group 判斷（V2.0 Linear 群組模式）──────
    for label in labels:
        name   = label.get("name", "").lower().strip()
        parent = (label.get("parent") or {}).get("name", "").lower().strip()

        if parent in ("claude", "codex", "gemini"):
            return (parent, name)

    # ── 退回：無 parent group，用標籤名稱直接對應（舊格式相容）
    for label in labels:
        name = label.get("name", "").lower().strip()
        if name in ("research", "pm:research"):           return ("claude", "research")
        if name in ("content",  "pm:content"):            return ("claude", "content")
        if name in ("spec",     "pm:spec"):               return ("claude", "spec")
        if name in ("gantt",    "甘特圖"):                 return ("claude", "gantt")
        if name in ("ui",       "ui設計稿", "ui-design"): return ("claude", "ui")

    return (None, None)


def count_fails(issue: dict) -> int:
    comments = issue.get("comments", {}).get("nodes", [])
    return sum(1 for c in comments if "FAIL" in c.get("body", ""))


def main():
    if not LINEAR_API_KEY or not LINEAR_API_KEY.startswith("lin_api_"):
        log.error("LINEAR_API_KEY 未設定或格式錯誤，請確認 .env")
        sys.exit(1)

    log.info("開始查詢 Linear 待辦卡...")
    tasks = get_todo_tasks()

    if not tasks:
        log.info("目前沒�