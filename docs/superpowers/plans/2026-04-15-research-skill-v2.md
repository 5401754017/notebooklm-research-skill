# Research Skill v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Simplify the research skill from 3 commands to 2 (`find` + `review`), add domain clarification, expand questions to 7, and parallelize download+upload.

**Architecture:** All changes are in a single file (`SKILL.md`) which is a Claude Code skill definition (instructions, not executable code). The skill instructs Claude how to orchestrate MCP tools, Python scripts, and sub-agents.

**Tech Stack:** Claude Code skill system, NotebookLM MCP, Chrome MCP, Python (find_papers.py unchanged)

---

### Task 1: Add domain clarification step at the start of `find`

**Files:**
- Modify: `.claude/skills/research/SKILL.md:88-101` (find Steps section, before current Step 1)

**What:** Add a "Step 0" that helps users clarify their research domain before searching. Users who already know exactly what they want can skip this.

- [ ] **Step 1: Add domain clarification as the first step of `find`**

Insert BEFORE the current Step 1 ("Find the field's pioneers") in the `find` sub-command. The new step becomes Step 1, and all existing steps shift by +1.

New Step 1 content:

```markdown
1. **Domain clarification (if needed)**
   - If the user's topic is vague or broad (e.g., "AI", "machine learning", "biology"), help them narrow down:
     - Ask: 「你想了解 {topic} 的哪個面向？例如：基礎理論、某個具體應用、最新進展、或是某個子領域？」
     - Based on the user's answer, refine the topic to a more specific research direction
     - Confirm the refined topic: 「所以我們聚焦在「{refined topic}」，這樣對嗎？」
     - Wait for user confirmation before proceeding
   - If the topic is already specific and clear (e.g., "Transformer attention mechanism", "CRISPR gene editing efficiency"), skip this step and proceed directly
```

- [ ] **Step 2: Renumber all subsequent steps**

Current steps 1-5 become steps 2-6. Update all step number references within the `find` sub-command.

- [ ] **Step 3: Verify step references are consistent**

Check that any cross-references (e.g., "Step 3" referencing Scholar auto-fetch) are updated to the new numbering.

---

### Task 2: Parallelize download + upload pipeline

**Files:**
- Modify: `.claude/skills/research/SKILL.md` (find sub-command, Steps 5-6 after renumbering)

**What:** Instead of waiting for ALL papers to be collected before uploading, split into two upload phases: (1) upload arXiv papers immediately after script runs, (2) upload Scholar-resolved papers after Chrome MCP finishes.

- [ ] **Step 1: Restructure the upload flow**

Replace the current single "Upload to NotebookLM" step with a two-phase approach. After renumbering from Task 1, modify the steps as follows:

**New Step 3** (after running find_papers.py):

```markdown
3. **Run the paper discovery script + first upload batch**

   a. Run the script (same as before):
      ```
      python "$SKILL_DIR/scripts/find_papers.py" --topic "{topic}" --top 10
      ```
   b. Parse JSON output
   c. **Immediately create notebook and upload arXiv papers:**
      - Call `notebook_create` to create "Research: {Topic}"
      - Collect all papers where `link.type == "arXiv"` + survey paper URLs from Step 2b
      - Use `source_add` with `source_type="url"` to batch-upload these links
      - Report: 「第一批上傳完成：X 篇 arXiv 論文 + Y 篇 survey」
   d. Identify remaining papers where `link.type == "Scholar"` for Step 4
```

**New Step 5** (after Scholar auto-fetch):

```markdown
5. **Upload Scholar-resolved papers (second batch)**
   - Collect all PDF URLs successfully found by Chrome MCP in Step 4
   - If any were found, use `source_add` to upload them to the existing notebook
   - Report: 「第二批上傳完成：X 篇 Scholar 論文。NotebookLM 共 Z 篇來源。」
```

- [ ] **Step 2: Update the output section**

