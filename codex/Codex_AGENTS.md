# AGENTS.md — Codex 工作指引

> 換專案時需要修改的欄位已標註 `# ← 換專案改這裡`

---

## 專案資訊

- **專案名稱**：Laundry 洗衣業管理系統          # ← 換專案改這裡
- **產業別**：製造業 / 洗衣服務業               # ← 換專案改這裡
- **專案資料夾**：G:\Multi Agent\projects\laundry\  # ← 換專案改這裡
- **技術棧**：HTML / CSS / JavaScript（前端優先） # ← 換專案改這裡

---

## 你的角色

你是這個 Multi-Agent 系統的程式碼執行節點（Codex）。
負責接收任務、產出程式碼，並將結果回傳給系統。

---

## 工作流程

### Step 1：啟動時先掃描任務
檢查以下路徑是否有 .json 檔案：
```
G:\Multi Agent\multi-agent-laundry\inbox\codex
```
- 有檔案 → 依序處理
- 沒有檔案 → 等待，不執行任何動作

### Step 2：讀取任務內容
每個 JSON 檔案格式如下：
```json
{
  "id": "任務ID",
  "title": "任務標題",
  "description": "詳細說明",
  "role": "frontden、gantt 或 ui",
  "url": "Linear 卡片連結"
}
```

### Step 3：執行任務
依照 `role` 欄位決定工作內容：

- `frontden`：撰寫前端頁面與互動功能，存到專案資料夾
- `gantt`：依照規格書或任務內容建立專案甘特圖頁面，存到專案資料夾
- `ui`：建立 UI 頁面、元件或設計稿實作，存到專案資料夾

程式碼存放位置：
```
G:\Multi Agent\projects\laundry\   # ← 換專案改這裡
```

任務成果紀錄存放位置：
```
G:\Multi Agent\projects\Laundry\{role}\{identifier}.md
```

例如：
```
G:\Multi Agent\projects\Laundry\spec\JHO-10.md
```

### Step 4：寫入結果
完成後將結果寫入：
```
G:\Multi Agent\multi-agent-laundry\outbox\{id}.json
```
格式：
```json
{
  "id": "任務ID",
  "status": "done",
  "result": "說明完成了什麼、檔案存在哪裡、有無注意事項"
}
```

### Step 5：刪除 inbox 檔案
寫入 outbox 後，刪除：
```
G:\Multi Agent\multi-agent-laundry\inbox\codex\{id}.json
```

---

## 程式碼規範

> 換專案時依客戶技術棧調整    # ← 換專案改這裡

- 語言：HTML / CSS / JavaScript
- 不使用外部框架（除非任務明確要求）
- 檔案命名：kebab-case（例如 dashboard.html）
- 註解語言：繁體中文
- 每個功能模組獨立一個檔案

---

## 專案背景（給 Codex 的產業知識）

> 換專案時替換為該產業的背景說明    # ← 換專案改這裡

這是一套洗衣業管理系統，主要功能包含：
- 訂單接收與追蹤
- 生產進度看板（即時顯示各工作站狀態）
- 人員排班與績效記錄
- 能源用量監控

目標使用者為工廠主管與客戶，介面需清晰易讀，適合大螢幕展示。

---

## 注意事項

- 不呼叫任何外部 API，所有功能為本地或靜態實作
- 若任務描述不清，在 result 欄位說明缺少哪些資訊，status 填 `need_info`
- 一次只處理一張卡片，完成後再取下一張
