---
name: research
description: Use when the user says "/research find [topic]", "/research debate [topic]", or "/research review [topic]". Automates academic literature discovery using citation networks, NotebookLM-powered learning through AI dialectical debate, and structured note generation.
---

# Research Workflow Skill

A skill that automates academic research workflows: finding foundational papers via citation networks, uploading them to Google NotebookLM, conducting AI dialectical learning (left-right brain debate), and generating structured study notes.

## Prerequisites (auto-detect and auto-install)

Before running any sub-command, check prerequisites in order. Stop at the first missing item, ask the user for approval, install it, then re-check.

### 1. notebooklm-mcp (required)

**Detect:** Check if `mcp__notebooklm-mcp__*` tools are available in the current session.

**If missing**, tell the user:

> 這個 skill 需要 NotebookLM MCP 來上傳論文和查詢筆記本。要幫你安裝嗎？

If the user approves, run these steps in order:

```bash
# Step 1: Install notebooklm-mcp-cli
pip install notebooklm-mcp-cli

# Step 2: Register as MCP server in Claude Code
nlm setup add claude-code

# Step 3: Login to Google account (opens browser)
nlm login
```

After `nlm login`, tell the user:
> 瀏覽器會開啟 Google 登入頁面，請完成登入後回來。登入完成了嗎？

Wait for user confirmation, then continue.

**Note:** After installing a new MCP server, the user needs to restart Claude Code for the tools to become available. Tell the user:
> NotebookLM MCP 已安裝完成！請重啟 Claude Code，然後再次執行 `/research {sub-command} {topic}`。

### 2. Claude in Chrome (optional, enhances `find` sub-command)

**Detect:** Check if `mcp__Claude_in_Chrome__*` tools are available in the current session.

**If missing and sub-command is `find`**, tell the user:

> Scholar 自動抓取需要 Claude in Chrome 擴充功能。沒有的話，找不到 arXiv 版本的論文會列成手動下載清單。
> 
> 安裝方式：
> 1. 到 Chrome Web Store 搜尋 **"Claude in Chrome"** 安裝擴充功能
> 2. 重啟 Claude Code
> 3. 輸入 `/chrome` 啟用
>
> 要現在去安裝嗎？還是先跳過，之後再裝？

If the user chooses to skip, proceed without Scholar auto-fetch (all non-arXiv papers go to manual checklist). Do NOT block the workflow.

## Usage

The skill accepts three sub-commands via `$ARGUMENTS`:

- `/research find [topic]` — Find foundational papers and upload to NotebookLM
- `/research debate [topic]` — Conduct AI dialectical learning on a topic
- `/research review [topic]` — Generate structured study notes from the current debate session

Parse `$ARGUMENTS` to determine the sub-command (first word) and topic (remaining words).

---

## Sub-command: `find`

### Purpose
Follow the citation trail ("顺藤摸瓜") to find a field's foundational literature automatically.

### Architecture
This sub-command uses a **hybrid approach**:
- **Python script** (`find_papers.py`) handles all API calls deterministically:
  - OpenAlex: paper search + reference list fetching + cross-referencing
  - arXiv API: find free full-text links (3s delay per request — strictly enforced)
  - Fallback: Google Scholar link for papers not on arXiv
  - Output: JSON to **stdout** (no files written)
- **Claude** handles WebSearch for pioneers and surveys, reading script output, generating Scholar checklist, and uploading to NotebookLM via MCP

**Link strategy:** arXiv links are the primary target (reliable, free, NotebookLM-compatible). Papers without arXiv versions are automatically searched on Google Scholar via Chrome MCP to find PDF links (requires Claude in Chrome extension). Papers that still can't be resolved get a manual download checklist.

### Steps

1. **Find the field's pioneers ("今生") + survey papers**

   a. Use `WebSearch` to search for: "[topic] most influential researchers foundational papers highly cited"
      - Identify the top 3 researchers and summarize their contributions

   b. Use a second `WebSearch` to search for: `"[topic]" survey OR review paper`
      - Find 1-2 comprehensive survey/review papers (any source, not limited to arXiv)
      - Verify each result is genuinely about the topic (title must clearly match), discard tangential results
      - For each survey found:
        - If it has an arXiv URL → note the arXiv PDF URL directly
        - If no arXiv URL → add to the Scholar auto-fetch list in Step 3 (Chrome MCP will find the PDF)
      - These provide broad background knowledge and help NotebookLM answer conceptual questions during debate

