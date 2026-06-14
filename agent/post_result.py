#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
post_result.py
結果回寫器（不需要 Claude API）

功能：
  讀取 outbox/{task_id}.json，把結果貼回 Linear，
  發 Discord 通知，並清除 inbox/outbox 檔案。

執行方式：python post_result.py <task_id>
  task_id = Linear issue id（和 inbox JSON 的檔名一致）
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

# ── 路徑設定 ─────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
INBOX_DIR  = BASE_DIR / "inbox"
OUTBOX_DIR = BASE_DIR / "outbox"
LOG_DIR    = BASE_DIR / "logs"
OUTBOX_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ── 讀取 .env ────────────────────────────────────────────────
load_dotenv(BASE_DIR / ".env")
LINEAR_API_KEY     = os.getenv("LINEAR_API_KEY", "")
DISCORD_BOT_TOKEN  = os.getenv("DISCORD_BOT_TOKEN", "")
DISCORD_CHANNEL_ID = os.getenv("DISCORD_CHANNEL_ID", "")
DISCORD_WEBHOOK    = os.getenv("DISCORD_WEBHOOK_URL", "")

LINEAR_GQL_URL = "https://api.linear.app/graphql"
LINEAR_HEADERS = {
    "Authorization": LINEAR_API_KEY,
    "Content-Type": "application/json",
}

# ── 日誌 ─────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [post] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_DIR / f"post_{datetime.now().strftime('%Y%m%d')}.log", encoding="utf-8"),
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


def get_state_id(target_type: str) -> str | None:
    result = linear_gql("""
        query { workflowStates(first: 50) { nodes { id name type } } }
    """)
    states = result.get("workflowStates", {}).get("nodes", [])
    match = next((s for s in states if s["type"] == target_type), None)
    return match["id"] if match else None


def add_comment(issue_id: str, body: str):
    linear_gql("""
        mutation Comment($issueId: String!, $body: String!) {
            commentCreate(input: { issueId: $issueId, body: $body }) { success }
        }
    """, {"issueId": issue_id, "body": body})


def update_state(issue_id: str, state_type: str):
    state_id = get_state_id(state_type)
    if state_id:
        linear_gql("""
            mutation Update($id: String!, $stateId: String!) {
                issueUpdate(id: $id, input: { stateId: $stateId }) { success }
            }
        """, {"id": issue_id, "stateId": state_id})


def notify_discord(title: str, status: str, url: str, summary: str = ""):
    emoji_map  = {"DONE": "✅", "FAIL": "🚫", "BLOCKED": "⚠️", "ERROR": "❌"}
    color_map  = {"DONE": 0x00C851, "FAIL": 0xFF6600, "BLOCKED": 0xFFAA00, "ERROR": 0xFF0000}
    emoji = emoji_map.get(status, "🤖")
    color = color_map.get(status, 0x888888)

    payload = {
        "embeds": [{
            "title": f"{emoji} [{status}] {title}",
            "description": summary[:400] if summary else "",
            "color": color,
            "fields": [
                {"name": "查看卡片", "value": f"[Linear 連結]({url})", "inline": True},
                {"name": "時間", "value": datetime.now().strftime("%H:%M"), "inline": True},
            ],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }]
    }
    try:
        if DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID:
            resp = requests.post(
                f"https://discord.com/api/v10/channels/{DISCORD_CHANNEL_ID}/messages",
                headers={"Authorization": f"Bot {DISCORD_BOT_TOKEN}", "Content-Type": "application/json"},
                json=payload, timeout=5,
            )
            if resp.status_code not in (200, 204):
                log.warning(f"Discord 通知失敗：{resp.status_code}")
        elif DISCORD_WEBHOOK and DISCORD_WEBHOOK.startswith("https://"):
            requests.post(DISCORD_WEBHOOK, json=payload, timeout=5)
    except Exception as e:
        log.warning(f"Discord 通知例外：{e}")


def process_one(task_id: str):
    """處理單一 outbox 檔案"""
    outbox_file = OUTBOX_DIR / f"{task_id}.json"
    inbox_file  = INBOX_DIR  / f"{task_id}.json"

    if not outbox_file.exists():
        log.warning(f"找不到 outbox/{task_id}.json，跳過")
        return False

    data        = json.loads(outbox_file.read_text(encoding="utf-8-sig"))
    status      = data.get("status", "DONE")
    result_text = data.get("result", "")
    fail_reason = data.get("fail_reason", "")

    task_info = {}
    if inbox_file.exists():
        task_info = json.loads(inbox_file.read_text(encoding="utf-8"))

    title = task_info.get("title", task_id)
    url   = task_info.get("url", "")

    if status == "DONE":
        add_comment(task_id, f"✅ **任務完成**\n\n---\n\n{result_text}")
        update_state(task_id, "completed")
        summary = result_text[:300] + "…" if len(result_text) > 300 else result_text
        notify_discord(title, "DONE", url, summary)
        log.info(f"[{title}] ✅ 結果已回寫 Linear，狀態改為 Done")

    elif status == "FAIL":
        add_comment(task_id, f"🚫 **審核未通過**\n\n{fail_reason}\n\n請修改任務描述後，系統會重新執行。")
        update_state(task_id, "unstarted")
        notify_discord(title, "FAIL", url, fail_reason[:200])
        log.info(f"[{title}] 🚫 審核失敗，已退回 Todo")

    outbox_file.unlink(missing_ok=True)
    inbox_file.unlink(missing_ok=True)
    return True


def main():
    if len(sys.argv) < 2:
        print("用法：")
        print("  python post_result.py <task_id>   # 處理單一任務")
        print("  python post_result.py --all        # 處理所有 outbox 檔案")
        sys.exit(1)

    if sys.argv[1] == "--all":
        # 處理所有 outbox 中的 JSON 檔
        outbox_files = list(OUTBOX_DIR.glob("*.json"))
        if not outbox_files:
            log.info("outbox/ 目前沒有待回寫的結果")
            print("NO_RESULTS")
            return
        log.info(f"找到 {len(outbox_files)} 個待回寫結果")
        done = 0
        for f in outbox_files:
            task_id = f.stem
            if process_one(task_id):
                done += 1
        log.info(f"共回寫 {done} 個結果")
        print(f"POSTED:{done}")
    else:
        task_id = sys.argv[1]
        if not process_one(task_id):
            sys.exit(1)


if __name__ == "__main__":
    mai