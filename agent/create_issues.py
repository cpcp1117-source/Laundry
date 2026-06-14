#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
create_issues.py
把 pending_tasks.json 的任務清單推送到 Linear，建立 Issues。

執行方式：python create_issues.py
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime

import requests
from dotenv import load_dotenv

BASE_DIR     = Path(__file__).parent
PENDING_FILE = BASE_DIR / "pending_tasks.json"
LOG_DIR      = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

load_dotenv(BASE_DIR / ".env")
LINEAR_API_KEY = os.getenv("LINEAR_API_KEY", "")
LINEAR_GQL_URL = "https://api.linear.app/graphql"
LINEAR_HEADERS = {
    "Authorization": LINEAR_API_KEY,
    "Content-Type": "application/json",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [create] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_DIR / f"create_{datetime.now().strftime('%Y%m%d')}.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


def linear_gql(query, variables=None):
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


def get_team_id() -> str:
    """取得第一個 team 的 id"""
    result = linear_gql("query { teams { nodes { id name } } }")
    teams = result.get("teams", {}).get("nodes", [])
    if not teams:
        raise RuntimeError("找不到任何 Linear team")
    log.info(f"使用 team：{teams[0]['name']}")
    return teams[0]["id"]


def get_project_id(project_name: str) -> str | None:
    """依名稱取得 Linear project id"""
    result = linear_gql("""
        query($name: String!) {
            projects(filter: { name: { eq: $name } }, first: 5) {
                nodes { id name }
            }
        }
    """, {"name": project_name})
    nodes = result.get("projects", {}).get("nodes", [])
    if nodes:
        log.info(f"找到 project：{nodes[0]['name']} ({nodes[0]['id']})")
        return nodes[0]["id"]
    log.warning(f"找不到 project：{project_name}")
    return None


def get_label_id(team_id: str, label_name: str) -> str | None:
    """取得指定標籤的 id，找不到就建立"""
    result = linear_gql("""
        query {
            issueLabels(first: 100) {
                nodes { id name }
            }
        }
    """)
    labels = result.get("issueLabels", {}).get("nodes", [])
    match = next((l for l in labels if l["name"].lower() == label_name.lower()), None)
    if match:
        return match["id"]

    # 標籤不存在，自動建立
    log.info(f"標籤 '{label_name}' 不存在，自動建立...")
    create_result = linear_gql("""
        mutation CreateLabel($teamId: String!, $name: String!, $color: String!) {
            issueLabelCreate(input: { teamId: $teamId, name: $name, color: $color }) {
                issueLabel { id name }
            }
        }
    """, {"teamId": team_id, "name": label_name, "color": "#0ea5e9"})
    return create_result.get("issueLabelCreate", {}).get("issueLabel", {}).get("id")


def get_todo_state_id(team_id: str) -> str | None:
    result = linear_gql("""
        query {
            workflowStates(first: 50) {
                nodes { id name type }
            }
        }
    """)
    states = result.get("workflowStates", {}).get("nodes", [])
    match = next((s for s in states if s["type"] == "unstarted"), None)
    return match["id"] if match else None


def create_issue(team_id: str, title: str, description: str, label_id: str | None, state_id: str | None, project_id: str | None = None) -> str:
    variables = {
        "teamId": team_id,
        "title": title,
        "description": description or "",
    }
    if label_id:
        variables["labelIds"] = [label_id]
    if state_id:
        variables["stateId"] = state_id
    if project_id:
        variables["projectId"] = project_id

    result = linear_gql("""
        mutation CreateIssue(
            $teamId: String!,
            $title: String!,
            $description: String,
            $labelIds: [String!],
            $stateId: String,
            $projectId: String
        ) {
            issueCreate(input: {
                teamId: $teamId,
                title: $title,
                description: $description,
                labelIds: $labelIds,
                stateId: $stateId,
                projectId: $projectId
            }) {
                issue { id identifier url title }
            }
        }
    """, variables)
    issue = result.get("issueCreate", {}).get("issue", {})
    return issue


def main():
    if not LINEAR_API_KEY or not LINEAR_API_KEY.startswith("lin_api_"):
        log.error("LINEAR_API_KEY 未設定，請確認 .env")
        sys.exit(1)

    if not PENDING_FILE.exists():
        log.error(f"找不到 {PENDING_FILE}")
        log.error("請先在 Cowork 中描述你的需求，等 Claude 分析完會產生這個檔案")
        sys.exit(1)

    tasks = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    if not tasks:
        log.info("pending_tasks.json 是空的，沒有任務要建立")
        return

    log.info(f"準備建立 {len(tasks)} 張 Linear 卡片...")
    team_id  = get_team_id()
    state_id = get_todo_state_id(team_id)

    # 預先查好所有用到的 projec