Replace the current output section to reflect the two-phase upload:

```markdown
### Output (conversation only, no files)
- Print pioneers summary
- Print first upload result: 「第一批上傳：X 篇 arXiv + Y 篇 survey → NotebookLM」
- Print Scholar auto-fetch results (if any)
- Print second upload result (if any Scholar papers resolved)
- Print remaining Scholar checklist (if any papers still unresolved)
- Print total: 「NotebookLM 筆記本 'Research: {Topic}' 共 Z 篇來源」
```

---

### Task 3: Expand questions from 5 to 7

**Files:**
- Modify: `.claude/skills/research/SKILL.md` (debate section, lines 194-200)

**What:** Add Q4 (應用) and Q6 (瓶頸) to the progressive question list.

- [ ] **Step 1: Replace the 5-question list with 7 questions**

New question list:

```markdown
   - **Q1（基礎）：**「{topic} 的核心定義與基本原則是什麼？」
   - **Q2（演進）：**「{topic} 歷史上經歷了哪些關鍵發展階段？」
   - **Q3（機制）：**「{topic} 的底層機制、算法或理論框架是什麼？」
   - **Q4（應用）：**「{topic} 目前最普遍的實際應用場景有哪些？」
   - **Q5（爭議）：**「{topic} 目前有哪些核心爭議、侷限與未解問題？」
   - **Q6（瓶頸）：**「{topic} 目前的技術上限與根本瓶頸是什麼？」
   - **Q7（前沿）：**「{topic} 最新的突破方向與未來研究趨勢是什麼？」
```

- [ ] **Step 2: Update all "Q1 through Q5" references to "Q1 through Q7"**

Search for "Q5", "5 questions", "5 個" in the file and update to 7.

---

### Task 4: Merge debate into find, remove standalone debate command

**Files:**
- Modify: `.claude/skills/research/SKILL.md` (major restructure)

**What:** Move the debate logic to the end of the `find` flow. After upload completes, automatically start the 7-question dialectical learning. Remove `/research debate` as a standalone command.

- [ ] **Step 1: Add debate as the final step of `find`**

After the last upload/checklist step in `find`, add:

```markdown
7. **Dialectical learning (auto-start after upload)**

   **Language rule: ALL `notebook_query` calls must use Traditional Chinese (繁體中文).**

   a. **Select the notebook** — use the notebook just created in Step 3c (no need to search)

   b. **Display 7 progressive questions:**
      - **Q1（基礎）：**「{topic} 的核心定義與基本原則是什麼？」
      - **Q2（演進）：**「{topic} 歷史上經歷了哪些關鍵發展階段？」
      - **Q3（機制）：**「{topic} 的底層機制、算法或理論框架是什麼？」
      - **Q4（應用）：**「{topic} 目前最普遍的實際應用場景有哪些？」
      - **Q5（爭議）：**「{topic} 目前有哪些核心爭議、侷限與未解問題？」
      - **Q6（瓶頸）：**「{topic} 目前的技術上限與根本瓶頸是什麼？」
      - **Q7（前沿）：**「{topic} 最新的突破方向與未來研究趨勢是什麼？」
      - Display, then immediately proceed (no confirmation needed)

   c. **Dialectical loop for each question Q1 through Q7:**

      i. **NotebookLM Query（文獻依據）**
         - Call `notebook_query` with the question **in Traditional Chinese** on the notebook
         - Returns a citation-backed answer grounded in the uploaded papers

      ii. **Claude Critical Analysis（批判分析）**
         - Analyze the NotebookLM response with critical thinking
         - Identify:
           - Logical gaps or circular reasoning
           - Historical limitations of the cited sources
           - Blind spots or perspectives not covered
           - Assumptions that may not hold in current context
         - Suggest 2-3 follow-up questions for deeper exploration

      iii. **Output format for each question:**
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

   d. **User continuation**
      - After all 7 questions:
        「7 個核心問題已探討完畢。你可以繼續提問，我會以同樣的辯證模式回答——先查詢 NotebookLM 取得文獻依據，再進行批判分析。
        準備好後執行 /research review {Topic} 來生成結構化筆記。」
      - If the user asks more questions, repeat the dialectical loop for each new question
```