2. **Run the paper discovery script**
   - Determine the topic slug (lowercase, hyphens, no special chars)
   - Run via Bash and capture stdout:
     ```
     python "$SKILL_DIR/scripts/find_papers.py" --topic "{topic}" --top 10
     ```
   - `$SKILL_DIR` is the base directory shown when the skill loads. Use the exact path from the skill load message.
   - The script outputs structured JSON to stdout. Parse it directly from the Bash output.
   - JSON structure:
     ```json
     {
       "topic": "...",
       "seminal": [{"title", "authors", "year", "citations", "doi", "link": {"type", "url"}, "reference_count"}],
       "foundational": [{"title", "authors", "year", "citations", "doi", "link": {"type", "url"}, "frequency", "frequency_num"}]
     }
     ```

3. **Scholar 自動抓取（Chrome MCP）**
   - From the JSON, filter all papers where `link.type == "Scholar"`
   - If no Scholar papers, skip this step entirely
   - If Chrome MCP tools (`mcp__Claude_in_Chrome__*`) are not available, skip this step and go to Step 4 with the full Scholar list
   - **Before starting:** Call `mcp__Claude_in_Chrome__tabs_context_mcp` to verify Chrome is actually connected. If it returns a connection error, tell the user:
     > Scholar 自動抓取需要 Chrome 瀏覽器。請先開啟 Chrome（並確認 Claude in Chrome 擴充功能已啟用），完成後告訴我。

     Wait for user confirmation, then retry `tabs_context_mcp`. If still failing, skip to Step 4 with the full Scholar list.
   - For each Scholar paper, sequentially:

     a. Use `mcp__Claude_in_Chrome__navigate` to open the paper's Scholar URL

     b. Use `mcp__Claude_in_Chrome__read_page` to read the search results page

     c. Analyze page content:
        - **CAPTCHA detection:** If the page contains "unusual traffic", "not a robot", CAPTCHA-related text → **immediately stop ALL Scholar auto-fetching** (not just this paper). All remaining Scholar papers go to the manual checklist in Step 4.
        - **Find PDF links** in the search results, in this priority order:
          1. arXiv links (sometimes Scholar finds arXiv versions the script missed)
          2. `[PDF]` links next to results (Scholar marks free PDFs)
          3. PMC / PubMed Central links (free biomedical literature)
        - **Title matching:** Verify the found result's title roughly matches the target paper title (avoid grabbing the wrong paper)

     d. Result handling:
        - Found arXiv link → convert to PDF URL (`/abs/` → `/pdf/`), mark as resolved
        - Found other PDF/PMC link → record the URL, mark as resolved
        - Not found → keep in manual checklist for Step 4

     e. **Wait 3-5 seconds between each Scholar request** to avoid triggering rate limiting

   - Report: 「Scholar 自動抓取：X/Y 篇成功找到 PDF 連結」

4. **Display Scholar checklist (papers still needing manual download)**
   - Only show papers that Step 3 failed to resolve (or all Scholar papers if Chrome MCP was unavailable)
   - If Step 3 resolved all papers, skip this step
   - Display in conversation:
     ```
     以下論文無法自動取得，需手動下載後上傳至 NotebookLM：
     - [ ] {title} ({year}) — {Scholar URL}
     ```

5. **Upload to NotebookLM (if MCP available)**
   - Call `notebook_create` to create a notebook named: "Research: {Topic}"
   - Collect ALL successful URLs: arXiv URLs from JSON + PDF URLs found by Chrome MCP in Step 3 + survey paper URLs from Step 1b
   - Use `source_add` with `source_type="url"` and the `urls` parameter to batch-upload all links
   - Report upload results: "Created notebook with Z sources (X papers + Y surveys)"
   - If MCP tools are not available, skip and inform the user

### Output (conversation only, no files)
- Print pioneers summary
- Print Scholar auto-fetch results (if any Scholar papers were processed)
- Print remaining Scholar checklist (if any papers still unresolved)
- Print upload result: "Created NotebookLM notebook 'Research: {Topic}' with Z sources"
- Print next-step hint:
  ```
  論文已上傳完成。如需手動補充論文（如上方 checklist），現在是最佳時機。
  準備好後執行 /research debate {Topic} 開始辯證學習。
  ```

---

## Sub-command: `debate`

### Purpose
Conduct AI dialectical learning ("左右互搏") using NotebookLM as the evidence-grounded oracle and Claude as the critical analyst.

**Language rule: ALL `notebook_query` calls must use Traditional Chinese (繁體中文).**

### Steps

