# 全局設定

## MCP 伺服器

以下 MCP 應該要在所有對話可用。如果某個 MCP 的工具不存在，不要說「沒有 MCP」—— 要說「MCP 已設定但目前斷線」，並提示用戶輸入 `/mcp` 來重新連線或重啟 Claude Code。

| 名稱 | 用途 | 重連方法 |
|------|------|---------|
| `notebooklm-mcp` | 操作 NotebookLM 筆記本、上傳論文 | 重啟 Claude Code |
| `Claude in Chrome` (`mcp__Claude_in_Chrome__*`) | 控制 Chrome 瀏覽器、抓取網頁 | 確認 Chrome 已開啟且擴充套件已啟用 |

**注意**：`Claude in Chrome` 是瀏覽器擴充套件，Chrome 沒開就不會有這些工具，這是正常的。