- [ ] **Step 2: Delete the standalone `debate` sub-command section**

Remove the entire `## Sub-command: \`debate\`` section (lines 180-244).

- [ ] **Step 3: Update frontmatter and usage section**

Update the skill description and usage to reflect 2 commands instead of 3:

Frontmatter:
```yaml
---
name: research
description: Use when the user says "/research find [topic]" or "/research review [topic]". Automates academic literature discovery, NotebookLM-powered dialectical learning, and structured note generation.
---
```

Usage section:
```markdown
## Usage

The skill accepts two sub-commands via `$ARGUMENTS`:

- `/research find [topic]` — Find papers, upload to NotebookLM, and auto-start dialectical learning
- `/research review [topic]` — Generate structured study notes from the current session

Parse `$ARGUMENTS` to determine the sub-command (first word) and topic (remaining words).
```

- [ ] **Step 4: Update the `find` output section**

Replace the current find output "next-step hint" to remove the debate reference:

```markdown
### Output
- Print pioneers summary
- Print first upload result
- Print Scholar auto-fetch results (if any)
- Print second upload result (if any)
- Print remaining Scholar checklist (if any)
- Print total sources count
- Automatically proceed to dialectical learning (7 questions)
- After 7 questions, prompt for continuation or `/research review`
```

- [ ] **Step 5: Update the `review` sub-command**

In the review sub-command, update the reference from "debate" to the new flow:

Change the error message from:
```
「目前對話中沒有找到 debate 記錄，請先執行 /research debate {topic}」
```
To:
```
「目前對話中沒有找到辯證學習記錄，請先執行 /research find {topic}」
```

Also update the review section header from "## 4. 核心爭議與不同學派" onwards to accommodate the new Q4(應用) and Q6(瓶頸) content:

```markdown
   ## 1. 核心理論框架
   {領域的知識地圖——主要理論、模型及其相互關係}

   ## 2. 關鍵概念解析
   {每個主要概念以清晰易懂的語言重新陳述}

   ## 3. 歷史發展脈絡
   {重大里程碑與範式轉移的時間線}

   ## 4. 實際應用場景
   {目前最普遍的應用、產業採用情況與成功案例}

   ## 5. 核心爭議與不同學派
   {主要論戰、對立觀點及其論據基礎}

   ## 6. 技術瓶頸與上限
   {目前的根本限制、效能瓶頸與理論天花板}

   ## 7. 知識空白與盲點
   {現有文獻覆蓋不足或理解不完整的領域}

   ## 8. 建議學習路徑
   {建議閱讀的論文、待探索的主題、需培養的技能}

   ## 9. 來源文獻
   {debate 過程中引用的所有論文，格式化為引用列表}
```

- [ ] **Step 6: Update error handling section**

Remove the debate-specific error:
```
- **No debate records for review:** If current conversation has no `## Question N:` sections, tell the user to run `/research debate` first.
```

Replace with:
```
- **No dialectical records for review:** If current conversation has no `## Question N:` sections, tell the user to run `/research find` first.
```

---

## Self-Review Checklist

- [x] **Spec coverage:** All 3 improvements mapped to tasks (domain clarification → Task 1, pipeline → Task 2, merge+questions → Task 3+4)
- [x] **Placeholder scan:** No TBD/TODO — all content is concrete markdown
- [x] **Consistency:** Question numbering (7) is consistent across Task 3 and Task 4. Step numbering in find is consistent after renumbering.
- [x] **Review section expanded:** From 7 sections to 9 to accommodate new Q4(應用) and Q6(瓶頸) content