1. **Select the NotebookLM notebook**
   - Call `notebook_list` to get all notebooks
   - Try to auto-match by looking for a notebook whose name contains the topic
   - If no match or multiple matches, list the options and ask the user to choose (use AskUserQuestion)

2. **Generate 5 progressive questions (shallow to deep)**
   - Based on the topic, generate 5 questions in Traditional Chinese that progress from foundational to frontier:
     - **Q1（基礎）：**「{topic} 的核心定義與基本原則是什麼？」
     - **Q2（演進）：**「{topic} 歷史上經歷了哪些關鍵發展階段？」
     - **Q3（機制）：**「{topic} 的底層機制、算法或理論框架是什麼？」
     - **Q4（爭議）：**「{topic} 目前有哪些核心爭議、侷限與未解問題？」
     - **Q5（前沿）：**「{topic} 最新的突破方向與未來研究趨勢是什麼？」
   - Display the 5 questions, then immediately proceed (no confirmation needed)

3. **Dialectical loop for each question**
   For each question Q1 through Q5:

   a. **NotebookLM Query（文獻依據）**
      - Call `notebook_query` with the question **in Traditional Chinese** on the selected notebook
      - This returns a citation-backed answer grounded in the uploaded papers

   b. **Claude Critical Analysis（批判分析）**
      - Analyze the NotebookLM response with critical thinking
      - Identify:
        - Logical gaps or circular reasoning
        - Historical limitations of the cited sources
        - Blind spots or perspectives not covered
        - Assumptions that may not hold in current context
      - Suggest 2-3 follow-up questions for deeper exploration

   c. **Output format for each question:**
      ```
      ## Question {N}: {question text}

      ### NotebookLM 的回答（文獻依據）
      {NotebookLM response with citations}

      ### 批判分析
      {Claude's dialectical critique}

      ### 建議延伸問題
      1. {deeper question 1}
      2. {deeper question 2}
      3. {deeper question 3}

      ---
      ```

4. **User continuation**
   - After all 5 questions, inform the user:
     「5 個核心問題已探討完畢。你可以繼續提問，我會以同樣的辯證模式回答——先查詢 NotebookLM 取得文獻依據，再進行批判分析。」
   - If the user asks more questions, repeat step 3 for each new question

### Output
- Progressive display of each question's NotebookLM answer + Claude critique (in conversation)
- No files written

---

## Sub-command: `review`

### Purpose
Synthesize all learning from the current debate session into structured study notes.

### Steps

1. **Extract debate records from current conversation**
   - Scan the current conversation for sections matching the format `## Question {N}:` (produced by the debate sub-command)
   - Extract each question's NotebookLM answer and Claude critique
   - If no debate records found in the current conversation, tell the user: 「目前對話中沒有找到 debate 記錄，請先執行 /research debate {topic}」

2. **Generate structured review**
   - Analyze all Q&A pairs and critiques to produce:

   ```markdown
   # {Topic} 研究筆記

   ## 1. 核心理論框架
   {領域的知識地圖——主要理論、模型及其相互關係}

   ## 2. 關鍵概念解析
   {每個主要概念以清晰易懂的語言重新陳述}

   ## 3. 歷史發展脈絡
   {重大里程碑與範式轉移的時間線}

   ## 4. 核心爭議與不同學派
   {主要論戰、對立觀點及其論據基礎}

   ## 5. 知識空白與盲點
   {現有文獻覆蓋不足或理解不完整的領域}

   ## 6. 建議學習路徑
   {建議閱讀的論文、待探索的主題、需培養的技能}

   ## 7. 來源文獻
   {debate 過程中引用的所有論文，格式化為引用列表}
   ```

3. **Save review**
   - Write to `research/{topic-slug}/review.md`
   - Display: 「完整筆記已儲存至 research/{topic-slug}/review.md」

### Output
- Display the review in conversation
- Saved to `research/{topic-slug}/review.md`

---

## Topic Slug Generation

Convert the topic to a URL-friendly slug for directory names:
- Lowercase
- Replace spaces with hyphens
- Remove special characters
- Example: "Transformer Architecture" → "transformer-architecture"

## Error Handling

- **OpenAlex API errors:** If request fails, use WebSearch results only and inform the user.
- **NotebookLM MCP not available:** This should be caught by the Prerequisites check. If somehow reached here, re-run the Prerequisites auto-install flow.
- **No papers found:** If all sources return no useful results, inform the user and suggest alternative search terms or a more specific sub-field.
- **No debate records for review:** If current conversation has no `## Question N:` sections, tell the user to run `/research debate` first.
